# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sound effects for One Liar.

The effects are real recorded instruments and interface sounds, all released
under CC0, so they can ship in a GPL add-on with no conditions attached. Each
file's origin, author and licence is recorded in ``CREDITS.md`` at the root of
the add-on.

The files are short uncompressed WAVs on purpose: NVDA's audio layer plays
uncompressed PCM only, so a compressed file would need a decoder inside the
add-on. They are mono, 16 bit and 22050 Hz, trimmed and peak normalised, which
keeps the whole set under 140 KB.

Volume is a 0 to 100 setting on the player, applied to the samples before they
reach NVDA's audio output; 0 means silent.

Keep this module free of user visible text: it only makes sound.
"""
from __future__ import annotations

import array
from pathlib import Path
import wave

import addonHandler
import log
import nvwave

addonHandler.initTranslation()

# addon/globalPlugins/oneLiarAudio.py -> addon/sounds/
SOUNDS_DIR = Path(__file__).resolve().parent.parent / "sounds"

SAMPLE_RATE = 22050
CHANNELS = 1
SAMPLE_WIDTH = 2

# cue name -> file name in the sounds folder
CUE_FILES = {
	"new_case": "new_case.wav",
	"select": "select.wav",
	"eliminated": "eliminated.wav",
	"wrong": "wrong.wav",
	"correct": "correct.wav",
	"win": "win.wav",
	"lose": "lose.wav",
}

# The navigation tick plays on every move and the win jingle is the loudest
# moment in the game, so each cue gets a fixed level on top of the user's
# volume instead of every file sitting at the same peak.
CUE_GAIN = {
	"select": 0.5,
	"eliminated": 0.75,
	"new_case": 0.9,
	"correct": 0.95,
	"wrong": 0.95,
	"win": 1.0,
	"lose": 1.0,
}

_raw_cache: dict[str, bytes] = {}


def sound_path(name: str) -> Path | None:
	file_name = CUE_FILES.get(name)
	return SOUNDS_DIR / file_name if file_name else None


def _read_pcm(name: str) -> bytes:
	"""Return the raw 16 bit mono samples of a cue, or empty bytes."""
	if name in _raw_cache:
		return _raw_cache[name]
	path = sound_path(name)
	if path is None or not path.is_file():
		log.debug(f"One Liar: the {name} sound is missing")
		_raw_cache[name] = b""
		return b""
	try:
		with wave.open(str(path), "rb") as source:
			if (
				source.getnchannels() != CHANNELS
				or source.getsampwidth() != SAMPLE_WIDTH
				or source.getframerate() != SAMPLE_RATE
			):
				log.error(f"One Liar: {path.name} is not mono 16 bit {SAMPLE_RATE} Hz")
				_raw_cache[name] = b""
				return b""
			data = source.readframes(source.getnframes())
	except Exception:
		log.error(f"One Liar: cannot read {path.name}", exc_info=True)
		data = b""
	_raw_cache[name] = data
	return data


def cue_data(name: str, volume: int = 100) -> bytes:
	"""Return the cue's samples scaled to ``volume``, or empty bytes."""
	data = _read_pcm(name)
	gain = max(0.0, min(100.0, float(volume))) / 100.0
	if not data or gain <= 0:
		return b""
	gain *= CUE_GAIN.get(name, 1.0)
	if gain >= 1.0:
		return data
	samples = array.array("h")
	samples.frombytes(data)
	scaled = array.array("h", (int(value * gain) for value in samples))
	return scaled.tobytes()


class SoundPlayer:
	"""Play the cues through NVDA's audio output at the player's volume."""

	def __init__(self, volume: int = 60):
		self.volume = max(0, min(100, int(volume)))
		self._player = None
		self._cache: dict[tuple[str, int], bytes] = {}

	def __repr__(self) -> str:
		return f"SoundPlayer(volume={self.volume})"

	@property
	def enabled(self) -> bool:
		return self.volume > 0

	def set_volume(self, volume: int) -> None:
		self.volume = max(0, min(100, int(volume)))

	def _ensure_player(self):
		if self._player is None:
			self._player = nvwave.WavePlayer(
				channels=CHANNELS,
				samplesPerSec=SAMPLE_RATE,
				bitsPerSample=SAMPLE_WIDTH * 8,
				wantDucking=True,
			)
		return self._player

	def play(self, name: str) -> bool:
		if not self.enabled or not name:
			return False
		key = (name, self.volume)
		data = self._cache.get(key)
		if data is None:
			data = cue_data(name, self.volume)
			self._cache[key] = data
		if not data:
			return False
		try:
			self._ensure_player().feed(data)
		except Exception:
			# A missing or busy audio device must never break a key press.
			log.debug("One Liar: could not play the cue", exc_info=True)
			return False
		return True

	def close(self) -> None:
		if self._player is None:
			return
		try:
			self._player.close()
		except Exception:
			log.debug("One Liar: could not close the audio player", exc_info=True)
		self._player = None
