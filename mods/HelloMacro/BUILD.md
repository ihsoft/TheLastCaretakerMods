# Build and test the HelloMacro example

Keep the sibling MoreMacros project in this checkout and run the
[build command](README.md) from the repository root. The disposable
editor project uses the MoreMacros editor declarations, input placeholders
and BP_MacroCore as compile-time dependencies. The project mirrors the
[More Macros editor contracts](../MoreMacros/BUILD.md#editor-declarations)
for Steam build 27024100. The separate content plugin publishes only
DA_Macro_HelloWorld, T_HelloWorld and BP_HelloWorld in its registry.

Install the candidate with the [shared installer](../../tools/release-installation.md)
using its release manifest, `-ExpectedMod HelloMacro` and `-AllowDirtySource`.
The ZIP places the container in `Voyage/Content/Paks` and the content plugin
descriptor in `Voyage/Mods/HelloMacroCatalogue`. Install both parts.
Keep the dynamic-discovery version of More Macros installed. HelloMacro
has no DML entry point. It requires the host to discover the component,
dispatch the binding and display the result.

After startup, select Inventory and Hello World, bind an unused macro slot,
then press it outside the editor. Expect a HelloMacro card reading Hello World.
Check that Fill Tasks still works independently. Clear the test binding before
removing HelloMacro to avoid leaving a reference in the player's macro settings.
