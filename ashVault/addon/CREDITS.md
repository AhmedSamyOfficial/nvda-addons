# Credits and licences

Ash Vault ships sound effects from two Kenney packs, both released under
**CC0 1.0 Universal (public domain dedication)**, so they can be redistributed
inside this GPL add-on with no conditions. Attribution is not required by the
licence; it is recorded here so the origin of every file is known.

Licence text: https://creativecommons.org/publicdomain/zero/1.0/

| File in the add-on | Original file | Pack | Author | Licence | Source |
| --- | --- | --- | --- | --- | --- |
| `sounds/step.wav` | `Audio/rollover1.ogg` | UI SFX Set | Kenney Vleugels (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/ui-audio |
| `sounds/hit.wav` | `Audio/error_006.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/pickup.wav` | `Audio/drop_002.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/descend.wav` | `Audio/open_001.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/level.wav` | `Audio/confirmation_001.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/victory.wav` | `Audio/Pizzicato jingles/jingles_PIZZI02.ogg` | Music Jingles | Kenney Vleugels (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/music-jingles |
| `sounds/death.wav` | `Audio/Pizzicato jingles/jingles_PIZZI00.ogg` | Music Jingles | Kenney Vleugels (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/music-jingles |

Each pack contains its own `License.txt` stating: "License (Creative Commons
Zero, CC0) ... You may use these assets in personal and commercial projects.
Credit ... would be nice but is not mandatory."

## What changed in the files

The originals are Ogg Vorbis. Each one was converted to mono, 16 bit, 22050 Hz
WAV (NVDA's audio layer plays uncompressed PCM only), with leading and trailing
silence trimmed and the peak normalised to -2 dBFS so the cues sit at a similar
level. No pitch, timing or content change was made.

## Everything else

The code, the dungeon generator, the Arabic text and the documentation are
original work by Ahmed Sami, licensed GPL-2.0-or-later. No audio, text or
artwork from any other game is used.
