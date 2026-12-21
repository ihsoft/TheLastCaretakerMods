# HelloMacro — isolated More Macros example

Build from the repository root with `python -B -m mods.HelloMacro.build_hello_macro`.
See the [repository index](../../AGENTS.md) for shared workflows and tools.

HelloMacro is an illustrative test mod, not a release or publication target.
Read further only when editing or testing this example, or deliberately using
it as a template for a new action. For work on More Macros itself, start with
[its own index](../MoreMacros/AGENTS.md).

- [Example walkthrough](ARCHITECTURE.md) explains the three assets, the host
  dependency and how to adapt them for an external action. Keep the original
  example and host unchanged when authoring a separate extension.
- [New mod setup](../../docs/new-mod-rule.md) applies when creating a new project.
- [Discovery checks](ARCHITECTURE.md#discovery-checks) distinguish a missing
  picker entry from a component that fails to execute.
- [Changelog](CHANGELOG.md) belongs to the example alone.
