# Ash Vault

A turn based dungeon crawl for NVDA, played entirely by ear. Every run generates a new vault of rooms and corridors: move with the arrow keys, fight what stands in your way, take what you find, and go deeper until the last floor.

## Requirements

- NVDA 2024.1 or later on Windows.
- No network connection and nothing to download: the sound effects ship inside the add-on.

## Install

1. Download `ashVault-0.3.0.nvda-addon` from the releases page.
2. Open the file, confirm the installation, and restart NVDA.
3. Press `NVDA+Shift+T` to enter play mode.

## Playing

| Key | Action |
| --- | --- |
| Arrow keys | Move north, south, east or west, and attack what is in front of you |
| D | Describe the place, the exits and what is near you |
| T | Take what is under you |
| U | Use the first useful item you carry |
| I | What you carry |
| O | Descend the stairs |
| N | New run |
| V | Your record and achievements |
| C | Sound level |
| G | Detail level |
| B | Difficulty |
| H | Every command |
| X | Leave play mode |

Leaving play mode unbinds the plain keys, so the keyboard behaves exactly as it did before.

## What is in it

- A dungeon generated from a seed, with rooms and corridors, stairs that are always reachable, and nine enemy types across ten floors, each floor with its own character.
- Real turn order: every step is one turn, and the enemies move after you.
- Numbers based combat, levels and experience, eight item types, and permanent death with a saved record.
- Speech first descriptions: light, sound and smell in every room, the exits, and what is nearby.
- The run saves itself after every step and resumes where you left it.
- Six achievements and a record of runs, kills and the deepest floor.
- Seven CC0 sound effects with four volume levels (see addon/CREDITS.md).

## Build and test

```sh
python tools/test_addon.py
python tools/build_addon.py --check
```

## Licence

Code and documentation: GPL-2.0-or-later, see [LICENSE](LICENSE). Sound effects: CC0 1.0, see [addon/CREDITS.md](addon/CREDITS.md).
