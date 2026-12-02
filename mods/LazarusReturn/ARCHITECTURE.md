# Lazarus Return architecture

The implementation below describes the game-tested bytecode candidate. The current BPT candidate uses the [build workflow](BUILD.md) and awaits a completed-human cycle in game.

## Completed-pod ejection

The mod overrides `/Game/Blueprints/Modules/Utility/HumanGrowing/BP_Module_Lazarus_Rack`. Its cooked event graph contains the physical ejection sequence. After detaching the pod and restoring its physics, the rack clears `EjectingCurrent` and calls `CompleteTask()`. The patch redirects this call to a block appended to the same function. The block calls `CompleteTask()` once and reads `bHasHumanCurrent` from the local reference to the ejected pod. A false value resumes the stock sequence immediately.

For a completed human the block transfers items from the rack's `Inventory` to its `OutputInventoryNew`. Each iteration selects the last occupied source slot and calls the destination's `TransferSlot` with automatic slot placement. An empty source or a transfer that moves zero items ends the loop. Any items the destination could not accept stay in the source inventory. The rack's existing `BP_Physical_Inventory_Output` handles world spawning from the output inventory.

## Game updates

The installed container supplies the entire rack package. A game update or another mod that changes this same package can therefore conflict with the override. The producer derives a new candidate from the installed stock rack. It identifies the ejection sequence, preserves the stock continuation address and checks the packed exports against stock outside the intended branch.

Recovery of leftover items after completed-human ejection is game-validated on Steam build `25982825`. For a changed rack, use the [build and gameplay checks](BUILD.md).
