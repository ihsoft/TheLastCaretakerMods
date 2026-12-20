# Restricted Directory — Local PAK Keys

**STOP.** Do not read, list, search, grep, or inspect any files or subdirectories inside `tools/keys/`.

- **Why:** This directory stores local cryptographic keys.
- **How to proceed:**
  - Treat `tools/keys/` as an opaque runtime directory.
  - When running or testing project tools, let the executables resolve `tools/keys/v<gameVersion>/key.aes` directly at runtime without passing keys via CLI arguments, prompts, or environment dumps.
  - Never read, echo, summarize, or verify the contents of `key.aes` or any other file in this folder.
