# More Macros gameplay checks

## Dispatch and rebinding

Test a custom action twice, hold its key and then release and press again.
Check that the result replaces the stock error and that holding does not
repeat the operation. Assign a stock macro to the same slot, then switch
back without restarting. Check the keyboard and number pad mappings.
For discovery changes, also try the [independent extension](../HelloMacro/ARCHITECTURE.md#discovery-checks).

## Fill Tasks

Bind Fill Tasks, track a repair and a multi-unit recipe sharing a material,
and put part of the total in the backpack. Verify the combined shortfall.
Before opening Tasks, check the HUD counts for both a fully supplied
component and a partially supplied one. Move an item manually and check the
counts again before opening Tasks. Compare them with the Tasks screen.
Press again to check that no excess transfers. Check a direct item,
an empty task list and a container with nearby access disabled. Rebind the
action and check that the hint, old slot and new slot follow the assignment.

## Harvest Pears

Start with a known backpack pear count and nearby orchard
tree count. With only unripe or absent fruit, the card must report
`Picked/trees: 0/<tree count>`. Press once with ripe fruit, then press again
before new fruit ripens. The backpack gain must match the first card's picked
count, and the second press must neither add the same fruit again nor leave
extra pear pickups on the ground. Check that non-orchard plants are excluded
from the tree count. Repeat with a full backpack to confirm that fruit remains
on the tree.
