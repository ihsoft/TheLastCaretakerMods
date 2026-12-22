"""Process-level checks in a disposable Git repository. No writes to the real index."""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from tools.repository import Repository, checkout_fork, git_transaction


class GitFixture(unittest.TestCase):
    def setUp(self):
        # Never inherit a checkout, index, or object database from a parent Git process.
        self.enterContext(patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                                  if not k.startswith("GIT_")}, clear=True))
        tools = Path(__file__).resolve().parents[2]
        tmp = tools.parent / "Tmp/tests"
        tmp.mkdir(parents=True, exist_ok=True)
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory(dir=tmp)))
        (self.repo / "tools").mkdir()
        for name in ("repository/__init__.py", "repository/__main__.py", "repository/git.py",
                     "repository/_command.py", "repository/repository.py",
                     "coordination/__init__.py", "coordination/locks.py"):
            (self.repo / "tools" / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(tools / name, self.repo / "tools" / name)
        self.git("init", "-q")
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                           ("commit.gpgsign", "false"), ("core.autocrlf", "false"),
                           ("core.hooksPath", str(self.repo / "hooks"))):
            self.git("config", key, value)
        self.write("base", "original")
        self.write("old/deleted", "original")
        self.git("add", "base", "old/deleted")
        self.git("commit", "-qm", "fixture")
        self.cli = [sys.executable, "-B", "-m", "tools.repository", "-m", "fixture change"]

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo).decode().strip()

    def write(self, path, data):
        file = self.repo / path
        file.parent.mkdir(exist_ok=True)
        file.write_bytes((data + "\n").encode())


class RepositoryTests(GitFixture):
    def test_literal_selection_exclusions_and_status_do_not_touch_the_index(self):
        repo = Repository(self.repo)
        name = "new/Вход [1].txt"
        self.write(name, "one")
        self.write("new/Вход 1.txt", "two")
        self.write("new/private/input", "private")
        self.write(".gitignore", "new/ignored")
        self.write("new/ignored", "ignored")
        self.git("add", "new/Вход 1.txt")
        self.write("base", "unstaged")
        index = self.repo / ".git/index"
        before = index.read_bytes()
        with git_transaction("parallel reader", repo=self.repo, wait_seconds=0):
            self.assertEqual(repo.list_files("new", exclude="new/private", include_untracked=True),
                             sorted([name, "new/Вход 1.txt"]))
            self.assertEqual(repo.list_files(name, include_untracked=True), [name])
            self.assertFalse(repo.is_dirty(name, include_untracked=False))
            self.assertTrue(repo.is_dirty(name))
            self.assertTrue(repo.is_dirty("base"))
            self.assertTrue(repo.is_dirty("new/Вход 1.txt", include_untracked=False))
            self.assertFalse(repo.is_dirty("old"))
        self.assertEqual(index.read_bytes(), before)
        for invalid in ("../other", self.repo / "base", ""):
            with self.assertRaises(ValueError):
                repo.is_dirty(invalid)
        with self.assertRaisesRegex(ValueError, "Unexpected Git checkout"):
            Repository(self.repo / "old")

    def test_revision_export_stays_pinned_and_rejects_different_overlays(self):
        repo = Repository(self.repo)
        revision = repo.revision()
        self.write("base", "later")
        self.git("commit", "-qam", "advance")
        self.assertEqual(repo.revision().merge_base("HEAD~1"), revision.commit)
        out = self.repo / "export"
        revision.export(["old", "base"], out)
        revision.export("base", out)
        self.assertEqual((out / "old/deleted").read_bytes(), b"original\n")
        with self.assertRaisesRegex(ValueError, "collision"):
            repo.revision().export("base", out)
        self.assertEqual((out / "base").read_bytes(), b"original\n")
        with self.assertRaises(RuntimeError):
            repo.revision("--help")

    def test_local_fork_build_uses_only_clean_tracked_content(self):
        repo = Repository(self.repo, trusted=True)
        remotes = dict(origin="https://example.invalid/fork.git", upstream="https://example.invalid/base.git")
        for name, url in remotes.items():
            self.git("remote", "add", name, url)
        revision = repo.clean_revision(**remotes)
        copy = checkout_fork(self.repo / "private copy", revision=revision.commit, local=self.repo, **remotes)
        self.assertEqual(copy.clean_revision(**remotes, expected=revision.commit).commit, revision.commit)
        self.assertFalse((copy.root / "tools").exists())
        self.assertFalse(copy.is_dirty())
        with self.assertRaises(FileExistsError):
            checkout_fork(copy.root, revision=revision.commit, local=self.repo, **remotes)
        with self.assertRaisesRegex(ValueError, "origin"):
            repo.clean_revision(origin="wrong", upstream=remotes["upstream"])
        self.write("base", "local change")
        with self.assertRaisesRegex(ValueError, "Tracked changes"):
            repo.clean_revision(**remotes)

    def test_tagged_checkout_restores_only_the_requested_nested_gitlinks(self):
        # Each fixture commit references an earlier commit in this same disposable repository.
        leaf = self.git("rev-parse", "HEAD")
        url = self.repo.as_uri()

        def link(name, commit):
            self.write(".gitmodules", f'[submodule "{name}"]\n\tpath = {name}\n\turl = {url}')
            self.git("add", ".gitmodules")
            self.git("update-index", "--add", "--cacheinfo", f"160000,{commit},{name}")
            self.git("commit", "-qm", name)
            return self.git("rev-parse", "HEAD")

        middle = link("external/leaf", leaf)
        self.git("update-index", "--force-remove", "external/leaf")
        head = link("thirdparty/middle", middle)
        self.git("tag", "-a", "pinned", "-m", "fixture")
        with patch.dict(os.environ, GIT_ALLOW_PROTOCOL="file"):
            repo = checkout_fork(self.repo / "detached", origin=url, upstream=url,
                                 revision="refs/tags/pinned",
                                 submodules=("thirdparty/middle", "thirdparty/middle/external/leaf"))
        self.assertEqual(repo.revision().commit, head)
        self.assertEqual(repo.revision().submodule_commit("thirdparty/middle"), middle)
        child = Repository(repo.root / "thirdparty/middle")
        self.assertEqual(child.revision().commit, middle)
        self.assertEqual(Repository(child.root / "external/leaf").revision().commit, leaf)
        with self.assertRaisesRegex(ValueError, "submodule"):
            repo.revision().submodule_commit("base")

    def test_export_rejects_links_and_paths_outside_selection(self):
        repo = Repository(self.repo)
        revision = repo.revision()
        out = self.repo / "snapshot"
        for name in ("old/../../escape", "unrelated", "old/link"):
            def forged(*args, stdout):
                item = ZipInfo(name)
                if name == "old/link":
                    item.external_attr = 0o120777 << 16
                with ZipFile(stdout, "w") as bundle:
                    bundle.writestr(item, b"content")
            with self.subTest(name=name), patch.object(repo, "_read", side_effect=forged):
                with self.assertRaises(ValueError):
                    revision.export("old", out)
                self.assertFalse(out.exists())


class CommitTests(GitFixture):
    def commit(self, *args, error=None):
        p = subprocess.run([*self.cli, *args], cwd=self.repo, capture_output=True)
        detail = p.stderr.decode(errors="replace")
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, detail)
        else:
            self.assertEqual(p.returncode, 0, detail)

    def test_exact_files_and_deletion(self):
        self.write("base", "unrelated")
        self.write("file, [1].txt", "selected")
        self.write("file, 1.txt", "unrelated")
        self.write("two words", "also selected")
        shutil.rmtree(self.repo / "old")
        head = self.git("rev-parse", "HEAD")
        self.commit("old", error="exact tracked deletion")
        self.commit("tools", error="exact file")
        self.commit("../outside", error="exact file")
        self.commit("--expected-head", head, "--", "file, [1].txt", "two words", "old/deleted")
        self.assertEqual(self.git("diff", "--name-only", "--no-renames", head).splitlines(),
                         ["base", "file, [1].txt", "old/deleted", "two words"])
        self.assertEqual(self.git("diff", "--name-only", "--no-renames", head, "HEAD").splitlines(),
                         ["file, [1].txt", "old/deleted", "two words"])
        self.commit("--expected-head", head, "base", error="HEAD changed")

    def test_wrong_checkout_and_index_overrides(self):
        with self.assertRaisesRegex(ValueError, "Unexpected Git checkout"):
            with git_transaction("wrong root", repo=self.repo / "tools"):
                self.fail("Nested path acquired an independent transaction")
        with patch.dict(os.environ, GIT_INDEX_FILE="other-index"):
            self.commit("base", error="repository/index overrides")

    def test_recovery_only_with_exact_staged_set(self):
        self.write("base", "reviewed")
        (self.repo / "old/deleted").unlink()
        self.git("add", "base", "old/deleted")
        self.write("base", "later")
        self.write("other", "unrelated")
        self.commit("other", error="Index already")
        self.commit("--use-existing-index", "other", error="Staged paths differ")
        self.assertEqual(self.git("show", ":base"), "reviewed")
        self.commit("--use-existing-index", "base", error="Staged paths differ")
        self.commit("--use-existing-index", "base", "old/deleted")
        self.assertEqual(self.git("ls-tree", "HEAD", "old/deleted"), "")
        self.assertEqual(self.git("show", "HEAD:base"), "reviewed")
        self.assertEqual((self.repo / "base").read_bytes(), b"later\n")

    def test_failed_staging_and_checks_preserve_worktree(self):
        self.write("file", "ok")
        self.commit("base", "file", error="Staged paths differ")
        self.assertFalse(self.git("diff", "--cached", "--name-only"))
        self.write("file", "bad  ")
        self.commit("file", error="git diff failed")
        self.assertFalse(self.git("diff", "--cached", "--name-only"))
        self.assertEqual((self.repo / "file").read_bytes(), b"bad  \n")

    def test_contention_timeout_owner_death_and_serialized_commits(self):
        self.write("base", "one")
        self.write("other", "two")
        hold = ("from tools.repository import git_transaction\n"
                "from pathlib import Path\nimport time\n"
                "with git_transaction('hold', owner='blocking-worker'):\n"
                "    Path('ready').touch()\n    time.sleep(30)")
        p = subprocess.Popen([sys.executable, "-B", "-c", hold], cwd=self.repo)
        try:
            deadline = time.monotonic() + 10
            while not (self.repo / "ready").exists():
                self.assertTrue(p.poll() is None and time.monotonic() < deadline)
                time.sleep(.02)
            self.commit("--wait-seconds", "0", "base", error="blocking-worker")
            self.assertFalse(self.git("diff", "--cached", "--name-only"))
            with subprocess.Popen([*self.cli, "base"], cwd=self.repo, stdout=subprocess.PIPE) as a, \
                    subprocess.Popen([*self.cli, "other"], cwd=self.repo, stdout=subprocess.PIPE) as b:
                time.sleep(.25)
                self.assertIsNone(a.poll())
                self.assertIsNone(b.poll())
                p.kill()
                p.wait(timeout=10)
                self.assertEqual([a.wait(timeout=15), b.wait(timeout=15)], [0, 0])
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
        self.assertEqual({self.git("diff", "--name-only", "HEAD~2", "HEAD~1"),
                          self.git("diff", "--name-only", "HEAD~1", "HEAD")}, {"base", "other"})
        self.assertFalse(self.git("diff", "--cached", "--name-only"))
        with git_transaction("new operation", repo=self.repo, wait_seconds=0) as tx:
            self.assertTrue(tx.git("rev-parse", "HEAD"))
        with self.assertRaisesRegex(RuntimeError, "ended"):
            tx.git("status")


if __name__ == "__main__":
    unittest.main()
