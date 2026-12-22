# Nexus releases and mod pages

Use the [Python CLI](../tools/nexus/__main__.py) from the repository root
for pages owned by the account. Only `draft --apply`, `publish` and
`page --apply` change Nexus. Use each only for the release or page edit
the user requested.

The public `gallery` check needs no API key. For other commands, pass a
plain text file containing the personal API key before the subcommand.
Keep the key outside the repository and out of command arguments and logs.
Replace angle-bracket placeholders, using the repository directory name
for `<mod>`. Each output line is JSON for one mod.

## Mod-owned page files

Maintain the player-facing text in `mods/<Mod>/Nexus/` in UTF-8. The files
describe the current mod across its supported branches. They stay outside
the release ZIP.

- Write `summary.txt` separately in plain text, up to 350 characters after
  whitespace normalization.
- For a new page, copy the [description template](../tools/nexus/description.template.bbcode)
  to `description.bbcode`. Select the install instructions that match the ZIP,
  fill in the mod-specific details and remove all `{{...}}` notes, placeholders
  and unused alternatives. Keep ordinary line breaks and check the exact
  INI and plugin paths. Follow the template for emphasis and section order.
- Keep publication images in `Nexus/Slideshow/` under the mod. Name the
  primary image `Cover.png` (or `Cover.jpg` for JPEG) and give the other
  files descriptive names such as `TechTreeDemo.png`. Keep the original
  image format. Media can exist before the first publication.
- After [manual publication](#manual-page-preparation), use
  [register](#register-a-published-mod) to create `publication.toml`.
  Until then, the local texts and images remain drafts outside the normal
  release and gallery checks.

A publication file contains the numeric page ID from the game URL, explicit
dependency names and an inline table mapping Update numbers to **file IDs**.
Use the chain ID, which stays the same across versions of that file.
This example uses illustrative IDs.

```toml
page = 123
dependencies = ["DML"]
files = { 8 = "1234567" }

[gallery.images]
"Cover.png" = "321"
"TechTreeDemo.png" = "317"
```

Use `dependencies = []` for a standalone mod. Keep only the active game
Updates (primary first) and shared dependency version ranges in
[targets.toml](../tools/nexus/targets.toml). A page must belong to one
configured mod. Changing the global Updates leaves existing bindings intact.

## Prepare an unpublished page

Create the page on Nexus and save it as a draft with the intended name,
category, permissions and gallery. Keep the first file slot empty. Prepare
the [local texts and images](#mod-owned-page-files) and the
[retained V1](release-and-installation-rule.md#finalize-a-release-locally).
For an unregistered mod, use the number from its Nexus URL and the primary
Update. Include `--dependency <name>` for each required dependency from
`targets.toml` on both commands. Omitting it means no dependencies.

```text
python -B -m tools.nexus --key-file <path> draft --mod <mod> --page <number> --version 1 --update <N>
python -B -m tools.nexus --key-file <path> draft --mod <mod> --page <number> --version 1 --update <N> --apply
```

Review the page number, title, matched images, text diff, dependencies,
file name and changelog before applying. The preview saves a temporary
association in `Tmp/Nexus/<mod>.draft-review.json`. The draft must belong to
the account in The Last Caretaker and have no files or release notes.
The site's initial version label can be `1.0`. The uploaded file uses `1`.

`--apply` checks the review, updates the descriptions, then uses the normal
upload and changelog workflow. Draft summaries are read through the
[GraphQL mod query](https://graphql.nexusmods.com/) because v1 hides them
and v3 batch results may be stale. If readback fails, repeat the preview and check the
diff before resuming. Keep `Tmp/Nexus/<mod>.draft.json` and the selected
release intact. Only a recorded attempt can resume after file creation.
The scan wait defaults to 300 seconds. If `await-scan` remains, repeat
the same command with `--apply` to recheck the existing file.

`draft-ready` confirms the private release. Review the page on the site,
including its title, and publish it there when authorized. Then
[register the public release](#register-a-published-mod). The draft command
never sets visibility or writes `publication.toml`.

## Register a published mod

Use the exact numbered ZIP from the [local release handoff](release-and-installation-rule.md#finalize-a-release-locally)
for the first upload. Set the file description to `For Update <N>`
and wait for scan clearance and a public primary download. Keep the
original gallery files in `mods/<Mod>/Nexus/Slideshow/`. Matching images
requires Pillow with WebP support from the
[shared image dependencies](../tools/voyage_tools/docs/toolchain-maintenance.md#python-dependencies).

```text
python -B -m tools.nexus --key-file <path> register --mod <mod>
python -B -m tools.nexus --key-file <path> register --mod <mod> --apply
python -B -m tools.nexus --key-file <path> status --mod <mod>
```

Registration only reads Nexus. The first command previews the proposed
`publication` settings. Check the file chains, dependencies, gallery order
and any `local_only` images. Include the same `--page` or `--update` options
on both registration commands if you used them to resolve ambiguity.

`--apply` repeats discovery, imports the missing files listed in `import_text`
and creates `publication.toml` last. It never replaces an existing registration
or local draft. After `registered`, run `status` and review the local changes
under `mods/<Mod>/Nexus/`.

| Registration result | What to check |
| --- | --- |
| `different_text` lists fields | Compare the preserved drafts with `page --local` before deciding which edits to keep. |
| `release_action` is `add-changelog` | The numbered notes are missing on Nexus. Registration leaves them untouched. |
| `review_file_descriptions` has entries | Compare each file's actual and expected label. A nonstandard description can prevent `status` from verifying the release. |
| `blocked` | Resolve the reported conflict before retrying. If the mod is already registered, run `status`. |

### How registration matches a release

- The CLI searches unregistered pages owned by the account for a unique
  match to the retained ZIP by release number, size and SHA-256. Use
  `--page <number>` to narrow the search if necessary. The ZIP must still match.
- Active chains are bound by their Update labels. For one unlabeled file
  the sole supported Update is the default. With multiple supported Updates
  specify `--update <N>` for that file. Multiple chains require distinct
  labels and the configured primary. Each branch must have the same
  requirements, with exact ranges known in `targets.toml`.
- Registration reads public gallery images without credentials and compares
  dimensions and sampled RGB values to tolerate recompression. Missing or
  ambiguous matches and cover mismatches stop registration. Use the original
  still images, up to 32 megapixels and 32 MiB per remote image.

## Check the gallery

```text
python -B -m tools.nexus gallery
python -B -m tools.nexus gallery --mod <mod>
```

Use `gallery` for all configured mods or select one with `--mod`. It needs
no API key or retained ZIP. Both `gallery` and `status` fetch bound images
from the public gallery without credentials and compare them in memory.
Image comparison uses the same [Pillow setup](#register-a-published-mod)
as registration.
`image_ids` gives the current Nexus order and `cover_id` identifies the
public primary image. Confirm each match before recording its ID.

In `[gallery.images]`, map quoted filenames to quoted image IDs in the
intended display order. Keep that order when editing the TOML. The CLI
recognizes the cover by its filename regardless of position. To keep an
unpublished alternative, add `[gallery]` with a line such as
`local_only = ["CoverAlternate.png"]` above `[gallery.images]`.

The check compares filenames, IDs, relative order and the selected cover.
`content_checked` counts bound pairs present on both sides. The check skips
`local_only` images and reports missing or unbound files separately.
`differences.content` identifies each mismatched filename and Nexus ID with
either the two image sizes or the mean absolute RGB difference. To tolerate
recompression, matching uses a 64 × 48 grid and accepts a mean difference
of up to 5 per channel on a 0–255 scale. Small edits can go undetected.

A mismatch returns `review-gallery` and a nonzero exit code. Invalid bindings
or an image that cannot be downloaded or decoded return `blocked`.
The CLI never uploads, reorders or deletes images.

## Check published releases

```text
python -B -m tools.nexus --key-file <path> status
python -B -m tools.nexus --key-file <path> status --mod <mod> --wait 300
```

Omit `--mod` to check all configured mods. `verified` covers the latest
retained ZIP against the Nexus archive, page version, changelog, requirements,
scan state, active files, local page texts, gallery and the primary shown without credentials.
The latest release can be an alternative, or even archived after a branch
closes. Compare `public_primary_id` with `primary_version_id`, not necessarily
with `version_id`. This check does not download every alternative or prove
game compatibility. `has_description` reports whether public page text exists.
`page_text.fields` lists differences against the maintained texts. The CLI
reads the individual v1 summary and v3 full description, since the v3 batch
summary can lag a saved edit.

## Publish a retained release

Follow the [release rule](release-and-installation-rule.md#publish-a-prepared-release)
for the exact ZIP, release number, changelog, active Updates and branch choice.
The CLI accepts single-part uploads up to 100 MiB.

```text
python -B -m tools.nexus --key-file <path> plan --mod <mod> --update <update>
python -B -m tools.nexus --key-file <path> publish --mod <mod> --version <number> --update <update>
```

Review the planned action, primary flag, target Update, requirements and
`page_text.diff`. The diff runs from Nexus to the local texts. If the ZIP
is already verified and only text differs, the plan says `update-page`.
Use the [page command](#edit-page-text) for an independent text edit.

For a release with changed texts, `plan` saves the comparison for that
release number and Update. `publish` checks it before uploading, registers
the verified file and dependencies, then sends only changed page fields
and reads them back. An unchanged page needs no text write.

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
| `review-page` | The release checks passed but local page text differs. Inspect `page_text.fields` and preview with `page --local`. |
| `review-gallery` | Inspect `gallery.differences` and [check the gallery](#check-the-gallery) separately. File publication does not change images. |
| `missing-dependencies` or `add-changelog` | Check the configured ranges or numbered notes before resuming the authorized publication. Conflicting requirements and unexpected DLC need review. |
| `blocked` | Read the reason. Resolve ownership, target, file identity or other reported conflicts before retrying. |

If a write leaves `Tmp/Nexus/<mod>.json`, keep this recovery file and
the exact release inputs. If you need to refresh the text comparison,
run `plan` for the same release and Update. It can recognize a new chain
from the interrupted attempt before its ID is in `publication.toml`.
Resume the same authorized `publish` command
with the same arguments. If the outcome is still uncertain, inspect the
remote file and notes. Never delete the checkpoint to force another upload.
If registration succeeded but the page update failed, inspect `page --local`
and resolve the text separately. Run `status` to check the complete result.

## Edit page text

```text
python -B -m tools.nexus --key-file <path> page --mod <mod>
python -B -m tools.nexus --key-file <path> page --mod <mod> --local
python -B -m tools.nexus --key-file <path> page --mod <mod> --local --apply
```

The first command shows current metadata. Edit the [mod-owned files](#mod-owned-page-files),
preview with `--local` and review the diff before applying. This updates
the page without uploading a file or changing the release number.

Each mod has one temporary comparison at `Tmp/Nexus/<mod>.page.json`.
`plan` and `page --local` replace it for their respective operations.
`status` leaves it alone. If either text changes locally or remotely after
the preview, review a fresh diff before writing. Check for manual edits
already present at preview time and merge them into the local files as
needed. Neither command can infer the intent of those edits.

### Export a separate draft

```text
python -B -m tools.nexus --key-file <path> page --mod <mod> --export Tmp/Nexus/<draft>
python -B -m tools.nexus --key-file <path> page --mod <mod> --from Tmp/Nexus/<draft>
python -B -m tools.nexus --key-file <path> page --mod <mod> --from Tmp/Nexus/<draft> --apply
```

Export to a new temporary directory to inspect a remote edit or prepare
a separate draft. Keep any accepted edits in the mod-owned files as well.
Neither field can be cleared.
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
2. Create or update the page. For a new empty draft, you can
   [prepare V1 through the CLI](#prepare-an-unpublished-page) before publishing.
   For a manual upload, add the selected ZIP in the intended file category.
   Enter the target release number as a plain integer in the file-version
   field, such as `1`, not `1.0`. Use the prepared player-facing changelog.
3. Confirm the saved file's category, version and identity. Distinguish a
   prepared page, a saved file in a draft, and a public file listing. An enabled
   Publish control or an opened public-page tab is not evidence that the exact
   file is public.
4. Inspect the public listing and version after publication, or use the user's
   explicit report that he completed the final step. State which evidence was
   used. Then [register the mod locally](#register-a-published-mod) if it
   has no publication file yet.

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
