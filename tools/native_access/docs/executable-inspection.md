# Executable inspection

For a reflected callback's owner, flags or signature, start with
[AssetNav reflection](../../asset_nav/examples/native.md#reflected-classes-and-functions)
when available. For direct calls and delegate operations, check
[native evidence](../../asset_nav/examples/native.md#native-calls-and-subscriptions) first.
Continue here when coverage is missing or inconclusive.

For Python callers, `tools.native_access.inspect_image(game, queries, ...)`
returns name and reference evidence. For the member check below,
`tools.native_access.inspect_native_members(exe, offsets=...)` returns
the records and candidate count without creating a report.

Use the same offline Win64 image reader as the mapping generator for a
focused name or address check. Install [the Python dependencies](../../mappings/docs/mappings.md)
for `pefile` and `capstone`. The host reads the shipping file without loading
it as a program. No running game or separate inspector installation is needed.

```text
python -m tools.native_access names VoyageInputControlsComponent GetProvidedActions --references
python -m tools.native_access names --rva <build-relative-address> --save
```

The result identifies the Steam build and preferred image base. Use only
RVAs from the same build. Substring queries match ASCII identifiers without
case sensitivity in ASCII and UTF-16LE strings in the read-only and writable
data sections. A match points to the start of the containing string.
A zero count is valid. Add `--references` for candidate pointers, common
RIP-relative loads and direct branches to matching strings. An explicit
`--rva` always requests references to that address. Convert a preferred
virtual address to an RVA by subtracting the reported image base.

`--limit` bounds the names searched for references and the sites shown per
target. `--save` keeps the full result under `Tmp/inspection/` and returns
`reportPath`. Narrow a reference search to at most 100 targets. These are
candidate sites, with incomplete instruction and section coverage. A name
or a nearby instruction does not prove ownership or runtime dispatch.

For member offsets use the existing Python decoder. It checks memory operands
inside function ranges. Pass `python -B -m tools.native_access members <exe> <new-output.json> --offset <hex>`
with the matching shipping executable and a fresh output under `Tmp/`.
Repeat `--offset` for multiple fields. For a known instruction window use
`--start-va <preferred-VA> --size <bytes>` instead. Keep the build identity
with that diagnostic and repeat the query after an update.
