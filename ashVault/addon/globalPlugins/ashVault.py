# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ash Vault: a turn based dungeon crawl played entirely by ear.

The add-on has one switch, NVDA+Shift+T. It puts NVDA into play mode, where the
plain arrow keys move your character and a handful of letters do everything
else. Leaving play mode gives the keyboard back exactly as it was, which is why
the bindings are added and removed rather than left in place.
"""
from __future__ import annotations

from pathlib import Path

import addonHandler
import globalPluginHandler
import globalVars
import scriptHandler
import ui

from .ashVaultAudio import SoundPlayer
from .ashVaultEngine import Game

addonHandler.initTranslation()

ADDON_TITLE = "Ash Vault"

# Plain keys that only do something while play mode is on.
PLAY_BINDINGS = {
	"up": "moveNorth",
	"down": "moveSouth",
	"left": "moveWest",
	"right": "moveEast",
	"d": "describe",
	"t": "take",
	"u": "use",
	"i": "inventory",
	"o": "descend",
	"n": "newGame",
	"h": "help",
	"x": "leaveMode",
	"escape": "leaveMode",
	"v": "record",
	"c": "volume",
	"g": "detail",
	"b": "difficulty",
}


def _config_dir() -> Path | None:
	app_args = getattr(globalVars, "appArgs", None)
	config_path = getattr(app_args, "configPath", None)
	return Path(config_path) if config_path else None


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	"""One switch, one play mode, every command on the keyboard."""

	# Translators: name of the add-on category in NVDA's Input Gestures dialog.
	scriptCategory = _("Ash Vault")

	def __init__(self):
		super().__init__()
		config_dir = _config_dir()
		profile_dir = (config_dir / "ashVault") if config_dir else (Path.home() / "AshVault")
		self.game = Game(profile_path=profile_dir / "save.json")
		self.audio = SoundPlayer(volume=self.game.settings["volume"])
		self.mode = False

	def terminate(self):
		if self.mode:
			self._leave_mode(speak=False)
		if self.audio is not None:
			self.audio.close()
		self.audio = None
		self.game = None
		super().terminate()

	# ------------------------------------------------------------------ speech

	def _say(self, text: str) -> None:
		if text:
			ui.message(text)

	def _play_cue(self) -> None:
		"""Play the cue the last action asked for, once."""
		cue = getattr(self.game, "last_cue", "")
		self.game.last_cue = ""
		if cue and self.audio is not None:
			self.audio.play(cue)

	def _flush(self) -> None:
		"""Speak what happened around the player's own action."""
		self._play_cue()
		for message in self.game.take_messages():
			ui.message(message)
		for achievement in self.game.take_achievements():
			ui.message(achievement)

	def _speak_result(self, text: str) -> None:
		self._play_cue()
		self._say(text)
		for message in self.game.take_messages():
			ui.message(message)
		for achievement in self.game.take_achievements():
			ui.message(achievement)
		if self.game.finished:
			self._show_summary()

	def _show_summary(self) -> None:
		lines = [self.game.describe()]
		if self.game.won:
			lines.append(_("خلصت القبو كله. مبروك."))
		else:
			lines.append(_("انتهت اللعبة."))
		lines.append(self.game.status())
		ui.browseableMessage("\n".join(lines), ADDON_TITLE)

	# ------------------------------------------------------------------- mode

	def _enter_mode(self) -> None:
		self.mode = True
		for key, script_name in PLAY_BINDINGS.items():
			self.bindGesture(f"kb:{key}", script_name)
		if self.game.floor is None or self.game.finished:
			self._say(self.game.new_game())
			self._play_cue()
			self._say(_("اضغط H لسماع الأوامر، وD لوصف المكان."))
			if not self.game.settings.get("welcomed"):
				self.game.settings["welcomed"] = True
				self.game._save()
				ui.browseableMessage(self.game.welcome_text(), ADDON_TITLE)
			return
		if self.game.resumed:
			# Translators: {depth} is the name of the dungeon level.
			self._say(_("وضع اللعب. كمّلت من {depth}.").format(depth=self.game._floor_name()))
			self._say(self.game.describe())
			self.game.resumed = False
			return
		self._say(_("وضع اللعب. اضغط H لسماع الأوامر، وX للخروج منه."))
		self._say(self.game.describe())

	def _leave_mode(self, speak: bool = True) -> None:
		self.mode = False
		self.clearGestureBindings()
		self.bindGesture("kb:NVDA+shift+t", "toggleMode")
		if speak:
			self._say(_("خرجت من وضع اللعب. الكيبورد رجع زي ما كان."))

	@scriptHandler.script(
		# Translators: description of the play mode switch.
		description=_("Enter or leave the Ash Vault play mode"),
		gesture="kb:NVDA+shift+t",
	)
	def script_toggleMode(self, gesture):
		if self.mode:
			self._leave_mode()
		else:
			self._enter_mode()

	# ----------------------------------------------------------------- scripts

	def _move(self, direction: str) -> None:
		if not self.mode:
			self._say(_("وضع اللعب مقفول. اضغط NVDA+Shift+T عشان تدخل."))
			return
		self._speak_result(self.game.move(direction))

	def script_moveNorth(self, gesture):
		self._move("north")

	def script_moveSouth(self, gesture):
		self._move("south")

	def script_moveEast(self, gesture):
		self._move("east")

	def script_moveWest(self, gesture):
		self._move("west")

	def script_describe(self, gesture):
		self._say(self.game.describe())
		self._flush()

	def script_take(self, gesture):
		self._speak_result(self.game.take())

	def script_use(self, gesture):
		self._speak_result(self.game.use())

	def script_inventory(self, gesture):
		self._say(self.game.inventory())

	def script_descend(self, gesture):
		self._speak_result(self.game.descend())

	def script_newGame(self, gesture):
		self._say(self.game.new_game())
		self._say(self.game.describe())

	def script_help(self, gesture):
		ui.browseableMessage(self.game.help_text(), ADDON_TITLE)

	def script_record(self, gesture):
		ui.browseableMessage(self.game.achievements_text(), ADDON_TITLE)

	def script_volume(self, gesture):
		self._say(self.game.cycle_volume())
		if self.audio is not None:
			self.audio.set_volume(self.game.settings["volume"])

	def script_detail(self, gesture):
		self._say(self.game.cycle_detail())

	def script_difficulty(self, gesture):
		self._say(self.game.cycle_difficulty())

	def script_leaveMode(self, gesture):
		self._leave_mode()
