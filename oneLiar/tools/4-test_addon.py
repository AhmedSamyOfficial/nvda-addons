#!/usr/bin/env python3
# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test the One Liar NVDA add-on without a Windows machine.

The script rebuilds the way NVDA loads a global plugin: an empty
``globalPlugins`` package whose search path gets the add-on's ``globalPlugins``
folder, and the plugin imported as ``globalPlugins.<module>``. That is what
catches a bare import of a sibling module, which makes NVDA load nothing.

NVDA's audio and windowing modules are stubbed: the tests prove the cue data
and the window wiring are correct, not that a speaker makes a sound.

Run from the repository root::

    python tools/test_addon.py
    python tools/test_addon.py --addon path/to/extracted-package
"""
from __future__ import annotations

import array
import builtins
import json
import re
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addon"

sys.dont_write_bytecode = True

# Gestures NVDA 2026.3 already binds to NVDA+shift+<letter>.
NVDA_DEFAULT_SHIFT_LETTERS = {
	"a", "b", "c", "d", "f", "i", "l", "m",
	"n", "o", "r", "s", "w", "z",
}

FORBIDDEN_SOURCE_TOKENS = (
	"urllib",
	"requests",
	"socket",
	"http.client",
	"subprocess",
	"os.system",
	"popen",
	"eval(",
	"exec(",
	"__import__(",
	"mciSendString",
	"windll",
)

failures: list[str] = []
checks = 0


def check(condition, message):
	global checks
	checks += 1
	if not condition:
		failures.append(message)
		print(f"FAIL {message}")


def read_manifest(path: Path) -> dict:
	values: dict[str, str] = {}
	for raw_line in path.read_text(encoding="utf-8").splitlines():
		line = raw_line.strip()
		if not line or line.startswith(("#", ";")) or "=" not in line:
			continue
		key, value = line.split("=", 1)
		value = value.strip()
		if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
			value = value[1:-1]
		values[key.strip()] = value
	return values


# --------------------------------------------------------------------- stubs


class StubWavePlayer:
	instances: list["StubWavePlayer"] = []

	def __init__(self, **kwargs):
		self.kwargs = kwargs
		self.fed: list[bytes] = []
		self.closed = False
		StubWavePlayer.instances.append(self)

	def feed(self, data):
		self.fed.append(bytes(data))

	def close(self):
		self.closed = True


class StubWidget:
	def __init__(self, *args, **kwargs):
		self.label = kwargs.get("label", "")
		self.value = kwargs.get("value", "")
		self.items: list[str] = []
		self.selection = None
		self.handlers: dict = {}

	def SetLabel(self, label):
		self.label = label

	def GetLabel(self):
		return self.label

	def SetValue(self, value):
		self.value = value

	def GetValue(self):
		return self.value

	def Set(self, items):
		self.items = list(items)
		if self.selection is not None and self.selection >= len(self.items):
			self.selection = None

	def GetSelection(self):
		return self.selection

	def SetSelection(self, index):
		self.selection = index if 0 <= index < len(self.items) else None

	def SetSizer(self, sizer):
		self.sizer = sizer

	def Bind(self, event, handler):
		self.handlers[event] = handler

	def fire(self, event, arg=None):
		handler = self.handlers.get(event)
		if handler:
			handler(arg)


class StubSizer:
	def __init__(self, *args, **kwargs):
		self.children = []

	def Add(self, widget, *args, **kwargs):
		self.children.append(widget)


class StubDialog(StubWidget):
	def __init__(self, parent=None, **kwargs):
		super().__init__(**kwargs)
		self.destroyed = False
		self.shown = False

	def SetSizer(self, sizer):
		self.sizer = sizer

	def ShowModal(self):
		self.shown = True
		return 0

	def Destroy(self):
		self.destroyed = True


def build_nvda_stubs(config_dir: Path):
	spoken: list[tuple[str, str]] = []

	global_plugin_handler = types.ModuleType("globalPluginHandler")

	class GlobalPlugin:
		def __init__(self):
			self._gestures = {}

		def terminate(self):
			pass

	global_plugin_handler.GlobalPlugin = GlobalPlugin

	script_handler = types.ModuleType("scriptHandler")

	def script(description="", gesture=None, gestures=None, category=None, **kwargs):
		def decorator(function):
			function.script_description = description
			function.script_gesture = gesture
			return function

		return decorator

	script_handler.script = script

	ui = types.ModuleType("ui")
	ui.message = lambda text, *args, **kwargs: spoken.append(("message", text))
	ui.browseableMessage = lambda text, title=None, *args, **kwargs: spoken.append(("browseable", text))

	log = types.ModuleType("log")
	log.debug = lambda *args, **kwargs: None
	log.error = lambda *args, **kwargs: None
	log.exception = lambda *args, **kwargs: None

	addon_handler = types.ModuleType("addonHandler")

	def init_translation(*args, **kwargs):
		builtins._ = lambda text: text

	addon_handler.initTranslation = init_translation

	global_vars = types.ModuleType("globalVars")

	class AppArgs:
		configPath = str(config_dir)

	global_vars.appArgs = AppArgs()

	nvwave = types.ModuleType("nvwave")
	nvwave.WavePlayer = StubWavePlayer

	wx = types.ModuleType("wx")
	wx.Dialog = StubDialog
	wx.Panel = StubWidget
	wx.StaticText = StubWidget
	wx.ListBox = StubWidget
	wx.TextCtrl = StubWidget
	wx.Button = StubWidget
	wx.BoxSizer = StubSizer
	wx.VERTICAL = 1 << 1
	wx.HORIZONTAL = 1 << 2
	wx.EXPAND = 1 << 3
	wx.ALL = 1 << 4
	wx.LEFT = 1 << 5
	wx.RIGHT = 1 << 6
	wx.ALIGN_CENTER = 1 << 7
	wx.LB_SINGLE = 1 << 8
	wx.TE_MULTILINE = 1 << 9
	wx.TE_READONLY = 1 << 10
	wx.ID_CLOSE = 5100
	wx.EVT_BUTTON = "button"
	wx.EVT_LISTBOX = "listbox"

	gui = types.ModuleType("gui")
	gui.mainFrame = object()

	sys.modules.update({
		"globalPluginHandler": global_plugin_handler,
		"scriptHandler": script_handler,
		"ui": ui,
		"log": log,
		"addonHandler": addon_handler,
		"globalVars": global_vars,
		"nvwave": nvwave,
		"wx": wx,
		"gui": gui,
	})
	return spoken


def import_plugin(config_dir: Path):
	spoken = build_nvda_stubs(config_dir)
	package_root = Path(tempfile.mkdtemp()) / "nvda_source"
	(package_root / "globalPlugins").mkdir(parents=True, exist_ok=True)
	(package_root / "globalPlugins" / "__init__.py").write_text("", encoding="utf-8")
	sys.path.insert(0, str(package_root))
	import globalPlugins  # noqa: E402

	globalPlugins.__path__.insert(0, str(ADDON / "globalPlugins"))
	import globalPlugins.oneLiar as plugin_module  # noqa: E402

	return plugin_module, spoken


# --------------------------------------------------------------------- tests


def test_manifest():
	manifest = read_manifest(ADDON / "manifest.ini")
	for field in ("name", "summary", "description", "author", "version", "minimumNVDAVersion", "lastTestedNVDAVersion", "url", "docFileName", "changelog"):
		check(manifest.get(field, "").strip() != "", f"manifest field {field} is not empty")
	check(manifest["name"] == "oneLiar", "the add-on name is oneLiar")
	check(manifest["summary"] == "One Liar", "the display name is One Liar")
	check(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", manifest["name"]) is not None, "the add-on name is plain ASCII camelCase")
	check(all(ord(character) < 128 for character in manifest["summary"]), "the display name has no non-ASCII characters")
	check(re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]) is not None, "manifest version is major.minor.patch")
	check(manifest["url"].startswith("https://"), "manifest url starts with https")

	def as_tuple(value):
		parts = [int(part) for part in value.split(".")]
		return tuple(parts + [0] * (3 - len(parts)))

	check(as_tuple(manifest["minimumNVDAVersion"]) <= as_tuple(manifest["lastTestedNVDAVersion"]), "version range is ordered")
	for language in ("ar", "en"):
		check((ADDON / "doc" / language / "readme.html").is_file(), f"documentation exists for {language}")
	return manifest


def test_sources():
	modules = sorted((ADDON / "globalPlugins").glob("*.py"))
	check(len(modules) >= 4, "globalPlugins contains the add-on modules")
	for module in modules:
		source = module.read_text(encoding="utf-8")
		check("SPDX-License-Identifier: GPL-2.0-or-later" in source, f"{module.name} carries the GPL-2.0-or-later header")
		check("addonHandler.initTranslation()" in source, f"{module.name} initialises translation")
		for token in FORBIDDEN_SOURCE_TOKENS:
			check(token not in source, f"{module.name} does not use {token}")
	for name in ("oneLiar.py", "oneLiarEngine.py", "oneLiarAudio.py", "oneLiarUi.py"):
		check((ADDON / "globalPlugins" / name).is_file(), f"{name} ships with the add-on")
	for leftover in ADDON.rglob("*.pyc"):
		check(False, f"stray bytecode file {leftover.relative_to(ADDON)}")
	check(not list(ADDON.rglob("*.mp3")) and not list(ADDON.rglob("*.ogg")), "only the packaged WAV cues ship with the add-on")
	check((ROOT / "LICENSE").is_file(), "the repository has a LICENSE file")
	license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
	check("GNU GENERAL PUBLIC LICENSE" in license_text, "LICENSE holds the GPL text")
	check("Version 2, June 1991" in license_text, "LICENSE is GPL version 2")


def test_engine(engine):
	for level in engine.LEVEL_ORDER:
		for seed in range(1, 31):
			case = engine.generate_case(seed, level)
			names = [suspect[0] for suspect in case.suspects]
			check(len(set(names)) == len(names), f"{level}/{seed}: suspect names are unique")
			check(len(set(case.world.values())) == len(names), f"{level}/{seed}: every suspect is in a different room")
			if case.rule == "one_lie":
				culprits = engine.possible_culprits_one_lie(names, list(case.world.values()), case.statements)
			else:
				culprits = engine.possible_culprits(names, list(case.world.values()), case.statements)
			check(culprits == [case.culprit], f"{level}/{seed}: exactly one culprit follows from the statements")
			lies = 0
			for statement in case.statements:
				truth = engine.statement_is_true(statement, case.world, case.culprit)
				if statement["speaker"] == case.culprit:
					lies += 0 if truth else 1
				else:
					check(truth, f"{level}/{seed}: an innocent suspect tells the truth")
			if case.rule == "one_lie":
				check(lies == 1, f"{level}/{seed}: the culprit lies exactly once")
			else:
				check(
					lies == len(case.statements_by(case.culprit)),
					f"{level}/{seed}: under the all-lie rule every culprit statement is false",
				)
			kinds = {statement["kind"] for statement in case.statements}
			check(
				kinds <= {"in", "not_in", "nobody", "either", "culprit_in", "culprit_not_in"},
				f"{level}/{seed}: only known clue kinds appear",
			)
			keys = [(statement["kind"], tuple(sorted(statement["params"].items()))) for statement in case.statements]
			check(len(keys) == len(set(keys)), f"{level}/{seed}: no statement is repeated")
			for name in names:
				subjects = [statement["params"].get("who") for statement in case.statements_by(name)]
				spoken_about = [subject for subject in subjects if subject is not None]
				check(
					len(spoken_about) == len(set(spoken_about)),
					f"{level}/{seed}: one suspect never makes two claims about the same person",
				)
				check(len(case.lines_by(name)) >= 2, f"{level}/{seed}: every suspect speaks at least twice")
				check(all(line.strip() for line in case.lines_by(name)), f"{level}/{seed}: no empty statement text")
	rules = {engine.generate_case(seed, "medium").rule for seed in range(1, 60)}
	check(rules == {"all_lie", "one_lie"}, f"both solution rules appear, got {rules}")
	patterns = {engine.generate_case(seed, "medium").pattern for seed in range(1, 60)}
	check(patterns == {"places", "times", "tools"}, f"all three deduction patterns appear, got {patterns}")
	for seed in range(1, 40):
		case = engine.generate_case(seed, "hard")
		values = list(case.world.values())
		check(len(set(values)) == len(values), f"seed {seed}: every alibi value is distinct")
		if case.pattern == "times":
			check(all(value.startswith("الساعة") for value in values), f"seed {seed}: a timing case uses times")
		if case.pattern == "tools":
			check(all(value in engine.TOOLS for value in values), f"seed {seed}: a tools case uses objects")
	first = engine.generate_case(42, "medium")
	second = engine.generate_case(42, "medium")
	check(first.culprit == second.culprit, "a case number reproduces the same culprit")
	check(
		[engine.render_statement(statement, first.suspects_by_name) for statement in first.statements]
		== [engine.render_statement(statement, second.suspects_by_name) for statement in second.statements],
		"a case number reproduces the same statements",
	)


def test_game(engine, workdir: Path):
	profile_path = workdir / "profile.json"
	game = engine.OneLiarGame(profile_path=profile_path)

	check(game.case is None, "no case is open before the first new case")
	check(game.sound_volume == 60, "the sound starts at the normal level")
	closed, message, cue = game.accuse("سليم")
	check(not closed and "لا توجد قضية" in message, "accusing before a case exists gives a message")

	case = game.new_case(seed=7)
	check(game.case is case, "the new case is open")
	check(game.attempts_left == engine.LEVELS[game.level]["attempts"], "the attempts follow the difficulty")

	wrong = next(name for name in game.suspects if name != case.culprit)
	closed, message, cue = game.accuse(wrong)
	check(not closed, "a wrong accusation does not close the case")
	check(cue == "wrong", "a wrong accusation asks for the wrong cue")
	check(game.attempts_left == engine.LEVELS[game.level]["attempts"] - 1, "a wrong accusation costs one attempt")

	message, cue = game.hint()
	check(cue == "eliminated", "a hint asks for the eliminated cue")
	check(case.culprit not in game.eliminated, "a hint never rules out the culprit")

	closed, message, cue = game.accuse(case.culprit)
	check(closed and "صح" in message, "the right accusation closes the case")
	check(cue == "correct", "the right accusation asks for the correct cue")
	check(game.profile["solved"] == 1, "a solved case is counted")
	check(profile_path.is_file(), "the profile is written to disk")

	# Every suspect has a motive and a secret, and a wrong accusation teaches why.
	story = engine.OneLiarGame(profile_path=workdir / "story.json")
	story.new_case(seed=55)
	check(story.case.crime["name"] != "", "the case names the kind of crime")
	check("نوع القضية" in story.case_text(), "the case file states the kind of crime")
	check(all(story.case.motive_of(name) for name in story.suspects), "every suspect has a motive")
	check(all(story.case.secret_of(name) for name in story.suspects), "every suspect has a secret")
	innocent = next(name for name in story.suspects if name != story.case.culprit)
	closed, message, cue = story.accuse(innocent)
	check(not closed and cue == "wrong", "a wrong accusation still costs an attempt")
	check("قال" in message, "a wrong accusation quotes what the innocent suspect said")
	check("مخبيه" in message, "a wrong accusation explains what the suspect was hiding")
	check("الجاني هو الوحيد" in message, "a wrong accusation points at the rule of the case")
	story.accuse(story.case.culprit)
	check("الدافع" in story.case_text(), "the closed case reveals the culprit and the motive")
	check("كان مخبي" in story.reveal(), "the reveal lists what the innocent suspects were hiding")

	# Interrogation: three questions per suspect, then no more.
	talk = engine.OneLiarGame(profile_path=workdir / "talk.json")
	talk.new_case(seed=77)
	target = talk.suspects[0]
	first, cue = talk.interrogate(target)
	check("سألت" in first and cue == "select", "a question is answered out loud")
	second, _cue = talk.interrogate(target)
	third, _cue = talk.interrogate(target)
	check(second != first and third != second, "each question gets a different answer")
	fourth, _cue = talk.interrogate(target)
	check("كل الأسئلة" in fourth, "a suspect stops answering after every question")

	# Confrontation compares two suspects.
	face = engine.OneLiarGame(profile_path=workdir / "face.json")
	face.new_case(seed=91)
	first_name, second_name = face.suspects[0], face.suspects[1]
	message, cue = face.confront(first_name, second_name)
	check("واجهت" in message and cue == "select", "a confrontation is spoken")
	check("لازم تختار متهمين مختلفين" in face.confront(first_name, first_name)[0], "a suspect cannot be confronted with themselves")
	check("مش من متهمي القضية" in face.confront(first_name, "حد غريب")[0], "an unknown name is refused")

	# The case in progress survives a restart of NVDA.
	resumed = engine.OneLiarGame(profile_path=profile_path)
	check(resumed.resumed is True, "the case in progress is restored on the next start")
	check(resumed.case is not None and resumed.case.seed == case.seed, "the restored case is the same case")
	check(resumed.finished is True, "the restored case remembers it was closed")
	check(resumed.profile["solved"] == 1, "the restored profile keeps the record")

	# An unfinished case keeps its attempts and its eliminations.
	second = engine.OneLiarGame(profile_path=workdir / "profile2.json")
	second.new_case(seed=11)
	innocent = next(name for name in second.suspects if name != second.case.culprit)
	second.accuse(innocent)
	second.hint()
	restored = engine.OneLiarGame(profile_path=workdir / "profile2.json")
	check(restored.attempts_left == second.attempts_left, "the restored case keeps the attempts left")
	check(restored.eliminated == second.eliminated, "the restored case keeps the suspects ruled out")
	check(restored.hints_used == second.hints_used, "the restored case keeps the hint count")

	# Sound setting.
	steps = [game.cycle_sound() for _ in range(4)]
	check(steps == [100, 0, 30, 60], f"the sound cycles loud, off, quiet, normal, got {steps}")
	while game.sound_volume != 0:
		game.cycle_sound()
	check("متوقفة" in game.sound_label(), "the silent level says so")
	reloaded = engine.OneLiarGame(profile_path=profile_path)
	check(reloaded.sound_volume == 0, "the sound level is remembered")
	check("عادية" in engine.OneLiarGame(profile_path=workdir / "label.json").sound_label(), "the default level reads as normal")
	game.cycle_sound()

	# Campaign ranks and the case log.
	campaign = engine.OneLiarGame(profile_path=workdir / "profile3.json")
	for seed in range(100, 105):
		campaign.new_case(seed=seed)
		campaign.accuse(campaign.case.culprit)
	check(campaign.profile["solved"] == 5, "five solved cases are counted")
	rank, floor, next_floor = campaign.rank()
	check(rank == "محقق", f"five solved cases reach the investigator rank, got {rank}")
	check(next_floor == 15, "the next rank needs fifteen cases")
	check(len(campaign.profile["log"]) == 5, "every case is written to the log")
	check("رتبتك" in campaign.progress_text(), "the progress text names the rank")
	check("قضية 100" in campaign.progress_text(), "the progress text lists the recent cases")

	# A broken profile must not break the game.
	profile_path.write_text('{"schema": 1, "solved": "oops", "case": {"seed": "x"}, "log": 5}', encoding="utf-8")
	broken = engine.OneLiarGame(profile_path=profile_path)
	check(broken.profile["solved"] == 0, "a broken profile falls back to defaults")
	check(broken.case is None, "a broken saved case is dropped")
	broken.new_case(seed=13)
	broken.accuse(broken.suspects[0])
	check(True, "the game still works after a broken profile")


def test_audio(audio_module):
	import wave

	names = ("new_case", "select", "eliminated", "wrong", "correct", "win", "lose")
	total = 0
	credits = (ADDON / "CREDITS.md").read_text(encoding="utf-8")
	check("CC0" in credits, "CREDITS.md states the CC0 licence")
	check("https://creativecommons.org/publicdomain/zero/1.0/" in credits, "CREDITS.md links the CC0 deed")
	check("kenney.nl" in credits, "CREDITS.md names the source packs")
	for name in names:
		path = audio_module.sound_path(name)
		check(path is not None and path.is_file(), f"the {name} cue file ships")
		if path is None or not path.is_file():
			continue
		total += path.stat().st_size
		with wave.open(str(path), "rb") as source:
			channels = source.getnchannels()
			width = source.getsampwidth()
			rate = source.getframerate()
			frames = source.getnframes()
			data = source.readframes(frames)
		check(channels == 1, f"{name} is mono")
		check(width == 2, f"{name} is 16 bit")
		check(rate == 22050, f"{name} is 22050 Hz")
		check(0 < frames / rate <= 1.5, f"{name} is at most 1.5 seconds, {frames / rate:.2f}s")
		samples = array.array("h")
		samples.frombytes(data)
		peak = max(abs(value) for value in samples)
		check(peak > 0, f"{name} is not silent")
		check(peak >= int(32767 * 0.7), f"{name} is normalised near full scale")
		check(path.name in credits, f"CREDITS.md lists {path.name}")
	check(total < 300 * 1024, f"the cues take {total:,} bytes, under the 300 KB budget")
	check(audio_module.cue_data("no such cue", 100) == b"", "an unknown cue is silent")
	check(audio_module.cue_data("correct", 0) == b"", "a cue at zero volume is silent")

	def peak_of(data: bytes) -> int:
		samples = array.array("h")
		samples.frombytes(data)
		return max(abs(value) for value in samples)

	loud = peak_of(audio_module.cue_data("correct", 100))
	quiet = peak_of(audio_module.cue_data("correct", 30))
	check(loud > quiet > 0, "a lower volume makes the cue quieter")
	check(
		peak_of(audio_module.cue_data("select", 100)) < peak_of(audio_module.cue_data("win", 100)),
		"the navigation tick sits below the win jingle",
	)
	check(len(audio_module.cue_data("correct", 60)) == len(audio_module.cue_data("correct", 100)), "the volume does not change the length")

	StubWavePlayer.instances.clear()
	player = audio_module.SoundPlayer(volume=60)
	check(player.play("correct") is True, "the player plays a cue")
	check(len(StubWavePlayer.instances) == 1, "the player opens one audio stream")
	check(len(StubWavePlayer.instances[0].fed) == 1, "the cue data is fed to NVDA's audio")
	check(StubWavePlayer.instances[0].kwargs.get("wantDucking") is True, "the cues ask for audio ducking")
	check(StubWavePlayer.instances[0].kwargs.get("samplesPerSec") == 22050, "the stream matches the cue rate")
	player.set_volume(0)
	check(player.play("correct") is False, "a silent player plays nothing")
	player.set_volume(60)
	player.close()
	check(StubWavePlayer.instances[0].closed is True, "closing the player closes the stream")


def test_window(ui_module, engine, workdir: Path):
	game = engine.OneLiarGame(profile_path=workdir / "window.json")
	game.new_case(seed=21)
	window = ui_module.CaseWindow(None, game)
	check(len(window.suspectList.items) == len(game.open_suspects()), "the window lists the open suspects")
	check(window.header.label.strip() != "", "the window has a header")
	check(window.statementBox.value.strip() != "", "the window shows the selected suspect")
	first = game.open_suspects()[0]
	check(first in window.statementBox.value, "the shown statements belong to the first suspect")

	window.suspectList.SetSelection(1)
	window.onSelectSuspect()
	check(game.open_suspects()[1] in window.statementBox.value, "moving the selection changes the statements")

	# Hint shrinks the list and keeps it in step with the engine.
	before = len(window.suspectList.items)
	window.onHint()
	check(len(window.suspectList.items) == before - 1, "a hint removes one suspect from the list")

	# Accusing the culprit through the window closes the case.
	culprit = game.case.culprit
	window.refresh(select=culprit)
	window.onAccuse()
	check(game.finished is True, "accusing the culprit from the window closes the case")
	check(window.destroyed is True, "the window closes itself when the case ends")

	# A new case from the window replaces the old one.
	old_seed = game.case.seed
	window = ui_module.CaseWindow(None, game)
	window.onNewCase()
	check(game.case.seed != old_seed, "the new case button deals a different case")


def test_plugin(plugin_module, spoken, engine):
	plugin = plugin_module.GlobalPlugin()
	spoken.clear()
	StubWavePlayer.instances.clear()

	scripts = sorted(name for name in dir(plugin) if name.startswith("script_"))
	check(len(scripts) == 12, f"12 scripts registered, found {len(scripts)}")

	gestures = {}
	for name in scripts:
		gesture = getattr(getattr(plugin, name), "script_gesture", None)
		check(bool(gesture), f"{name} has a gesture")
		if not gesture:
			continue
		gestures[name] = gesture
		letter = gesture.rsplit("+", 1)[-1].lower()
		check(
			gesture.lower().startswith("kb:nvda+shift+") and letter not in NVDA_DEFAULT_SHIFT_LETTERS,
			f"{name} uses {gesture}, which clashes with an NVDA default",
		)
	check(len(set(gestures.values())) == len(gestures), "no gesture is bound twice")

	check(spoken == [], "the add-on stays silent when it loads")

	def run(name):
		getattr(plugin, name)(None)
		return spoken[-1]

	run("script_nextSuspect")
	check("مفيش قضية" in spoken[-1][1], "a suspect request before a case gives a message")

	run("script_newCase")
	check("قضية جديدة" in spoken[-1][1], "a new case announces itself")
	check(len(StubWavePlayer.instances) == 1 and StubWavePlayer.instances[0].fed, "a new case plays a cue")

	run("script_nextSuspect")
	kind, text = spoken[-1]
	check(kind == "message" and "المتهم 1 من" in text, "the first suspect is announced with a position")

	run("script_repeatSuspect")
	check(spoken[-1][1] == text, "repeating gives the same suspect again")

	run("script_caseFile")
	kind, text = spoken[-1]
	check(kind == "browseable", "the case file opens in a browseable window")
	check("NVDA+Shift+Y" in text, "the case file lists the case window shortcut")

	run("script_hint")
	check("تلميح" in spoken[-1][1], "the hint shortcut works")

	run("script_nextLevel")
	check(plugin.game.level == "hard", "the difficulty cycles")

	before = plugin.game.sound_volume
	run("script_cycleSound")
	check(plugin.game.sound_volume != before, "the sound shortcut changes the level")
	check("أصوات اللعبة" in spoken[-1][1], "the sound shortcut says the new level")
	check(plugin.audio.volume == plugin.game.sound_volume, "the player follows the profile")

	plugin.game.new_case(seed=123)
	partners = []
	for _ in range(3):
		run("script_confront")
		partners.append(spoken[-1][1])
	check(len(set(partners)) == 3, "repeated confrontation walks through different partners")

	run("script_caseWindow")
	check(plugin.game.case is not None, "the case window shortcut ensures a case exists")

	culprit = plugin.game.case.culprit
	plugin._current = culprit
	run("script_accuse")
	kind, text = spoken[-1]
	check(kind == "browseable", "closing a case shows a browseable summary")
	check("صح" in text, "the summary says the accusation was right")


def main():
	global ADDON
	if "--addon" in sys.argv:
		ADDON = Path(sys.argv[sys.argv.index("--addon") + 1]).resolve()
	print(f"Testing the add-on at {ADDON}")
	manifest = test_manifest()
	test_sources()
	workdir = Path(tempfile.mkdtemp())
	plugin_module, spoken = import_plugin(workdir / "config")
	engine = sys.modules["globalPlugins.oneLiarEngine"]
	audio_module = sys.modules["globalPlugins.oneLiarAudio"]
	import globalPlugins.oneLiarUi as ui_module
	test_engine(engine)
	test_game(engine, workdir)
	test_audio(audio_module)
	test_window(ui_module, engine, workdir)
	test_plugin(plugin_module, spoken, engine)
	print(f"\n{checks} checks, {len(failures)} failed")
	if failures:
		for failure in failures:
			print(f"  - {failure}")
		return 1
	print(f"NVDA add-on test: PASS (version {manifest['version']})")
	return 0


if __name__ == "__main__":
	sys.exit(main())
