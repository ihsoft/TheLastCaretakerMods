# ElectrifiedBoat architecture

The additive DML actor watches wall-socket attachment events. For an Electric
Wall Socket attached to a Boat, it resolves a suitable stock electric port
from the Boat's owned actors and registers an external socket with the Boat's
module grid. On restoration, the same attachment path rebuilds the connection.
EndPlay removes only a registration still owned by that socket; stock sockets
away from a Boat keep their original behavior.

The package entry is `/Game/Mods/ElectrifiedBoat/ModActor.ModActor_C`.
[GAME_DERIVED_SOURCES.md](GAME_DERIVED_SOURCES.md) identifies the stock classes
and version-bound contracts. [Mod rules](MOD-RULES.md) give mutation limits.

## Editor support

The [project](Project/Voyage.uproject) contains the authored actor and two
stock Blueprint stubs. Only the actor ships. The editor plugin retains the
`ElectrifiedBoatGenerator` module name because the saved graph references
its [weak array node](Project/EditorSupport/Source/ElectrifiedBoatGenerator/WeakActorArrayGetNode.h).
The module is `UncookedOnly`. It compiles the existing graph without regenerating it.
The generated Voyage mirror exposes `OwnedActors` as a read-only weak array.
Keep the custom node. A saved standard array-get node can compile with a
strong object temporary for a weak element. Check for `EX_ArrayGetByRef`
in the cooked helper after compiler changes.

After changing this contract, run the [weak reference test](Project/Tests/test_owned_actors.py).
It checks that the compiled helper returns the correct actor at each index
and preserves the null entry between them. Boat registration and save
restoration still require a game check.

```sh
python -B -m tools.voyage_tools.editor_tests mods/ElectrifiedBoat/Project/Voyage.uproject
```
