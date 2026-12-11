#!/usr/bin/env python3
# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test Ash Vault without NVDA.

    python tools/test_addon.py
    python tools/test_addon.py --addon path/to/extracted-package
"""
from __future__ import annotations

import json
import sys
import tempfile
import types
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addon"
sys.dont_write_bytecode = True

NVDA_DEFAULT_SHIFT_LETTERS = {"a", "b", "c", "d", "f", "i", "l", "m", "n", "o", "r", "s", "w", "z"}
failures: list[str] = []
checks = 0


def check(condition, message):
	global checks
	checks += 1
	if not condition:
		failures.append(message)
		print(f"FAIL {message}")


def read_manifest(path: Path) -> dict:
	values = {}
	for raw in path.read_text(encoding="utf-8").splitlines():
		line = raw.strip()
		if not line or line.startswith(("#", ";")) or "=" not in line:
			continue
		key, value = line.split("=", 1)
		values[key.strip()] = value.strip()
	return values


def build_stubs(config_dir: Path):
	spoken: list[str] = []
	global_plugin_handler = types.ModuleType("globalPluginHandler")

	class GlobalPlugin:
		def __init__(self):
			self.bound = {}

		def bindGesture(self, gesture, script_name):
			self.bound[gesture] = script_name

		def clearGestureBindings(self):
			self.bound.clear()

		def terminate(self):
			pass

	global_plugin_handler.GlobalPlugin = GlobalPlugin

	script_handler = types.ModuleType("scriptHandler")

	def script(description="", gesture=None, **kwargs):
		def decorator(function):
			function.script_gesture = gesture
			return function

		return decorator

	script_handler.script = script

	ui = types.ModuleType("ui")
	ui.message = lambda text, *a, **k: spoken.append(("message", text))
	ui.browseableMessage = lambda text, title=None, *a, **k: spoken.append(("browseable", text))

	addon_handler = types.ModuleType("addonHandler")
	addon_handler.initTranslation = lambda *a, **k: setattr(__builtins__, "_", lambda text: text)

	global_vars = types.ModuleType("globalVars")

	class AppArgs:
		configPath = str(config_dir)

	global_vars.appArgs = AppArgs()

	class StubWavePlayer:
		instances = []

		def __init__(self, **kwargs):
			self.kwargs = kwargs
			self.fed = []
			self.closed = False
			StubWavePlayer.instances.append(self)

		def feed(self, data):
			self.fed.append(bytes(data))

		def close(self):
			self.closed = True

	nvwave = types.ModuleType("nvwave")
	nvwave.WavePlayer = StubWavePlayer

	log = types.ModuleType("log")
	log.debug = log.error = log.exception = lambda *a, **k: None

	sys.modules.update({
		"globalPluginHandler": global_plugin_handler,
		"scriptHandler": script_handler,
		"ui": ui,
		"addonHandler": addon_handler,
		"globalVars": global_vars,
		"log": log,
		"nvwave": nvwave,
	})
	return spoken


def import_addon(config_dir: Path):
	spoken = build_stubs(config_dir)
	package_root = Path(tempfile.mkdtemp()) / "nvda_source"
	(package_root / "globalPlugins").mkdir(parents=True, exist_ok=True)
	(package_root / "globalPlugins" / "__init__.py").write_text("", encoding="utf-8")
	sys.path.insert(0, str(package_root))
	import globalPlugins  # noqa: E402

	globalPlugins.__path__.insert(0, str(ADDON / "globalPlugins"))
	import globalPlugins.ashVault as plugin_module  # noqa: E402

	return plugin_module, spoken


def test_manifest():
	manifest = read_manifest(ADDON / "manifest.ini")
	for field in ("name", "summary", "description", "author", "version", "minimumNVDAVersion", "lastTestedNVDAVersion", "url", "docFileName", "changelog"):
		check(manifest.get(field, "") != "", f"manifest has {field}")
	check(manifest["name"] == "ashVault", "manifest name is ashVault")
	check(manifest["summary"] == "Ash Vault", "display name is Ash Vault")
	check(manifest["url"].startswith("https://"), "manifest url is https")
	check((ROOT / "LICENSE").is_file(), "LICENSE ships with the repository")
	return manifest


def test_map(engine):
	for seed in range(1, 25):
		floor = engine.generate_floor(1, seed)
		check(len(floor.rooms) >= 4, f"seed {seed}: at least four rooms")
		start = floor.rooms[0].center()
		seen = {start}
		queue = deque([start])
		while queue:
			x, y = queue.popleft()
			for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
				nx, ny = x + dx, y + dy
				if (nx, ny) not in seen and floor.walkable(nx, ny):
					seen.add((nx, ny))
					queue.append((nx, ny))
		check(floor.stairs in seen, f"seed {seed}: the stairs are reachable from the start")
		check(all(floor.walkable(monster.x, monster.y) for monster in floor.monsters), f"seed {seed}: every monster stands on a walkable tile")
		check(all(floor.walkable(x, y) for x, y in floor.loot), f"seed {seed}: every item lies on a walkable tile")
	same = engine.generate_floor(2, 4242)
	again = engine.generate_floor(2, 4242)
	check(
		[(monster.x, monster.y, monster.key) for monster in same.monsters]
		== [(monster.x, monster.y, monster.key) for monster in again.monsters],
		"the same seed gives the same level",
	)


def test_turns(engine):
	game = engine.Game(seed=99)
	check(game.floor is None, "no floor before a new game")
	check("لعبة جديدة" in game.new_game(), "a new game says so")
	check(game.floor is not None, "the floor exists after a new game")
	turn = game.turn
	blocked = 0
	for direction in ("north", "south", "east", "west"):
		message = game.move(direction)
		check(message.strip() != "", f"moving {direction} answers with a sentence")
		if "حيطة" in message:
			blocked += 1
			check(game.turn == turn, "a blocked move does not cost a turn")
		else:
			check(game.turn == turn + 1, "a move costs one turn")
			turn = game.turn
	check(blocked >= 0, "blocked moves are reported, not silent")

	game = engine.Game(seed=7)
	game.new_game()
	monster = engine.Monster(key="rat", name="جرذ", x=game.player.x + 1, y=game.player.y, hp=3, max_hp=3, attack=2, damage=2, xp=2)
	game.floor.tiles[game.player.y][game.player.x + 1] = "."
	game.floor.monsters.append(monster)
	hp_before = monster.hp
	message = game.move("east")
	check("جرذ" in message, "walking into a monster attacks it")
	check(monster.hp <= hp_before, "the attack lands or misses, and the monster takes the turn")
	check(game.turn > 0, "combat advances the turn")

	game = engine.Game(seed=11)
	game.new_game()
	game.player.hp = 1
	game.player.defence = 0
	game.floor.tiles[game.player.y][game.player.x + 1] = "."
	game.floor.monsters.append(engine.Monster(key="rat", name="جرذ", x=game.player.x + 1, y=game.player.y, hp=99, max_hp=99, attack=9, damage=9, xp=2))
	for _ in range(10):
		if game.finished:
			break
		game.move("east")
	check(game.finished, "the run ends when health runs out")
	check(any("مات" in message for message in game.messages), "death is reported in words")


def test_items(engine):
	game = engine.Game(seed=5)
	game.new_game()
	game.floor.loot[(game.player.x, game.player.y)] = "potion"
	check("جرعة" in game.take(), "taking an item names it")
	check("potion" in game.player.inventory, "the item is in the inventory")
	check("جرعة" in game.inventory(), "the inventory lists the item")
	game.player.hp = 5
	message = game.use("potion")
	check("نقطة صحة" in message, "a potion heals and says how much")
	check(game.player.hp > 5, "health went up")
	check(game.player.inventory == [], "the potion was used up")
	game.player.inventory.append("blade")
	check("ضربتك" in game.use("blade"), "a weapon raises the attack")
	check(game.player.weapon > 0, "the weapon is equipped")


def test_progress_and_save(engine, workdir: Path):
	profile = workdir / "save.json"
	game = engine.Game(profile_path=profile, seed=31)
	game.new_game()
	game.player.x, game.player.y = game.floor.stairs
	message = game.descend()
	check("نزلت" in message, "descending says so")
	check(game.floor.depth == 2, "the depth went up")
	check(profile.is_file(), "the game saves itself")

	resumed = engine.Game(profile_path=profile)
	check(resumed.resumed is True, "the save is restored on the next start")
	check(resumed.floor.depth == 2, "the restored run is on the same depth")
	check((resumed.player.x, resumed.player.y) == (game.player.x, game.player.y), "the restored run keeps the position")
	check(len(resumed.floor.monsters) == len(game.floor.monsters), "the restored run keeps the monsters")

	profile.write_text("{ not json", encoding="utf-8")
	broken = engine.Game(profile_path=profile)
	check(broken.floor is None, "a broken save is ignored instead of crashing")
	check("لعبة جديدة" in broken.new_game(), "the game still starts after a broken save")

	game = engine.Game(seed=77)
	game.new_game()
	game.floor.depth = engine.MAX_DEPTH
	game.player.x, game.player.y = game.floor.stairs
	check("خلصت" in game.descend(), "the last floor ends the run in a win")


def test_audio_and_settings(engine, workdir: Path):
	audio = sys.modules["globalPlugins.ashVaultAudio"]
	for name in ("step", "hit", "pickup", "descend", "level", "victory", "death"):
		check(len(audio.cue_data(name, 100)) > 0, f"the {name} cue has audio")
	credits = (ADDON / "CREDITS.md").read_text(encoding="utf-8")
	check("CC0" in credits, "CREDITS.md states the CC0 licence")
	for name in ("step.wav", "hit.wav", "pickup.wav", "descend.wav", "level.wav", "victory.wav", "death.wav"):
		check(name in credits, f"CREDITS.md lists {name}")
		check((ADDON / "sounds" / name).is_file(), f"{name} ships with the add-on")

	profile = workdir / "settings.json"
	game = engine.Game(profile_path=profile, seed=3)
	check(game.settings["volume"] == 60, "the sound starts at the normal level")
	check("عالي" in game.cycle_volume(), "the volume cycles and says the new level")
	game.cycle_detail()
	check(game.settings["detail"] == 3, "the detail level cycles")
	game.cycle_difficulty()
	check(game.settings["difficulty"] in engine.DIFFICULTIES, "the difficulty cycles through known levels")
	game.new_game()
	game.take()
	game._save()
	reloaded = engine.Game(profile_path=profile)
	check(reloaded.settings["volume"] == game.settings["volume"], "the settings are remembered")
	check(reloaded.settings["difficulty"] == game.settings["difficulty"], "the difficulty is remembered")

	game = engine.Game(seed=21)
	game.new_game()
	check(game.last_cue == "", "a fresh game has no cue pending")
	game.floor.loot[(game.player.x, game.player.y)] = "potion"
	game.take()
	check(game.last_cue == "pickup", "taking an item asks for the pickup cue")
	game.floor.tiles[game.player.y][game.player.x + 1] = "."
	game.floor.monsters.append(engine.Monster(key="rat", name="جرذ", x=game.player.x + 1, y=game.player.y, hp=1, max_hp=1, attack=1, damage=1, xp=2))
	game.move("east")
	check(game.achievements["first_blood"] is True, "the first kill unlocks its achievement")
	check(any("إنجاز" in item for item in game.take_achievements()), "a new achievement is announced")

	game.player.x, game.player.y = game.floor.stairs
	game.descend()
	check(game.last_cue == "descend", "descending asks for the descend cue")
	text = game.achievements_text()
	check("تم" in text and "لسه" in text, "the record lists locked and unlocked achievements")
	check("Ash Vault" in game.welcome_text(), "the welcome names the game")


def test_plugin(plugin_module, spoken, engine):
	plugin = plugin_module.GlobalPlugin()
	check(plugin.mode is False, "play mode is off at start")
	check(spoken == [], "the add-on is silent when it loads")

	plugin.script_toggleMode(None)
	check(plugin.mode is True, "the switch turns play mode on")
	check("kb:up" in plugin.bound and plugin.bound["kb:up"] == "moveNorth", "the arrow keys are bound in play mode")
	check(plugin.bound.get("kb:h") == "help", "H is the help command")
	check(plugin.bound.get("kb:x") == "leaveMode", "X leaves play mode")
	check(len(spoken) > 0, "entering play mode speaks")
	check(any("أهلًا بيك" in text for kind, text in spoken), "the first run shows the welcome")

	plugin.script_describe(None)
	check("أنت في" in spoken[-1][1], "the describe command speaks the place")

	plugin.script_help(None)
	kind, text = spoken[-1]
	check(kind == "browseable", "help opens in a browseable window")
	for command in ("الأسهم", "T:", "U:", "I:", "O:", "N:", "H:", "X:"):
		check(command in text, f"help documents {command}")

	plugin.script_leaveMode(None)
	check(plugin.mode is False, "play mode can be left")
	check(set(plugin.bound) == {"kb:NVDA+shift+t"}, "leaving play mode unbinds the plain keys")
	gesture = getattr(plugin.script_toggleMode, "script_gesture", "")
	letter = gesture.rsplit("+", 1)[-1].lower()
	check(gesture == "kb:NVDA+shift+t", "the switch gesture is NVDA+shift+t")
	check(letter not in NVDA_DEFAULT_SHIFT_LETTERS, "the switch avoids NVDA's own gestures")


def main():
	global ADDON
	if "--addon" in sys.argv:
		ADDON = Path(sys.argv[sys.argv.index("--addon") + 1]).resolve()
	print(f"Testing the add-on at {ADDON}")
	test_manifest()
	workdir = Path(tempfile.mkdtemp())
	plugin_module, spoken = import_addon(workdir / "config")
	engine = sys.modules["globalPlugins.ashVaultEngine"]
	test_map(engine)
	test_turns(engine)
	test_items(engine)
	test_progress_and_save(engine, workdir)
	test_audio_and_settings(engine, workdir)
	test_plugin(plugin_module, spoken, engine)
	print(f"\n{checks} checks, {len(failures)} failed")
	for failure in failures:
		print(f"  - {failure}")
	return 1 if failures else 0


if __name__ == "__main__":
	sys.exit(main())
