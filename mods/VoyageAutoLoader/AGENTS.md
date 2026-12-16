# VoyageAutoLoader index

Historical mod, unsupported since game Update 6. Exclude it from routine
updates and migrations under the [repository rule](../../docs/repository-hygiene-rule.md#repository-work).

Start with [repository index](../../AGENTS.md) for shared rules and knowledge.

- [Architecture](ARCHITECTURE.md):
  sidecar discovery, menu/gameplay phases, and entry-actor lifecycle.
- [Mod rules](MOD-RULES.md): sidecar defaults, DML coexistence, and loader
  boundaries; read when changing the mod or diagnosing an unexpected result.
- [Candidate producer](Build-VoyageAutoLoader.ps1): builds, generates, cooks,
  packages, and validates the four-package asset-only loader.
- [Changelog](CHANGELOG.md): player-facing notes for the next Nexus release.
- [Descriptor contract](DESCRIPTOR.md): accepted fields and runtime limits.
- [DML proposal](DML-PROPOSAL.md): external proposal context only; it is not
  an implementation or release contract.
- [Cooked-asset knowledge](../../docs/voyage-cooked-asset-toolchain-knowledge.md):
  DML discovery and package identity when comparing loaders.
