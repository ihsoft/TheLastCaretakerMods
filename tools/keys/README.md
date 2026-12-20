# Local PAK keys

Voyage Tools uses a local key when an encrypted stock PAK contains a
requested font. Ordinary IoStore asset inspection needs no PAK key.

Store the supplied hexadecimal key on one line in
`v<gameVersion>/key.aes` under this directory, for example
`v0.12.0.656598/key.aes`. The `0x` prefix is optional. Never commit keys.

If the matching key is missing or invalid, BPT warns and uses a system
font for the affected text. It does not try other versions' keys.
Existing previews keep their embedded fonts.
