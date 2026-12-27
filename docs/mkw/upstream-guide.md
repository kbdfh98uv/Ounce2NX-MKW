# Inherited Ounce2NX usage

> [!NOTE]
> **Historical documentation — project discontinued (2026-12-27).** This page preserves the evidence and limitations recorded at the time. Open items are not an active work plan. See the [final project status](final-status.md).

Archived from the fork's prior README. The fork's development has ended; these are inherited historical instructions, not active MKW support. These instructions concern upstream tools and profiles, not an MKW release. The upstream download is not this fork.

## Upstream capabilities and usage

The instructions below describe the inherited Ounce2NX tools and supported upstream titles; **they do not imply Mario Kart World support**.

Ounce2NX runs Switch 2 games natively on a Switch 1, from your own game
dumps. Each game gets its own installable NSP.

The game's code runs directly on the Switch 1. Ounce2NX fills in what the
Switch 1 is missing and converts the game's shaders for its GPU.

### Upstream games (work in progress)

- Pokopia
- Mario Tennis Fever
- Fast Fusion

Other games are untested.

## What you need

- A Switch 1 with Atmosphère, signature patches and an NSP installer
- Your own dump of the game: its `exefs` and `romfs` folders, or a `.nup`
  file
- Your console's keys (`prod.keys`)
- A PC with Linux, or Windows with WSL2
- A way to copy files to the SD card: an FTP app on the Switch, USB, or a
  card reader
- ffmpeg, if you want to re-encode a game's movies

## Getting started

1. Download `Ounce2NX-x86_64.AppImage` from [Releases](https://github.com/traumzip/Ounce2NX/releases) and
   start it:

   ```bash
   chmod +x Ounce2NX-x86_64.AppImage
   ./Ounce2NX-x86_64.AppImage
   ```

2. In **Setup**, choose your keys file.
3. In **Console**, choose how to reach the SD card and test the connection.
4. In **Games**, open your game (or add one with **New game…**) and follow
   its steps: choose the dump, build the title, build the shader pack, copy
   everything to the console.
5. On the Switch, install `/switch/ounce2nx/install/<Name>.nsp` with your
   NSP installer. Then start the game from the home screen.

You can change each game's settings in the **Ounce2NX** app in the homebrew
menu.

To copy the files yourself, see
[docs/usage.md](../usage.md#copying-by-hand).

## Windows (WSL2)

Run the AppImage in WSL2 with Ubuntu.

- The window needs the OpenGL drivers:
  `sudo apt install libgl1-mesa-dri`
- Movie re-encoding needs ffmpeg: `sudo apt install ffmpeg`
- WSL2 gets half of your PC's memory. If a shader pack build runs out of
  memory, give WSL2 more in WSL Settings and restart it with
  `wsl --shutdown`.
- Keep your dump in the Linux file system, for example in your home folder.
  Reading from `/mnt/c` is slow.
- USB copying is tested on Linux, not in WSL2.

## Building from source

With devkitPro installed:

```bash
./scripts/bootstrap.sh
source scripts/env.sh
make shader-tools
make gui
```

Details in [docs/building.md](../building.md). The command line tools are
in [docs/usage.md](../usage.md).

## Documentation

- [docs/gui.md](../gui.md): the desktop app
- [docs/usage.md](../usage.md): the command line tools
- [docs/building.md](../building.md): building from source
- [docs/profile.md](../profile.md): game profiles
- [docs/faq.md](../faq.md): questions and answers
- [docs/licences.md](../licences.md): third-party licences

## Legal

Only use dumps of games you own, on a console you own.

Ounce2NX contains no game files, keys or Nintendo code. Your keys stay on
your PC and are only used to pack the title. What you build from your dump
(titles, shader packs, movie packs) contains game data, so don't share it.

Questions about getting games, keys or dumps will be closed.

Ounce2NX is not affiliated with Nintendo. Nintendo Switch is a trademark of
Nintendo. Game names belong to their owners.

