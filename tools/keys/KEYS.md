# Local PAK Keys

Voyage Tools uses a local AES key when an encrypted stock `.pak` archive contains a requested font. Ordinary IoStore asset inspection does not require a PAK key.

## Directory Structure & Setup

Store the 64-character hexadecimal key on a single line in `v<gameVersion>/key.aes` inside this directory—for example:

```text
tools/keys/v0.12.0.656598/key.aes
```

* The `0x` prefix is optional.
* **Never commit real keys** to the repository (subdirectories here are excluded via `.gitignore`).
* If the matching key is missing or invalid, BPT logs a warning and falls back to a system font for the affected text without trying keys from other versions. Existing previews retain their embedded fonts.

## How to Extract the Key

AES keys are specific to each game build. To extract the key from your local game installation:

1. Locate `VoyageSteam-Win64-Shipping.exe` in your game installation directory (`...\Voyage\Voyage\Binaries\Win64\`).
2. Unpack the SteamStub wrapper by dropping `VoyageSteam-Win64-Shipping.exe` into [SteamStub v3 Unpacker](https://illusory.dev/steamstubunpacker/) and saving the unpacked executable.
3. Drop the unpacked executable into [AES Dumpster](https://illusory.dev/aesdumpster/) to scan for the key.
   * *Note:* The scanner may return multiple candidates (such as engine float constants); use the 256-bit high-entropy key (e.g., `0x48B0...` rather than `0x0000...803F...`).
   * You can also run [GHFear/AESDumpster](https://github.com/GHFear/AESDumpster) locally from source.
4. Create a folder matching your game version (e.g., `v0.12.0.656598`) in this directory and save the hexadecimal key string into `key.aes`.
