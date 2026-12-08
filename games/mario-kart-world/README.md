# Mario Kart World profile staging

This is intentionally **not an active profile**. The [local inventory](../../docs/mkw/research/local-inventory-180.md) matches reference IDs for 1.8.0; profile.ini is still pending. The local dump folder named base must not be mistaken for numeric version 0. Generate and review the profile with numeric version 917504 and the actual verified module IDs before activation.

Use the existing [profile format](../../docs/profile.md) and [local handoff](../../docs/mkw/README.md). Once verified, this directory holds profile.ini, patches/*.ini, asm/*.s and custom_shaders/ only as needed. Keep local.ini and generated game data private. No fake build IDs, title IDs, patch offsets or placeholder success states.

## Approved memory defaults

Use the verified-profile settings in [hybrid memory implementation](../../docs/mkw/research/ounce2nx/memory-implementation.md). The mandatory lazy mode is now available; no active profile exists yet.
