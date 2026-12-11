# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ash Vault game rules: a turn based dungeon crawl that speaks.

Everything here is pure Python and free of NVDA imports, so the rules can be
tested without NVDA. The plugin in ``ashVault.py`` only turns keys into calls
on :class:`Game` and speaks what comes back.

Design rules this file keeps:

* One call is one turn. Nothing happens between turns, so a player who thinks
  slowly is never punished.
* Every message is a complete Arabic sentence built here, never assembled by
  the caller, so the wording stays the same in every place it appears.
* The dungeon is generated from a seed, and the same seed always gives the
  same dungeon. That is what makes saving and resuming exact.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path

import addonHandler

addonHandler.initTranslation()

PROFILE_SCHEMA = 1
MAP_WIDTH = 48
MAP_HEIGHT = 24
MAX_DEPTH = 10

WALL = "#"
FLOOR = "."
STAIRS = ">"

# Translators: names of the dungeon levels, from the first to the last.
DEPTH_NAMES = (
	_("السرداب الأول"),
	_("قاعة الأقواس"),
	_("ممر الأصداء"),
	_("مخازن الملح"),
	_("بئر الرماد"),
	_("سرداب العظام"),
	_("قاعة المرايا"),
	_("قاع البئر"),
	_("العتبة الأخيرة"),
	_("قلب القبو"),
)

# Each depth has a character of its own, not just a name.
THEMES = (
	{"name": _("السرداب الأول"), "line": _("حيطان قريبة من بعضها، والهوا جاف.")},
	{"name": _("قاعة الأقواس"), "line": _("أقواس حجرية عالية، وصوت أي خطوة بيرجع مرتين.")},
	{"name": _("ممر الأصداء"), "line": _("ممرات ضيقة بتلف، والصدى بيسبق صوتك.")},
	{"name": _("مخازن الملح"), "line": _("أرضية مكسّية بالملح، وبيصرّ تحت رجلك.")},
	{"name": _("بئر الرماد"), "line": _("رماد ناعم في الهوا، وريحة حريق قديم.")},
	{"name": _("سرداب العظام"), "line": _("عظام مكسّرة في الأركان، والحيطان مبلولة.")},
	{"name": _("قاعة المرايا"), "line": _("حاجات لامعة على الحيطة بتخلي الصوت يتردد غريب.")},
	{"name": _("قاع البئر"), "line": _("ميه بتقطر من فوق على حجر سخن.")},
	{"name": _("العتبة الأخيرة"), "line": _("الحيطان بتضيق، والهوا تقيل.")},
	{"name": _("قلب القبو"), "line": _("مكان واسع، وصوت حاجة كبيرة بتتنفس في النص.")},
)

MONSTERS = (
	{"key": "rat", "name": _("جرذ ضخم"), "hp": 3, "attack": 2, "damage": 2, "xp": 2, "min_depth": 1},
	{"key": "beetle", "name": _("خنفساء مدرعة"), "hp": 5, "attack": 3, "damage": 2, "xp": 3, "min_depth": 1},
	{"key": "ghoul", "name": _("غول شاحب"), "hp": 8, "attack": 4, "damage": 3, "xp": 5, "min_depth": 2},
	{"key": "sentinel", "name": _("حارس حجري"), "hp": 12, "attack": 5, "damage": 4, "xp": 8, "min_depth": 3},
	{"key": "wraith", "name": _("طيف الرماد"), "hp": 10, "attack": 6, "damage": 5, "xp": 10, "min_depth": 4},
	{"key": "bat", "name": _("خفاش كهف"), "hp": 2, "attack": 2, "damage": 1, "xp": 1, "min_depth": 1},
	{"key": "spider", "name": _("عنكبوت رمادي"), "hp": 6, "attack": 4, "damage": 3, "xp": 4, "min_depth": 2},
	{"key": "skeleton", "name": _("هيكل عظمي"), "hp": 9, "attack": 5, "damage": 3, "xp": 6, "min_depth": 3},
	{"key": "warden", "name": _("سجّان القبو"), "hp": 16, "attack": 7, "damage": 5, "xp": 14, "min_depth": 6},
)

ITEMS = {
	"potion": {"name": _("جرعة شفاء"), "kind": "heal", "power": 6},
	"blade": {"name": _("نصل صدئ"), "kind": "weapon", "power": 2},
	"mail": {"name": _("درع جلدي"), "kind": "armour", "power": 1},
	"torch": {"name": _("مشعل"), "kind": "light", "power": 1},
	"rations": {"name": _("تمر جاف"), "kind": "heal", "power": 3},
	"spear": {"name": _("رمح قصير"), "kind": "weapon", "power": 3},
	"shield": {"name": _("ترس خشب"), "kind": "armour", "power": 2},
	"lantern": {"name": _("فانوس زيت"), "kind": "light", "power": 2},
}

# Room dressing, so two rooms never sound the same.
ROOM_SOUNDS = (
	_("قطرات ماء بتقع ببطء"),
	_("ريح بتمشي في ممر ضيق"),
	_("حاجة بتتحرك في الرمل"),
	_("صمت تقيل"),
	_("طنين بعيد مش واضح مصدره"),
	_("خشب بيصفر تحت حاجة تقيلة"),
)
ROOM_SMELLS = (
	_("ريحة ملح وصدأ"),
	_("ريحة تراب مبلول"),
	_("ريحة دخان قديم"),
	_("ريحة عشب جاف"),
	_("هوا نضيف، وكأنه جاي من فتحة فوق"),
	_("ريحة زيت محروق"),
)
ROOM_LIGHT = (
	_("الضوء خافت وجاي من الشقوق"),
	_("الظلمة شبه كاملة"),
	_("فيه ضوء رمادي ثابت مش عارف مصدره"),
	_("المشاعل على الحيطة انطفأت من زمان"),
)

# Translators: difficulty names, easiest first.
DIFFICULTIES = ("easy", "normal", "hard")
DIFFICULTY_NAMES = {
	"easy": _("سهل"),
	"normal": _("عادي"),
	"hard": _("صعب"),
}

ACHIEVEMENTS = {
	"first_blood": _("أول ضربة: قتلت أول عدو"),
	"delver": _("نازل لتحت: وصلت للطابق الثالث"),
	"deep_diver": _("غويط: وصلت للطابق الخامس"),
	"collector": _("جامع: خدت عشر حاجات"),
	"survivor": _("صامد: عشت خمسين دور"),
	"champion": _("بطل القبو: طلعت من آخر طابق"),
}

DIRECTIONS = {
	"north": (0, -1),
	"south": (0, 1),
	"east": (1, 0),
	"west": (-1, 0),
}
DIRECTION_NAMES = {
	"north": _("شمال"),
	"south": _("جنوب"),
	"east": _("شرق"),
	"west": _("غرب"),
}


@dataclass
class Room:
	x: int
	y: int
	width: int
	height: int
	sound: str = ""
	smell: str = ""
	light: str = ""
	number: int = 0

	def center(self) -> tuple[int, int]:
		return self.x + self.width // 2, self.y + self.height // 2

	def tiles(self) -> list[tuple[int, int]]:
		return [(x, y) for y in range(self.y, self.y + self.height) for x in range(self.x, self.x + self.width)]

	def contains(self, x: int, y: int) -> bool:
		return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass
class Monster:
	key: str
	name: str
	x: int
	y: int
	hp: int
	max_hp: int
	attack: int
	damage: int
	xp: int

	def as_dict(self) -> dict:
		return {
			"key": self.key,
			"name": self.name,
			"x": self.x,
			"y": self.y,
			"hp": self.hp,
			"max_hp": self.max_hp,
			"attack": self.attack,
			"damage": self.damage,
			"xp": self.xp,
		}

	@classmethod
	def from_dict(cls, raw: dict) -> "Monster":
		return cls(
			key=str(raw["key"]),
			name=str(raw["name"]),
			x=int(raw["x"]),
			y=int(raw["y"]),
			hp=int(raw["hp"]),
			max_hp=int(raw["max_hp"]),
			attack=int(raw["attack"]),
			damage=int(raw["damage"]),
			xp=int(raw["xp"]),
		)


@dataclass
class Floor:
	"""One dungeon level: its map, rooms, monsters and loot."""

	depth: int
	seed: int
	tiles: list[list[str]] = field(default_factory=list)
	rooms: list[Room] = field(default_factory=list)
	monsters: list[Monster] = field(default_factory=list)
	loot: dict[tuple[int, int], str] = field(default_factory=dict)
	stairs: tuple[int, int] = (0, 0)

	def tile(self, x: int, y: int) -> str:
		if 0 <= y < len(self.tiles) and 0 <= x < len(self.tiles[y]):
			return self.tiles[y][x]
		return WALL

	def walkable(self, x: int, y: int) -> bool:
		return self.tile(x, y) in (FLOOR, STAIRS)

	def room_at(self, x: int, y: int) -> Room | None:
		for room in self.rooms:
			if room.contains(x, y):
				return room
		return None

	def monster_at(self, x: int, y: int) -> Monster | None:
		for monster in self.monsters:
			if monster.x == x and monster.y == y:
				return monster
		return None


def generate_floor(depth: int, seed: int) -> Floor:
	"""Build one level from a seed: rooms, corridors, stairs, monsters, loot."""
	rng = random.Random(seed)
	floor = Floor(depth=depth, seed=seed)
	floor.tiles = [[WALL for _ in range(MAP_WIDTH)] for _ in range(MAP_HEIGHT)]

	rooms: list[Room] = []
	for _attempt in range(200):
		if len(rooms) >= 9:
			break
		width = rng.randint(5, 9)
		height = rng.randint(3, 6)
		x = rng.randint(1, MAP_WIDTH - width - 2)
		y = rng.randint(1, MAP_HEIGHT - height - 2)
		candidate = Room(x=x, y=y, width=width, height=height)
		if any(
			x < other.x + other.width + 2
			and other.x < x + width + 2
			and y < other.y + other.height + 2
			and other.y < y + height + 2
			for other in rooms
		):
			continue
		rooms.append(candidate)
	if len(rooms) < 4:
		return generate_floor(depth, seed + 1)

	for index, room in enumerate(rooms):
		room.number = index + 1
		room.sound = rng.choice(ROOM_SOUNDS)
		room.smell = rng.choice(ROOM_SMELLS)
		room.light = rng.choice(ROOM_LIGHT)
		for x, y in room.tiles():
			floor.tiles[y][x] = FLOOR

	def carve_corridor(start: Room, end: Room) -> None:
		start_x, start_y = start.center()
		end_x, end_y = end.center()
		if rng.random() < 0.5:
			for x in range(min(start_x, end_x), max(start_x, end_x) + 1):
				floor.tiles[start_y][x] = FLOOR
			for y in range(min(start_y, end_y), max(start_y, end_y) + 1):
				floor.tiles[y][end_x] = FLOOR
		else:
			for y in range(min(start_y, end_y), max(start_y, end_y) + 1):
				floor.tiles[y][start_x] = FLOOR
			for x in range(min(start_x, end_x), max(start_x, end_x) + 1):
				floor.tiles[end_y][x] = FLOOR

	for index in range(1, len(rooms)):
		carve_corridor(rooms[index - 1], rooms[index])

	floor.rooms = rooms
	start_x, start_y = rooms[0].center()
	stairs_x, stairs_y = rooms[-1].center()
	floor.tiles[stairs_y][stairs_x] = STAIRS
	floor.stairs = (stairs_x, stairs_y)

	pool = [monster for monster in MONSTERS if monster["min_depth"] <= depth]
	count = min(3 + depth, 9)
	for _ in range(count):
		room = rng.choice(rooms[1:])
		x, y = room.center()
		x += rng.randint(-1, 1)
		y += rng.randint(-1, 1)
		if not floor.walkable(x, y) or (x, y) == (start_x, start_y):
			continue
		if floor.monster_at(x, y):
			continue
		template = rng.choice(pool)
		floor.monsters.append(
			Monster(
				key=template["key"],
				name=template["name"],
				x=x,
				y=y,
				hp=template["hp"],
				max_hp=template["hp"],
				attack=template["attack"],
				damage=template["damage"],
				xp=template["xp"],
			)
		)

	for _ in range(rng.randint(2, 4)):
		room = rng.choice(rooms)
		x, y = room.center()
		if (x, y) in floor.loot or not floor.walkable(x, y):
			continue
		floor.loot[(x, y)] = rng.choice(list(ITEMS))
	return floor


@dataclass
class Player:
	x: int = 0
	y: int = 0
	hp: int = 20
	max_hp: int = 20
	attack: int = 3
	defence: int = 0
	level: int = 1
	xp: int = 0
	next_level: int = 10
	weapon: int = 0
	armour: int = 0
	light: int = 0
	inventory: list[str] = field(default_factory=list)

	def as_dict(self) -> dict:
		return {
			"x": self.x,
			"y": self.y,
			"hp": self.hp,
			"max_hp": self.max_hp,
			"attack": self.attack,
			"defence": self.defence,
			"level": self.level,
			"xp": self.xp,
			"next_level": self.next_level,
			"weapon": self.weapon,
			"armour": self.armour,
			"light": self.light,
			"inventory": list(self.inventory),
		}

	@classmethod
	def from_dict(cls, raw: dict) -> "Player":
		player = cls()
		player.x = int(raw["x"])
		player.y = int(raw["y"])
		player.hp = int(raw["hp"])
		player.max_hp = int(raw["max_hp"])
		player.attack = int(raw["attack"])
		player.defence = int(raw.get("defence", 0))
		player.level = int(raw.get("level", 1))
		player.xp = int(raw.get("xp", 0))
		player.next_level = int(raw.get("next_level", 10))
		player.weapon = int(raw.get("weapon", 0))
		player.armour = int(raw.get("armour", 0))
		player.light = int(raw.get("light", 0))
		player.inventory = [str(item) for item in raw.get("inventory", [])]
		return player


class Game:
	"""The whole state of one run, and the rules that move it forward."""

	def __init__(self, profile_path: Path | None = None, seed: int | None = None):
		self.profile_path = profile_path
		self.rng = random.Random(seed)
		self.seed = seed if seed is not None else self.rng.randint(1, 10**9)
		self.floor: Floor | None = None
		self.player = Player()
		self.turn = 0
		self.messages: list[str] = []
		self.finished = False
		self.won = False
		self.resumed = False
		self.stats = self._empty_stats()
		self.settings = {"volume": 60, "detail": 2, "difficulty": "normal", "welcomed": False}
		self.achievements: dict[str, bool] = {key: False for key in ACHIEVEMENTS}
		self.last_words = ""
		self.last_cue = ""
		self.new_achievements: list[str] = []
		if profile_path is not None:
			self._load()

	# ------------------------------------------------------------------ stats

	@staticmethod
	def _empty_stats() -> dict:
		return {"runs": 0, "deaths": 0, "deepest": 0, "kills": 0, "wins": 0}

	# ------------------------------------------------------------------ setup

	def new_game(self) -> str:
		self.floor = generate_floor(1, self.seed)
		difficulty = self.settings.get("difficulty", "normal")
		if difficulty == "easy":
			self.floor.monsters = self.floor.monsters[: max(1, len(self.floor.monsters) // 2)]
			for monster in self.floor.monsters:
				monster.hp = max(1, monster.hp - 1)
		elif difficulty == "hard":
			for monster in self.floor.monsters:
				monster.hp += 2
				monster.damage += 1
		self.player = Player()
		self.player.x, self.player.y = self.floor.rooms[0].center()
		self.turn = 0
		self.finished = False
		self.won = False
		self.resumed = False
		self.messages = []
		self.stats["runs"] += 1
		self._save()
		# Translators: {depth} is the name of the dungeon level.
		return _("لعبة جديدة. أنت في {depth}. اضغط H لسماع الأوامر، وD لوصف المكان.").format(
			depth=DEPTH_NAMES[0],
		)

	def _floor_name(self, depth: int | None = None) -> str:
		index = (depth if depth is not None else (self.floor.depth if self.floor else 1)) - 1
		if 0 <= index < len(DEPTH_NAMES):
			return DEPTH_NAMES[index]
		# Translators: {depth} is the number of the dungeon level.
		return _("الطابق {depth}").format(depth=index + 1)

	# ------------------------------------------------------------- describing

	def describe(self) -> str:
		"""Say what the player can tell about where they stand."""
		if self.floor is None:
			return _("مفيش لعبة مفتوحة. اضغط N لبدء لعبة جديدة.")
		room = self.floor.room_at(self.player.x, self.player.y)
		parts = []
		if room is None:
			# Translators: {depth} is the name of the dungeon level.
			parts.append(_("أنت في ممر ضيق في {depth}.").format(depth=self._floor_name()))
			parts.append(_("الممر طويل ومفيش فيه حاجة غير الحيطة على الجانبين."))
		else:
			# Translators: {depth} is the name of the dungeon level, {number} the room number.
			parts.append(_("أنت في {depth}، أوضة رقم {number}.").format(
				depth=self._floor_name(), number=room.number,
			))
			parts.append(room.light + _("، و") + room.sound + _("، و") + room.smell + ".")
			theme = THEMES[min(len(THEMES), self.floor.depth) - 1]
			parts.append(theme["line"])
		exits = []
		for key, (dx, dy) in DIRECTIONS.items():
			if self.floor.walkable(self.player.x + dx, self.player.y + dy):
				exits.append(DIRECTION_NAMES[key])
		if exits:
			# Translators: {exits} is a list of directions joined by the word "and".
			parts.append(_("المخارج: {exits}.").format(exits=_(" و").join(exits)))
		else:
			parts.append(_("مفيش مخرج من هنا غير اللي جيت منه."))
		monsters = self._nearby_monsters()
		if monsters:
			# Translators: {monsters} is a list of monster names.
			parts.append(_("قريب منك: {monsters}.").format(monsters=_("، ").join(monsters)))
		if self.floor.loot.get((self.player.x, self.player.y)):
			# Translators: {item} is the name of an item on the floor.
			parts.append(_("تحت رجلك: {item}.").format(item=self._item_name(self.floor.loot[(self.player.x, self.player.y)])))
		if (self.player.x, self.player.y) == self.floor.stairs:
			parts.append(_("فيه سلم نازل لتحت هنا. اضغط O عشان تنزل."))
		parts.append(self.status())
		return " ".join(parts)

	def status(self) -> str:
		# Translators: {hp} and {max_hp} are hit points, {level} is the player level.
		text = _("صحتك {hp} من {max_hp}، ومستواك {level}.").format(
			hp=self.player.hp, max_hp=self.player.max_hp, level=self.player.level,
		)
		if self.player.inventory:
			# Translators: {count} is the number of carried items.
			text += _(" شايل {count} حاجة.").format(count=len(self.player.inventory))
		return text

	def _nearby_monsters(self) -> list[str]:
		names = []
		if self.floor is None:
			return names
		for monster in self.floor.monsters:
			if abs(monster.x - self.player.x) <= 2 and abs(monster.y - self.player.y) <= 2:
				names.append(monster.name)
		return names

	@staticmethod
	def _item_name(key: str) -> str:
		return ITEMS.get(key, {}).get("name", key)

	# ---------------------------------------------------------------- actions

	def move(self, direction: str) -> str:
		"""Move one step, or attack whatever stands there. One turn either way."""
		if not self._ready():
			return self.last_words
		if direction not in DIRECTIONS:
			# Translators: shown when the direction name is unknown.
			return _("مفيش اتجاه بالاسم ده. الاتجاهات: شمال، جنوب، شرق، غرب.")
		dx, dy = DIRECTIONS[direction]
		target_x = self.player.x + dx
		target_y = self.player.y + dy
		monster = self.floor.monster_at(target_x, target_y)
		if monster is not None:
			return self._attack(monster)
		if not self.floor.walkable(target_x, target_y):
			# Translators: {direction} is a compass direction.
			return _("مفيش طريق {direction}، في حيطة.").format(direction=DIRECTION_NAMES[direction])
		self.player.x = target_x
		self.player.y = target_y
		self.last_cue = "step"
		message = self._after_move()
		self._end_turn()
		return message

	def _after_move(self) -> str:
		if (self.player.x, self.player.y) == self.floor.stairs:
			return _("وصلت للسلم. اضغط O عشان تنزل للطابق اللي تحت.")
		room = self.floor.room_at(self.player.x, self.player.y)
		if room is not None:
			# Translators: {number} is the room number.
			return _("دخلت أوضة رقم {number}. اضغط D لوصف المكان.").format(number=room.number)
		return _("أنت في ممر. اضغط D لوصف المكان.")

	def _attack(self, monster: Monster) -> str:
		roll = self.rng.randint(1, 6) + self.player.attack + self.player.weapon
		if roll < monster.attack + 3:
			# Translators: {monster} is the name of the enemy.
			message = _("ضربتك على {monster} جت في الهوا.").format(monster=monster.name)
		else:
			self.last_cue = "hit"
			damage = max(1, self.rng.randint(1, 4) + self.player.weapon)
			monster.hp -= damage
			if monster.hp <= 0:
				self.floor.monsters.remove(monster)
				self.stats["kills"] += 1
				self._unlock("first_blood")
				self._gain_xp(monster.xp)
				# Translators: {monster} is the name of the enemy.
				message = _("قتلت {monster}.").format(monster=monster.name)
			else:
				# Translators: {monster} is the enemy, {damage} the damage dealt, {hp} its remaining health.
				message = _("ضربت {monster}، نزلت صحته {damage}، باقي له {hp}.").format(
					monster=monster.name, damage=damage, hp=monster.hp,
				)
		self._end_turn()
		return message

	def _gain_xp(self, amount: int) -> None:
		self.player.xp += amount
		while self.player.xp >= self.player.next_level:
			self.player.xp -= self.player.next_level
			self.player.level += 1
			self.player.next_level = int(self.player.next_level * 1.6)
			self.player.max_hp += 4
			self.player.hp = self.player.max_hp
			self.player.attack += 1
			self.last_cue = "level"
			self.messages.append(_("طلعت مستوى. صحتك اتجددت بالكامل."))

	def take(self) -> str:
		if not self._ready():
			return self.last_words
		key = self.floor.loot.pop((self.player.x, self.player.y), None)
		if key is None:
			return _("مفيش حاجة تحت رجلك تاخدها.")
		self.player.inventory.append(key)
		self.last_cue = "pickup"
		if len(self.player.inventory) + self.stats.get("taken", 0) >= 10:
			self._unlock("collector")
		self._save()
		# Translators: {item} is the name of the item picked up.
		return _("خدت {item}.").format(item=self._item_name(key))

	def use(self, item_key: str | None = None) -> str:
		if not self._ready():
			return self.last_words
		if not self.player.inventory:
			return _("مش شايل حاجة تستخدمها.")
		if item_key is None:
			item_key = self._first_useful_item()
		if item_key not in self.player.inventory:
			return _("الحاجة دي مش في شنطتك.")
		spec = ITEMS.get(item_key, {})
		kind = spec.get("kind")
		if kind == "heal":
			healed = min(spec["power"], self.player.max_hp - self.player.hp)
			if healed <= 0:
				return _("صحتك كاملة، والجرعة هتضيع على الفاضي.")
			self.player.hp += healed
			self.player.inventory.remove(item_key)
			self._save()
			# Translators: {amount} is the number of hit points healed.
			return _("شربت الجرعة، رجعت لك {amount} نقطة صحة.").format(amount=healed)
		if kind == "weapon":
			self.player.weapon = max(self.player.weapon, spec["power"])
			self.player.inventory.remove(item_key)
			self._save()
			# Translators: {item} is the name of the weapon.
			return _("مسكت {item}، ضربتك بقت أقوى.").format(item=spec["name"])
		if kind == "armour":
			self.player.armour = max(self.player.armour, spec["power"])
			self.player.defence = self.player.armour
			self.player.inventory.remove(item_key)
			self._save()
			# Translators: {item} is the name of the armour.
			return _("لبست {item}، دفاعك بقى أقوى.").format(item=spec["name"])
		if kind == "light":
			self.player.light = max(self.player.light, spec["power"])
			self.player.inventory.remove(item_key)
			self._save()
			return _("ولّعت المشعل، وبقيت شايف حواليك أحسن.")
		return _("الحاجة دي مش بتنفع تتستخدم كده.")

	def _first_useful_item(self) -> str | None:
		for key in self.player.inventory:
			if ITEMS.get(key, {}).get("kind") == "heal" and self.player.hp < self.player.max_hp:
				return key
		for key in self.player.inventory:
			if ITEMS.get(key, {}).get("kind") in ("weapon", "armour", "light"):
				return key
		return self.player.inventory[0] if self.player.inventory else None

	def inventory(self) -> str:
		if not self.player.inventory:
			return _("شنطتك فاضية.")
		names = [self._item_name(key) for key in self.player.inventory]
		# Translators: {items} is a list of carried item names.
		return _("شايل: {items}. اضغط U عشان تستخدم أول حاجة تنفع.").format(items=_("، ").join(names))

	def descend(self) -> str:
		if not self._ready():
			return self.last_words
		if (self.player.x, self.player.y) != self.floor.stairs:
			return _("مفيش سلم هنا. دوّر على السلم في آخر أوضة.")
		if self.floor.depth >= MAX_DEPTH:
			self.won = True
			self.finished = True
			self.stats["wins"] += 1
			self.last_cue = "victory"
			self._unlock("champion")
			self._save()
			return _("وصلت لآخر طابق في القبو وطلعت منه. خلصت اللعبة، وأي حد يعيدها هيلاقي قبو جديد.")
		depth = self.floor.depth + 1
		self.floor = generate_floor(depth, self.seed + depth * 7919)
		self.player.x, self.player.y = self.floor.rooms[0].center()
		self.stats["deepest"] = max(self.stats["deepest"], depth)
		self.last_cue = "descend"
		if depth >= 3:
			self._unlock("delver")
		if depth >= 5:
			self._unlock("deep_diver")
		self._save()
		# Translators: {depth} is the name of the new dungeon level.
		return _("نزلت. أنت دلوقتي في {depth}. الأعداء هنا أقوى.").format(depth=self._floor_name())

	def help_text(self) -> str:
		return "\n".join([
			_("الأوامر كلها بالكيبورد، ومفيش حاجة محتاجة ماوس."),
			_("الأسهم: تتحرك شمال وجنوب وشرق وغرب، ولو فيه عدو قدامك الضغط عليه بيهجمه."),
			_("D: يوصف المكان اللي أنت فيه، والمخارج، واللي قريب منك."),
			_("T: تاخد اللي تحت رجلك."),
			_("U: تستخدم أول حاجة تنفع في شنطتك."),
			_("I: تسمع اللي شايبه."),
			_("O: تنزل السلم لو أنت واقف عليه."),
			_("N: لعبة جديدة من أول وجديد."),
			_("H: تسمع الأوامر دي تاني."),
			_("X: تخرج من وضع اللعب وترجع للكيبورد العادي."),
			_("اللعبة بتحفظ لوحدها بعد كل خطوة، ولو قفلت NVDA هتكمل من نفس المكان."),
		])

	def _unlock(self, key: str) -> None:
		if key in self.achievements and not self.achievements[key]:
			self.achievements[key] = True
			# Translators: {name} is the name of an unlocked achievement.
			self.new_achievements.append(_("إنجاز جديد: {name}").format(name=ACHIEVEMENTS[key]))

	def take_achievements(self) -> list[str]:
		items = self.new_achievements
		self.new_achievements = []
		return items

	# --------------------------------------------------------------- settings

	def cycle_volume(self) -> str:
		steps = (0, 30, 60, 100)
		current = self.settings["volume"]
		index = steps.index(current) if current in steps else 2
		self.settings["volume"] = steps[(index + 1) % len(steps)]
		self._save()
		return self.volume_label()

	def volume_label(self) -> str:
		volume = self.settings["volume"]
		if volume <= 0:
			return _("الصوت متوقف.")
		if volume <= 30:
			return _("الصوت منخفض.")
		if volume <= 60:
			return _("الصوت عادي.")
		return _("الصوت عالي.")

	def cycle_detail(self) -> str:
		self.settings["detail"] = self.settings["detail"] % 3 + 1
		self._save()
		return self.detail_label()

	def detail_label(self) -> str:
		detail = self.settings["detail"]
		if detail == 1:
			return _("التفاصيل موجزة: الرسائل قصيرة بس.")
		if detail == 2:
			return _("التفاصيل عادية.")
		return _("التفاصيل مفصلة: بتسمع كل حاجة بتحصل.")

	def cycle_difficulty(self) -> str:
		current = self.settings["difficulty"]
		index = DIFFICULTIES.index(current) if current in DIFFICULTIES else 1
		self.settings["difficulty"] = DIFFICULTIES[(index + 1) % len(DIFFICULTIES)]
		self._save()
		return self.difficulty_label()

	def difficulty_label(self) -> str:
		return _("الصعوبة: {name}. بتأثر على اللعبة الجديدة.").format(
			name=DIFFICULTY_NAMES.get(self.settings["difficulty"], self.settings["difficulty"]),
		)

	def achievements_text(self) -> str:
		lines = []
		for key, name in ACHIEVEMENTS.items():
			mark = _("تم") if self.achievements.get(key) else _("لسه")
			lines.append(f"{mark}: {name}")
		# Translators: {runs}, {kills}, {deepest} are counters from the player's record.
		lines.append(_("جولات {runs}، قتل {kills}، أعمق طابق {deepest}.").format(
			runs=self.stats["runs"], kills=self.stats["kills"], deepest=self.stats["deepest"],
		))
		return "\n".join(lines)

	def welcome_text(self) -> str:
		return "\n".join([
			_("أهلًا بيك في Ash Vault."),
			_("لعبة استكشاف زنزانة بدور بدور. بتنزل قبو مولّد، وتقاتل، وتجمع، وتنزل أعمق."),
			_("الأسهم بتحرّكك، ولو فيه عدو قدامك الضغط عليه بيهجمه."),
			_("D يوصف المكان، T ياخد، U يستخدم، I الشنطة، O ينزل السلم، N لعبة جديدة."),
			_("V سجلك وإنجازاتك، C الصوت، G مستوى التفاصيل، B الصعوبة، H كل الأوامر، X خروج من وضع اللعب."),
			_("اللعبة بتحفظ لوحدها بعد كل خطوة."),
		])

	def _ready(self) -> bool:
		if self.floor is None:
			self.last_words = _("مفيش لعبة مفتوحة. اضغط N لبدء لعبة جديدة.")
			return False
		if self.finished:
			self.last_words = _("اللعبة خلصت. اضغط N عشان تبدأ من جديد.")
			return False
		return True

	# ------------------------------------------------------------------ turns

	def _end_turn(self) -> None:
		"""Every enemy takes its turn after the player's action."""
		self.turn += 1
		if self.turn >= 50:
			self._unlock("survivor")
		if self.floor is None or self.finished:
			return
		for monster in list(self.floor.monsters):
			self._monster_turn(monster)
			if self.player.hp <= 0:
				self._die()
				return
		self._save()

	def _monster_turn(self, monster: Monster) -> None:
		distance = abs(monster.x - self.player.x) + abs(monster.y - self.player.y)
		if distance == 1:
			self._monster_attacks(monster)
			return
		if distance > 6:
			return
		steps = []
		if monster.x < self.player.x:
			steps.append((1, 0))
		elif monster.x > self.player.x:
			steps.append((-1, 0))
		if monster.y < self.player.y:
			steps.append((0, 1))
		elif monster.y > self.player.y:
			steps.append((0, -1))
		for dx, dy in steps:
			x, y = monster.x + dx, monster.y + dy
			if self.floor.walkable(x, y) and not self.floor.monster_at(x, y) and (x, y) != (self.player.x, self.player.y):
				monster.x, monster.y = x, y
				return

	def _monster_attacks(self, monster: Monster) -> None:
		roll = self.rng.randint(1, 6) + monster.attack
		if roll < 4 + self.player.defence:
			self.messages.append(_("هجوم {monster} جت في الهوا.").format(monster=monster.name))
			return
		damage = max(1, self.rng.randint(1, monster.damage) - self.player.armour)
		self.player.hp -= damage
		# Translators: {monster} is the enemy, {damage} the damage taken, {hp} the remaining health.
		self.messages.append(_("{monster} ضربك، خسرت {damage}، باقي لك {hp}.").format(
			monster=monster.name, damage=damage, hp=max(0, self.player.hp),
		))

	def _die(self) -> None:
		self.finished = True
		self.stats["deaths"] += 1
		self.last_cue = "death"
		self.stats["deepest"] = max(self.stats["deepest"], self.floor.depth)
		self._save()
		self.messages.append(_("مات. الضربة الأخيرة كانت أقوى من صحتك."))
		self.messages.append(_("الموت هنا نهائي، ومفيش رجوع، لكن سجلك محفوظ."))

	def take_messages(self) -> list[str]:
		messages = self.messages
		self.messages = []
		return messages

	# ------------------------------------------------------------------- save

	def as_dict(self) -> dict:
		return {
			"schema": PROFILE_SCHEMA,
			"seed": self.seed,
			"turn": self.turn,
			"finished": self.finished,
			"won": self.won,
			"stats": dict(self.stats),
			"settings": dict(self.settings),
			"achievements": dict(self.achievements),
			"player": self.player.as_dict(),
			"floor": None
			if self.floor is None
			else {
				"depth": self.floor.depth,
				"seed": self.floor.seed,
				"stairs": list(self.floor.stairs),
				"monsters": [monster.as_dict() for monster in self.floor.monsters],
				"loot": {f"{x},{y}": key for (x, y), key in self.floor.loot.items()},
			},
		}

	def _save(self) -> None:
		if self.profile_path is None:
			return
		try:
			self.profile_path.parent.mkdir(parents=True, exist_ok=True)
			self.profile_path.write_text(json.dumps(self.as_dict(), ensure_ascii=False), encoding="utf-8")
		except OSError:
			pass

	def _load(self) -> None:
		if self.profile_path is None or not self.profile_path.is_file():
			return
		try:
			raw = json.loads(self.profile_path.read_text(encoding="utf-8"))
			if not isinstance(raw, dict) or raw.get("schema") != PROFILE_SCHEMA:
				return
			self.seed = int(raw.get("seed", self.seed))
			self.turn = int(raw.get("turn", 0))
			self.finished = bool(raw.get("finished", False))
			self.won = bool(raw.get("won", False))
			settings = raw.get("settings") or {}
			for key, value in self.settings.items():
				if key in settings:
					self.settings[key] = settings[key]
			achievements = raw.get("achievements") or {}
			for key in self.achievements:
				self.achievements[key] = bool(achievements.get(key, False))
			stats = raw.get("stats") or {}
			for key in self.stats:
				self.stats[key] = int(stats.get(key, self.stats[key]))
			self.player = Player.from_dict(raw.get("player") or {"x": 0, "y": 0, "hp": 20, "max_hp": 20, "attack": 3})
			floor_raw = raw.get("floor")
			if not isinstance(floor_raw, dict):
				return
			depth = int(floor_raw.get("depth", 1))
			floor = generate_floor(depth, int(floor_raw.get("seed", self.seed)))
			floor.monsters = [Monster.from_dict(item) for item in floor_raw.get("monsters", [])]
			floor.stairs = tuple(floor_raw.get("stairs", list(floor.stairs)))
			loot = {}
			for position, key in (floor_raw.get("loot") or {}).items():
				x_text, _, y_text = position.partition(",")
				loot[(int(x_text), int(y_text))] = str(key)
			floor.loot = loot
			self.floor = floor
			self.resumed = True
		except (ValueError, TypeError, KeyError):
			self.floor = None
			self.player = Player()
