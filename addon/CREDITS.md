# Credits and licences

One Liar ships sound effects from three Kenney packs. Every pack is released
under **CC0 1.0 Universal (public domain dedication)**, so the files can be
redistributed inside this GPL add-on with no conditions. Attribution is not
required by the licence; it is recorded here because knowing where a file came
from is the point.

Licence text: https://creativecommons.org/publicdomain/zero/1.0/

## Files in `sounds/`

| File in the add-on | Original file | Pack | Author | Licence | Source |
| --- | --- | --- | --- | --- | --- |
| `sounds/new_case.wav` | `Audio/open_001.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/select.wav` | `Audio/rollover1.ogg` | UI SFX Set | Kenney Vleugels (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/ui-audio |
| `sounds/eliminated.wav` | `Audio/drop_002.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/wrong.wav` | `Audio/error_006.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/correct.wav` | `Audio/confirmation_001.ogg` | Interface Sounds 1.0 | Kenney (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/interface-sounds |
| `sounds/win.wav` | `Audio/Pizzicato jingles/jingles_PIZZI02.ogg` | Music Jingles | Kenney Vleugels (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/music-jingles |
| `sounds/lose.wav` | `Audio/Pizzicato jingles/jingles_PIZZI00.ogg` | Music Jingles | Kenney Vleugels (kenney.nl) | CC0 1.0 | https://kenney.nl/assets/music-jingles |

Each pack contains its own `License.txt` stating: "License (Creative Commons
Zero, CC0) ... You may use these assets in personal and commercial projects.
Credit ... would be nice but is not mandatory."

## What changed in the files

The originals are Ogg Vorbis. Each one was converted to mono, 16 bit, 22050 Hz
WAV (NVDA's audio layer plays uncompressed PCM only), with leading and trailing
silence trimmed and the peak normalised to -2 dBFS so the cues sit at a
similar level. No pitch, timing or content change was made.

The conversion was done with ffmpeg; the commands are recorded in
`tools/fetch_sounds.sh` in the repository.

## Everything else

The code, the case generator, the clue text and the documentation are original
work by Ahmed Sami, licensed GPL-2.0-or-later. No audio, text or artwork from
any other game is used.
