# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""The One Liar case window.

A plain wx dialog: a list of suspects the player walks with the arrow keys, a
read only box with the selected suspect's statements, and buttons for the
three actions. NVDA reads the standard controls on its own, so no custom
accessibility code is needed here.

The module is imported only when the window is opened, so a problem with the
dialog can never stop the rest of the add-on from loading.
"""
from __future__ import annotations

import addonHandler
import ui
import wx

from .oneLiarEngine import level_label

addonHandler.initTranslation()

WINDOW_TITLE = "One Liar"


class CaseWindow(wx.Dialog):
	"""One case, browsable with the arrow keys."""

	def __init__(self, parent, game, on_case_changed=None, play=None):
		super().__init__(parent, title=WINDOW_TITLE, size=(620, 520))
		self.game = game
		self.on_case_changed = on_case_changed
		self.play = play or (lambda cue: None)

		panel = wx.Panel(self)
		sizer = wx.BoxSizer(wx.VERTICAL)

		self.header = wx.StaticText(panel, label="")
		sizer.Add(self.header, 0, wx.EXPAND | wx.ALL, 8)

		# Translators: label of the suspect list in the case window.
		self.suspectLabel = wx.StaticText(panel, label=_("المتهمون"))
		sizer.Add(self.suspectLabel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		self.suspectList = wx.ListBox(panel, style=wx.LB_SINGLE)
		sizer.Add(self.suspectList, 1, wx.EXPAND | wx.ALL, 8)

		# Translators: label of the statements box in the case window.
		self.statementLabel = wx.StaticText(panel, label=_("كلام المتهم المختار"))
		sizer.Add(self.statementLabel, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

		self.statementBox = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY)
		sizer.Add(self.statementBox, 2, wx.EXPAND | wx.ALL, 8)

		buttons = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: button that accuses the selected suspect.
		self.accuseButton = wx.Button(panel, label=_("اتّهام"))
		# Translators: button that rules out one innocent suspect.
		self.hintButton = wx.Button(panel, label=_("تلميح"))
		# Translators: button that starts a new case.
		self.newCaseButton = wx.Button(panel, label=_("قضية جديدة"))
		# Translators: button that closes the case window.
		self.closeButton = wx.Button(panel, wx.ID_CLOSE, label=_("إغلاق"))
		for button in (self.accuseButton, self.hintButton, self.newCaseButton, self.closeButton):
			buttons.Add(button, 0, wx.ALL, 6)
		sizer.Add(buttons, 0, wx.ALIGN_CENTER)

		panel.SetSizer(sizer)

		self.suspectList.Bind(wx.EVT_LISTBOX, self.onSelectSuspect)
		self.accuseButton.Bind(wx.EVT_BUTTON, self.onAccuse)
		self.hintButton.Bind(wx.EVT_BUTTON, self.onHint)
		self.newCaseButton.Bind(wx.EVT_BUTTON, self.onNewCase)
		self.closeButton.Bind(wx.EVT_BUTTON, self.onClose)

		self.refresh()

	# ------------------------------------------------------------------ display

	def refresh(self, select: str | None = None) -> None:
		"""Reload the list and the text from the engine."""
		case = self.game.case
		if case is None:
			# Translators: shown in the window when no case is open.
			self.header.SetLabel(_("لا توجد قضية مفتوحة. اضغط قضية جديدة."))
			self.suspectList.Set([])
			self.statementBox.SetValue("")
			return
		# Translators: {seed} is the case number, {level} the difficulty, {attempts} the attempts left.
		self.header.SetLabel(_("قضية {seed}، مستوى {level}، باقي {attempts}").format(
			seed=case.seed, level=level_label(self.game.level), attempts=self.game.attempts_left,
		))
		names = self.game.open_suspects()
		current = select if select in names else None
		if current is None:
			selection = self.suspectList.GetSelection()
			if selection is not None and 0 <= selection < len(names):
				current = names[selection]
		self.suspectList.Set([self._label(name) for name in names])
		if current is None and names:
			current = names[0]
		if current is not None:
			index = names.index(current)
			self.suspectList.SetSelection(index)
			self.showStatements(current)
		else:
			self.statementBox.SetValue("")

	def _label(self, name: str) -> str:
		suspect = self.game.case.suspects_by_name[name]
		# Translators: {name} is a person's name, {job} their job.
		return _("{name}، {job}").format(name=name, job=suspect[2])

	def showStatements(self, name: str) -> None:
		lines = [self._label(name)]
		lines.extend(self.game.case.lines_by(name))
		self.statementBox.SetValue("\n".join(lines))

	def selectedName(self) -> str | None:
		names = self.game.open_suspects()
		selection = self.suspectList.GetSelection()
		if selection is None or not (0 <= selection < len(names)):
			return None
		return names[selection]

	def notify(self, text: str, cue: str = "") -> None:
		self.play(cue)
		ui.message(text)
		if self.on_case_changed:
			self.on_case_changed()

	# ------------------------------------------------------------------ handlers

	def onSelectSuspect(self, event=None):
		name = self.selectedName()
		if name:
			self.showStatements(name)

	def onAccuse(self, event=None):
		name = self.selectedName()
		if name is None:
			return
		closed, message, cue = self.game.accuse(name)
		self.notify(message, cue)
		self.refresh()
		if closed:
			self.onClose()

	def onHint(self, event=None):
		message, cue = self.game.hint()
		self.notify(message, cue)
		self.refresh()

	def onNewCase(self, event=None):
		self.game.new_case()
		self.notify(_("قضية جديدة."), "new_case")
		self.refresh()

	def onClose(self, event=None):
		self.play("end")
		self.Destroy()

	@classmethod
	def run(cls, parent, game, on_case_changed=None, play=None):
		window = cls(parent, game, on_case_changed, play)
		window.ShowModal()
		window.Destroy()
