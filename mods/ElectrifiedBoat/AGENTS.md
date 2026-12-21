# ElectrifiedBoat index

Start with [repository index](../../AGENTS.md) for shared rules and knowledge.

- [Architecture](ARCHITECTURE.md):
  ModActor, Boat attachment lifecycle, external power socket, and cleanup.
- [Mod rules](MOD-RULES.md): exact stock identities and mutation limits;
  read when changing the mod or investigating a failed build or game test.
- [Game-derived sources](GAME_DERIVED_SOURCES.md): fingerprinted source and
  reflected contracts.
- [Candidate producer](build_electrified_boat.py): prepares the LogicMod ZIP and
  shared release manifest; the shared installer reads its layout.
- [Changelog](CHANGELOG.md): player-facing notes for the next Nexus release.
- [Boat socket knowledge](../../docs/boat-resource-socket-architecture-knowledge.md):
  stock module and socket ownership.
- [Cooked-asset knowledge](../../docs/voyage-cooked-asset-toolchain-knowledge.md):
  weak actor arrays and DML discovery behavior.
