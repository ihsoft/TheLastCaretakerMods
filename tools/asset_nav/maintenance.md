# AssetNav implementation and tests

[AssetNav query index](AGENTS.md)

| Responsibility | Owner |
| --- | --- |
| Stock inventory, strict export recovery and published reader identity | [Voyage Tools inspection](../voyage_tools/inspection.py) |
| Package entry point | [`__main__.py`](__main__.py) |
| CLI, source checks, schema upgrades, batches and publication | [cli.py](cli.py) |
| Cooked mod snapshots, provider conflicts and possible consumers | [mods.py](mods.py) |
| Saved project inventories, freshness and cooked path comparisons | [projects.py](projects.py) |
| Loose UE 5.8 exports, object metadata and package header references | [editor.py](editor.py) |
| Temporary combined queries, ID remapping and package ownership | [overlay.py](overlay.py) |
| Cross-build evidence and local mod review | [compare.py](compare.py) and [impact.py](impact.py) |
| USMAP layouts, schema paths to exports and cooked mod review | [schemas.py](schemas.py) and [compatibility.py](compatibility.py) |
| Reference extraction, traversal and offline snapshots | [graph.py](graph.py) and [HTML template](graph.html) |
| Local fields, template resolution, effective values and search | [properties.py](properties.py) |
| Kismet expressions and binding declarations | [kismet.py](kismet.py) |
| Blueprint operation storage and lookup | [logic.py](logic.py) |
| Blueprint event entries, call receivers and traversal | [call_sites.py](call_sites.py) and [calls.py](calls.py) |
| Blueprint parameters, expressions and local definitions | [values.py](values.py) and [operands.py](operands.py) |
| Blueprint branches, saved continuations and reaching writes | [control.py](control.py) |
| Values, effects and branch checks across Blueprint calls | [interprocedural.py](interprocedural.py) and [conditions.py](conditions.py) |
| Blueprint handlers passed through function parameters | [blueprint_delegates.py](blueprint_delegates.py) |
| Class hierarchy, declaration storage and queries | [native.py](native.py) |
| Instance field candidates and UMG tree traversal | [access.py](access.py) |
| Win64 UE 5.8 registration tables and signatures | [registration.py](registration.py) |
| Native evidence, storage and queries | [behavior.py](behavior.py) |
| Dispatch wrappers, direct transfers and calls | [dispatch.py](dispatch.py) |
| Native delegate sites, event fields and guards | [delegates.py](delegates.py) |
| Local register tracing for delegate arguments | [flow.py](flow.py) |

Keep game-specific behavior in the repository. Follow the
[toolchain maintenance guide](../toolchain-maintenance.md) for reader updates.
Run the package tests from the repository root. The second command checks
the shared reader that supplies the index.

```powershell
python -m unittest discover -s tools/asset_nav/tests
python -m unittest tools.voyage_tools.tests.test_inspection
```

After a change to stored data, compare an isolated `--run` with the active
catalog on matching inputs. Check coverage, individual reference fields
and the [nested widget example](examples/widgets.md#check-nested-widget-overrides)
before replacing the active index.
