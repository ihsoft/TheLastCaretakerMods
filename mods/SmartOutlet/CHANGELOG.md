# Changelog

## Next

- Support for Update 8.0 (v0.12.0.656598)
- Aim at a supported storage socket and press V (Interact 3) to select smart
  input, smart output or normal. Each port remembers its own mode. The HUD hint
  shows the next/current modes and their enable/disable percentages.
- Configure available modes and fill thresholds per storage class in the INI.
  Missing modes are skipped; unconfigured storage has no extra action.
- Smart output opens at the high threshold and closes at the low threshold;
  smart input does the reverse. Preserve the enabled state between thresholds
  across saves; missing state starts enabled before thresholds are applied.
- Show enabled ports with a slow green pulse and disabled ports with a faster
  red pulse. Glow can be disabled per mode; normal restores the stock appearance.
- Default smart output for the medium battery opens at 80% and closes at 20%.
- Default smart input for fresh water, salt water and large methane tanks
  opens at 20% and closes at 100%.
- Optionally unlock Tier 11 research for the salt water tank and its ingredients
  alongside the fresh water tank.
