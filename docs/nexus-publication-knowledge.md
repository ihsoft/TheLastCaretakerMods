# Nexus releases and mod pages

Use the [Python CLI](../tools/nexus/__main__.py) from the repository root
for published pages owned by the account and listed in
[targets.toml](../tools/nexus/targets.toml). Only `publish` and `page --apply`
change Nexus. Use each only for the release or page edit the user requested.
Page edits are independent of file publication.

Pass a plain text file containing the personal API key before the subcommand.
Keep the key outside the repository and out of command arguments and logs.
Replace angle-bracket placeholders, including `<mod>` with the configured
repository name. Each output line is JSON for one mod.

## Check published releases

```text
python -B -m tools.nexus --key-file <path> status
python -B -m tools.nexus --key-file <path> status --mod <mod> --wait 300
```

Omit `--mod` to check all configured mods. `verified` covers the latest
retained ZIP against the Nexus archive, page version, changelog, requirements,
scan state, active files and the primary shown without credentials.
The latest release can be an alternative, or even archived after a branch
closes. Compare `public_primary_id` with `primary_version_id`, not necessarily
with `version_id`. This check does not download every alternative or prove
game compatibility. `has_description` reports whether public page text exists.

## Publish a retained release

Follow the [release rule](release-and-installation-rule.md#publish-a-prepared-release)
for the exact ZIP, release number, changelog, active Updates and branch choice.
The CLI accepts single-part uploads up to 100 MiB. Configure each mod's
`dependencies` explicitly, using the named version ranges in `targets.toml`.
Use an empty list for a mod with no requirements.

```text
python -B -m tools.nexus --key-file <path> plan --mod <mod> --update <update>
python -B -m tools.nexus --key-file <path> publish --mod <mod> --version <number> --update <update>
```

Review the planned action, primary flag, target Update and requirements.
`--version` is the retained release number as an integer. Omit `--update`
only for a sole supported existing branch. A `new-version` requests archival
of the predecessor in that chain. A `new-file` starts a separate chain.
The CLI records its ID automatically. Review the resulting per-mod
`files` change with the release. Other mods keep their own bindings.

For a standalone branch change, `transition --mod <mod> --to <update>`
only lists manual steps. Preserve the global page version when promoting
an older release. Check both files before a switch. Removing an Update
from the configuration cannot archive its file on Nexus.

### Interpret the result

For `publish` and `status`, check each action and the exit code. Both return
nonzero when any selected mod needs attention. A nonzero exit after upload
can mean the file already exists.

| Result | Next action |
| --- | --- |
| `await-scan` or `await-public` | Run `status --mod <mod> --wait 300` to resume checking without another write. `--wait` sets the polling budget in seconds per mod, defaulting to 300 for publication and 0 for status. |
| `review-files` | Inspect `unexpected_files` against the intended active branches. Confirm any manual archival with another status check. |
| `missing-dependencies` or `add-changelog` | Check the configured ranges or numbered notes before resuming the authorized publication. Conflicting requirements and unexpected DLC need review. |
| `blocked` | Read the reason. Resolve ownership, target, file identity or other reported conflicts before retrying. |

If a write leaves `Tmp/Nexus/<mod>.json`, keep this recovery file and
the exact release inputs. Resume the same authorized `publish` command
with the same arguments. If the outcome is still uncertain, inspect the
remote file and notes. Never delete the checkpoint to force another upload.

## Edit page text

```text
python -B -m tools.nexus --key-file <path> page --mod <mod>
python -B -m tools.nexus --key-file <path> page --mod <mod> --export Tmp/Nexus/<draft>
python -B -m tools.nexus --key-file <path> page --mod <mod> --from Tmp/Nexus/<draft>
python -B -m tools.nexus --key-file <path> page --mod <mod> --from Tmp/Nexus/<draft> --apply
```

The first command shows current metadata. Export to a new temporary
directory. Edit `summary.txt` or `description.bbcode` in UTF-8. The summary
allows up to 350 characters after whitespace normalization. Use ordinary
line breaks in the full BBCode description. Neither field can be cleared.
Leave `original.json` intact as the comparison baseline. The name, category
and tags are read-only in this CLI.

Review the diff from `--from` before applying. Only changed text fields
are sent. `unchanged` skips the write and `updated` confirms the saved text
by reading it back. If the same field changed remotely, export a fresh
draft and merge the edits. If a write cannot be confirmed, read the live
page before retrying. Keep the draft until the edit is verified.

## Manual page preparation

The CLI does not create a mod page. When using the site for a separately
requested manual operation, recheck the current controls.

1. Determine whether the mod already has a Nexus page. A repository
   `version.txt` value of `0` does not answer that question. Compare the proposed
   release with the existing downloadable files through the release workflow,
   including parallel files for still-supported game Updates.
2. Create or update the page and upload the selected ZIP in the intended file
   category. Enter the target release number as a plain integer in the file-version
   field, such as `1`, not `1.0`. Use the prepared player-facing changelog.
3. Confirm the saved file's category, version and identity. Distinguish a
   prepared page, a saved file in a draft, and a public file listing. An enabled
   Publish control or an opened public-page tab is not evidence that the exact
   file is public.
4. Inspect the public listing and version after publication, or use the user's
   explicit report that he completed the final step. State which evidence was
   used. Publication completes the handoff of the locally finalized version.

The site's controls can change. Verify each transition through the current
visible state rather than treating this sequence as a fixed automation API.

## If the site behaves unexpectedly

- For images, use the visible upload action. Complete any crop dialog and wait
  for the resulting preview or gallery image; transfer completion alone is not
  the final state.
- If Save is disabled, check the form's required fields and saved section state.
  A displayed category may still require an explicit selection; disabled Save
  may also mean there are no pending changes.
- After navigation or upload, check the resulting page or section. If a control
  appears to do nothing, inspect its destination or state before retrying.

Nexus's [guidance for mod authors](https://help.nexusmods.com/article/136-best-practices-for-mod-authors)
also covers descriptions, images and file categories.
