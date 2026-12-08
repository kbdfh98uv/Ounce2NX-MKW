# Mario Kart World profile staging

This is intentionally **not an active profile**. No profile.ini is committed until the actual 1.8.0 dump has been identified and its module IDs verified.

Use the existing [profile format](../../docs/profile.md) and [local handoff](../../docs/mkw/README.md). Once verified, this directory holds profile.ini, patches/*.ini, asm/*.s and custom_shaders/ only as needed. Keep local.ini and generated game data private. No fake build IDs, title IDs, patch offsets or placeholder success states.

## Approved memory defaults

Use the verified-profile settings in [hybrid memory implementation](../../docs/mkw/research/ounce2nx/memory-implementation.md). The mandatory lazy mode is now available; no active profile exists yet.
