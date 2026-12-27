# FAQ

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](mkw/final-status.md).

### Is this MKW fork still maintained?

No. Development ended on 2026-12-27. This fork is a historical research snapshot, not a playable release. The [final project status](mkw/final-status.md) records the last hardware evidence. No fixes, releases or support are scheduled.

### How does it work?

The game's own code runs directly on the Switch 1 CPU. Ounce2NX fills in
what the Switch 1 is missing: a few newer CPU instructions, some system
calls and services, and the graphics.

### Which games work?

The following describes the inherited upstream profiles, not newly certified compatibility in this discontinued fork. Mario Kart World gameplay was never verified here.

Those with a profile in [`games/`](../games/): Pokopia and Mario Tennis
Fever, and Fast Fusion (in progress). Expect frame-rate drops and some
visual errors. Other games are untested.

### Does it work on stock firmware?

No. Each game is installed as an unsigned NSP, which needs Atmosphère with
signature patches.

### Why do I need my console's keys?

Only to pack the title (NSP) on your PC. Reading the dump needs no keys.
Never share your keyset.

### Why does building the shader pack take so long?

Every shader of the game is translated and compiled for the Switch 1 GPU on
your PC, once per game and update. How long that takes depends on the game
and your PC. A build that stops continues where it stopped.

### The screen stays black.

The console has no shader pack for the game yet. Build it and copy it to the
console.

### The game shows the wrong icon or name on the home screen.

The home screen caches them, even across a reinstall. Open the **Ounce2NX**
app from the homebrew menu, go to **System**, **HOME menu icons**, press
**Check icons**, empty the cache and restart the console.

### Does it run docked?

It is untested. The runtime always draws 1280x720; docked, the console
scales that to the TV.

### What is the Ounce2NX app in the homebrew menu for?

It changes each game's settings. It does not start games: each game starts
from the home screen as its own title.

### Does it run on Windows?

The inherited desktop tooling supported Linux/WSL2. A distinct historical [Windows-native branch report](https://github.com/kbdfh98uv/Ounce2NX-MKW/blob/e9734ec7ae29da9b727db8ec9f679a2b2402acfb/docs/mkw/windows-native-integration.md) documents the experimental portable tooling. Neither is a maintained MKW release.

### How do I report a problem?

This fork is no longer actively triaging problems. For historical context, the former reporting workflow was:

Turn on **Log detail** in the game's **Troubleshooting** settings, play
until the problem shows, then fetch the logs (**Console**, fetch logs in the
desktop app, or `sdftp.py pull-logs`). Share `last.log`, never game files.

### Does it support piracy?

No. Use only dumps of games you own, on a console you own. Ounce2NX ships no
keys, no game files and no download links.
