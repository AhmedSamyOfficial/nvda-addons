# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Deduction engine for One Liar, an audio and text mystery game for NVDA.

A case is a small logic puzzle generated from rules, never from stored
content: a group of people were each in a different room, exactly one of them
is the culprit, and the culprit is the only one whose statements are false.
The engine generates a case and then proves, by exhaustive search, that the
statements leave exactly one possible culprit. A case that does not pass that
proof is thrown away, so the player is never asked to guess.

The engine also owns the player's profile: the record, the campaign rank, the
sound setting and the case in progress, so closing NVDA does not lose a case.

Nothing here touches the network, plays audio, or talks to NVDA's interface.
Every user visible string goes through ``_()`` so a translation can be added
without touching the code.
"""
from __future__ import annotations

import json
import random
from itertools import permutations
from pathlib import Path

import addonHandler
import log

addonHandler.initTranslation()

# name, gender, job. The gender only drives the Arabic verb agreement.
SUSPECTS = (
	("سليم", "m", "الطبيب"),
	("هدى", "f", "الطبيبة"),
	("كريم", "m", "النجار"),
	("نور", "f", "المعلمة"),
	("فؤاد", "m", "المحاسب"),
	("ليلى", "f", "الصيدلانية"),
	("مروان", "m", "المزارع"),
	("سلمى", "f", "الخبازة"),
)

PLACES = ("المطبخ", "الحديقة", "المكتب", "المرآب", "السطح", "القبو", "المخزن", "الشرفة")

LEVELS = {
	"easy": {"suspects": 3, "places": 4, "statements": 2, "attempts": 3},
	"medium": {"suspects": 4, "places": 5, "statements": 2, "attempts": 3},
	"hard": {"suspects": 5, "places": 6, "statements": 3, "attempts": 2},
	"expert": {"suspects": 5, "places": 7, "statements": 3, "attempts": 2},
	"master": {"suspects": 6, "places": 8, "statements": 3, "attempts": 2},
}

LEVEL_ORDER = ("easy", "medium", "hard", "expert", "master")

# How often each kind of clue is drawn when a suspect has to say something.
STATEMENT_WEIGHTS = {
	"in": 5,
	"not_in": 2,
	"nobody": 2,
	"either": 1,
	"culprit_in": 2,
	"culprit_not_in": 1,
}

# Campaign ranks, by the number of solved cases.
RANKS = (
	(0, "متدرّب"),
	(5, "محقق"),
	(15, "محقق أول"),
	(30, "خبير"),
	(50, "كبير المحققين"),
	(90, "أسطورة التحقيق"),
)

PROFILE_SCHEMA = 1
MAX_LOG = 20

DEFAULT_PROFILE = {
	"schema": PROFILE_SCHEMA,
	"solved": 0,
	"failed": 0,
	"streak": 0,
	"best_streak": 0,
	"hints": 0,
	"sound_volume": 60,
	"level": "medium",
	"case": None,
	"log": [],
}


def attempts_phrase(count: int) -> str:
	"""Return the Arabic wording for a small number of attempts."""
	if count == 1:
		# Translators: one attempt left.
		return _("محاولة واحدة")
	if count == 2:
		# Translators: two attempts left.
		return _("محاولتان")
	if 3 <= count <= 10:
		# Translators: three to ten attempts left. {count} is the number.
		return _("{count} محاولات").format(count=count)
	# Translators: eleven or more attempts left. {count} is the number.
	return _("{count} محاولة").format(count=count)


def level_label(level: str) -> str:
	labels = {
		# Translators: difficulty level name.
		"easy": _("سهل"),
		# Translators: difficulty level name.
		"medium": _("متوسط"),
		# Translators: difficulty level name.
		"hard": _("صعب"),
		# Translators: difficulty level name.
		"expert": _("خبير"),
		# Translators: difficulty level name.
		"master": _("محترف"),
	}
	return labels.get(level, level)


def rank_for(solved: int) -> tuple[str, int, int]:
	"""Return the rank name, the solved count it started at, and the next one."""
	current_name, current_floor, next_floor = RANKS[0][1], RANKS[0][0], None
	for index, (threshold, name) in enumerate(RANKS):
		if solved >= threshold:
			current_name, current_floor = name, threshold
			next_floor = RANKS[index + 1][0] if index + 1 < len(RANKS) else None
	return current_name, current_floor, next_floor


def _place_sentence(place: str) -> str:
	# Translators: a suspect says where they were. {place} is a room name.
	return _("كنت في {place}.").format(place=place)


def _place_not_sentence(place: str) -> str:
	# Translators: a suspect denies being in a room. {place} is a room name.
	return _("لم أكن في {place}.").format(place=place)


def _other_sentence(other: str, gender: str, place: str) -> str:
	verb = _("كان") if gender == "m" else _("كانت")
	# Translators: a suspect says where another person was. {other} is a name, {verb} agrees with that person's gender, {place} is a room name.
	return _("{other} {verb} في {place}.").format(other=other, verb=verb, place=place)


def _other_not_sentence(other: str, gender: str, place: str) -> str:
	verb = _("لم يكن") if gender == "m" else _("لم تكن")
	# Translators: a suspect says another person was not in a room. {other} is a name, {verb} agrees with that person's gender, {place} is a room name.
	return _("{other} {verb} في {place}.").format(other=other, verb=verb, place=place)


def _nobody_sentence(place: str) -> str:
	# Translators: a suspect says a room was empty. {place} is a room name.
	return _("لم يكن أحد في {place}.").format(place=place)


def _either_sentence(who: str, gender: str, place: str, other: str, other_gender: str, other_place: str) -> str:
	verb = _("كان") if gender == "m" else _("كانت")
	other_verb = _("كان") if other_gender == "m" else _("كانت")
	# Translators: an either/or clue. {who} and {other} are names, {verb} and {other_verb} agree with their gender, {place} and {other_place} are room names.
	return _("إما {who} {verb} في {place} أو {other} {other_verb} في {other_place}.").format(
		who=who, verb=verb, place=place, other=other, other_verb=other_verb, other_place=other_place,
	)


def statement_is_true(statement: dict, world: dict[str, str], culprit: str) -> bool:
	"""Return whether ``statement`` holds in the given assignment of people to rooms.

	``culprit`` is the person the role clues refer to; when testing a candidate
	it is that candidate.
	"""
	kind = statement["kind"]
	params = statement["params"]
	if kind == "in":
		return world[params["who"]] == params["place"]
	if kind == "not_in":
		return world[params["who"]] != params["place"]
	if kind == "nobody":
		return params["place"] not in world.values()
	if kind == "culprit_in":
		return world[culprit] == params["place"]
	if kind == "culprit_not_in":
		return world[culprit] != params["place"]
	if kind == "either":
		return (
			world[params["who"]] == params["place"]
			or world[params["other"]] == params["other_place"]
		)
	raise ValueError(f"unknown statement kind: {kind}")


def _statement_candidates(
	speaker: str,
	subject: str | None,
	world: dict,
	want_true: bool,
	others: list[str],
	culprit: str,
) -> list[dict]:
	"""List statements about ``subject`` that are true, or false, in ``world``.

	``subject`` is the person a statement is about; ``None`` means a claim that
	a room was empty. Two people can also be named in one either/or claim,
	which is a different kind of clue and needs two people to check.
	"""
	occupied = sorted(set(world.values()))
	empty_places = [place for place in PLACES if place not in occupied]
	candidates: list[dict] = []
	if subject is None:
		for place in empty_places if want_true else occupied:
			candidates.append({"kind": "nobody", "params": {"place": place}})
		return candidates

	if want_true:
		candidates.append({"kind": "in", "params": {"who": subject, "place": world[subject]}})
		for place in empty_places:
			candidates.append({"kind": "not_in", "params": {"who": subject, "place": place}})
	else:
		for place in PLACES:
			if place != world[subject]:
				candidates.append({"kind": "in", "params": {"who": subject, "place": place}})
		candidates.append({"kind": "not_in", "params": {"who": subject, "place": world[subject]}})

	# Claims about the culprit's own room, from the speaker's own slot.
	if subject == speaker:
		if want_true:
			candidates.append({"kind": "culprit_in", "params": {"place": world[culprit]}})
			for place in empty_places:
				candidates.append({"kind": "culprit_not_in", "params": {"place": place}})
		else:
			for place in PLACES:
				if place != world[culprit]:
					candidates.append({"kind": "culprit_in", "params": {"place": place}})
			candidates.append({"kind": "culprit_not_in", "params": {"place": world[culprit]}})

	# Either/or claims: one true part is enough for a true clue, while a false
	# one needs both parts wrong.
	for other in others:
		if other == subject:
			continue
		if want_true:
			for place in PLACES:
				if place == world[subject]:
					continue
				candidates.append({
					"kind": "either",
					"params": {"who": subject, "place": world[subject], "other": other, "other_place": place},
				})
		else:
			for place in PLACES:
				if place == world[subject]:
					continue
				for other_place in PLACES:
					if other_place == world[other]:
						continue
					candidates.append({
						"kind": "either",
						"params": {"who": subject, "place": place, "other": other, "other_place": other_place},
					})
	return candidates


def _statement_key(statement: dict) -> tuple:
	return (statement["kind"],) + tuple(sorted(statement["params"].items()))


def _make_statements(
	rng,
	speaker: str,
	others: list[str],
	world: dict,
	count: int,
	want_true: bool,
	used: set,
	culprit: str,
) -> list[dict]:
	"""Build ``count`` statements by ``speaker``, each about a different person.

	Keeping the subjects distinct stops one suspect from making two claims
	that cancel each other out, which would hand the answer to the player.
	"""
	subjects: list[str | None] = [speaker]
	pool = list(others)
	rng.shuffle(pool)
	subjects.extend(pool)
	if count > len(subjects):
		subjects.extend([None] * (count - len(subjects)))
	elif count >= 3 and rng.random() < 0.5:
		subjects[count - 1] = None
	statements: list[dict] = []
	either_used = False
	for subject in subjects[:count]:
		candidates = [
			candidate for candidate in _statement_candidates(speaker, subject, world, want_true, others, culprit)
			if _statement_key(candidate) not in used
			and not (either_used and candidate["kind"] == "either")
		]
		if not candidates:
			continue
		# Plain place claims are the easiest to follow by ear and either/or
		# claims the hardest, so the kind is drawn first and only then the
		# wording; weighting the raw pool instead lets the sheer number of
		# either/or combinations swamp every other kind of clue.
		by_kind: dict[str, list[dict]] = {}
		for candidate in candidates:
			by_kind.setdefault(candidate["kind"], []).append(candidate)
		kinds = list(by_kind)
		kind = rng.choices(kinds, weights=[STATEMENT_WEIGHTS.get(name, 1) for name in kinds], k=1)[0]
		statement = dict(rng.choice(by_kind[kind]))
		either_used = either_used or statement["kind"] == "either"
		statement["speaker"] = speaker
		used.add(_statement_key(statement))
		statements.append(statement)
	return statements


def render_statement(statement: dict, suspects_by_name: dict) -> str:
	speaker = statement["speaker"]
	kind = statement["kind"]
	params = statement["params"]
	if kind == "in" and params["who"] == speaker:
		return _place_sentence(params["place"])
	if kind == "in":
		other = params["who"]
		return _other_sentence(other, suspects_by_name[other][1], params["place"])
	if kind == "not_in" and params["who"] == speaker:
		return _place_not_sentence(params["place"])
	if kind == "not_in":
		other = params["who"]
		return _other_not_sentence(other, suspects_by_name[other][1], params["place"])
	if kind == "culprit_in":
		# Translators: a clue about where the culprit was. {place} is a room name.
		return _("الجاني كان في {place}.").format(place=params["place"])
	if kind == "culprit_not_in":
		# Translators: a clue saying the culprit was not in a room. {place} is a room name.
		return _("الجاني لم يكن في {place}.").format(place=params["place"])
	if kind == "either":
		return _either_sentence(
			params["who"], suspects_by_name[params["who"]][1], params["place"],
			params["other"], suspects_by_name[params["other"]][1], params["other_place"],
		)
	return _nobody_sentence(params["place"])


def possible_culprits(names: list[str], places: list[str], statements: list[dict]) -> list[str]:
	"""Return every suspect who could be the culprit without contradiction.

	The culprit is the only person whose statements are all false, so a
	candidate survives when at least one arrangement of people in rooms makes
	their statements false and everybody else's true.
	"""
	found = []
	for candidate in names:
		for arrangement in permutations(places, len(names)):
			world = dict(zip(names, arrangement))
			if all(
				statement_is_true(statement, world, candidate) == (statement["speaker"] != candidate)
				for statement in statements
			):
				found.append(candidate)
				break
	return found


class Case:
	"""One generated case, ready to play."""

	def __init__(self, seed: int, level: str, suspects: tuple, world: dict, culprit: str, statements: list[dict]):
		self.seed = seed
		self.level = level
		self.suspects = suspects
		self.world = world
		self.culprit = culprit
		self.statements = statements
		self.suspects_by_name = {suspect[0]: suspect for suspect in suspects}

	def signature(self) -> str:
		"""A short fingerprint of the puzzle, used to avoid repeats."""
		parts = sorted(
			f"{statement['speaker']}|{_statement_key(statement)}"
			for statement in self.statements
		)
		return "|".join(parts) + f"|{self.culprit}"

	def statements_by(self, name: str) -> list[dict]:
		return [statement for statement in self.statements if statement["speaker"] == name]

	def lines_by(self, name: str) -> list[str]:
		return [render_statement(statement, self.suspects_by_name) for statement in self.statements_by(name)]

	def suspects_text(self) -> str:
		# Translators: {name} is a person's name, {job} their job.
		return "، ".join(_("{name} ({job})").format(name=name, job=job) for name, _gender, job in self.suspects)


def generate_case(seed: int, level: str = "medium") -> Case:
	"""Build a case that is provably solvable from its own statements."""
	config = LEVELS.get(level, LEVELS["medium"])
	rng = random.Random(seed)
	for _attempt in range(1500):
		suspects = tuple(rng.sample(SUSPECTS, config["suspects"]))
		names = [suspect[0] for suspect in suspects]
		places = rng.sample(PLACES, config["places"])
		world = dict(zip(names, places))
		culprit = rng.choice(names)
		used: set = set()
		statements: list[dict] = []
		for name in names:
			others = [other for other in names if other != name]
			statements.extend(_make_statements(
				rng, name, others, world, config["statements"], want_true=(name != culprit),
				used=used, culprit=culprit,
			))
		if len(statements) != config["statements"] * len(names):
			continue
		if possible_culprits(names, places, statements) == [culprit]:
			return Case(seed, level, suspects, world, culprit, statements)
	raise RuntimeError("could not generate a solvable case")


class OneLiarGame:
	"""The case in progress plus the player's profile."""

	def __init__(self, profile_path: Path):
		self.profile_path = Path(profile_path)
		self.profile = self._load_profile()
		self.case: Case | None = None
		self.attempts_left = 0
		self.eliminated: list[str] = []
		self.hints_used = 0
		self.finished = False
		self.recent_signatures: list[str] = []
		self._seed_counter = random.SystemRandom().randrange(1, 10 ** 6)
		self.resumed = self._restore_case()

	# ------------------------------------------------------------------ profile

	def _load_profile(self) -> dict:
		profile = json.loads(json.dumps(DEFAULT_PROFILE))
		try:
			raw = json.loads(self.profile_path.read_text(encoding="utf-8"))
		except (OSError, ValueError):
			return profile
		return self._validated_profile(raw, profile)

	def _validated_profile(self, raw, fallback: dict) -> dict:
		"""Return a safe profile built from ``raw``, or the defaults.

		The profile is a plain JSON file in the user's configuration folder: it
		can be edited, truncated by a crash or left behind by an older release,
		so nothing in it is trusted until it has the expected shape.
		"""
		if not isinstance(raw, dict):
			return fallback
		if raw.get("schema") != PROFILE_SCHEMA:
			return fallback
		for key in ("solved", "failed", "streak", "best_streak", "hints"):
			value = raw.get(key)
			if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
				fallback[key] = value
		volume = raw.get("sound_volume")
		if isinstance(volume, int) and not isinstance(volume, bool) and 0 <= volume <= 100:
			fallback["sound_volume"] = volume
		if raw.get("level") in LEVELS:
			fallback["level"] = raw["level"]
		entries = raw.get("log")
		if isinstance(entries, list):
			clean = []
			for entry in entries:
				if not isinstance(entry, dict):
					continue
				seed, level = entry.get("seed"), entry.get("level")
				hints, won = entry.get("hints"), entry.get("won")
				if not isinstance(seed, int) or isinstance(seed, bool):
					continue
				if level not in LEVELS or not isinstance(hints, int) or not isinstance(won, bool):
					continue
				clean.append({"seed": seed, "level": level, "hints": max(0, hints), "won": won})
			fallback["log"] = clean[-MAX_LOG:]
		saved_case = raw.get("case")
		if isinstance(saved_case, dict):
			seed, level = saved_case.get("seed"), saved_case.get("level")
			attempts = saved_case.get("attempts_left")
			eliminated = saved_case.get("eliminated")
			hints = saved_case.get("hints_used")
			finished = saved_case.get("finished")
			if (
				isinstance(seed, int) and not isinstance(seed, bool)
				and level in LEVELS
				and isinstance(attempts, int) and 0 <= attempts <= 9
				and isinstance(eliminated, list)
				and isinstance(hints, int) and hints >= 0
				and isinstance(finished, bool)
			):
				fallback["case"] = {
					"seed": seed,
					"level": level,
					"attempts_left": attempts,
					"eliminated": [name for name in eliminated if isinstance(name, str)],
					"hints_used": hints,
					"finished": finished,
				}
		return fallback

	def save_profile(self) -> None:
		payload = dict(self.profile)
		payload["case"] = None if self.case is None else {
			"seed": self.case.seed,
			"level": self.case.level,
			"attempts_left": self.attempts_left,
			"eliminated": list(self.eliminated),
			"hints_used": self.hints_used,
			"finished": self.finished,
		}
		try:
			self.profile_path.parent.mkdir(parents=True, exist_ok=True)
			temporary = self.profile_path.with_suffix(".tmp")
			temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
			temporary.replace(self.profile_path)
		except OSError as error:
			log.error(f"One Liar: cannot write the profile {self.profile_path}: {error}")

	# ------------------------------------------------------------------ settings

	@property
	def level(self) -> str:
		return self.profile["level"]

	@property
	def sound_volume(self) -> int:
		return self.profile["sound_volume"]

	def cycle_sound(self) -> int:
		"""Step through silent, quiet, normal and loud, then back to silent."""
		steps = (0, 30, 60, 100)
		current = self.profile["sound_volume"]
		try:
			index = steps.index(current)
		except ValueError:
			index = steps.index(60)
		self.profile["sound_volume"] = steps[(index + 1) % len(steps)]
		self.save_profile()
		return self.profile["sound_volume"]

	def sound_label(self) -> str:
		volume = self.profile["sound_volume"]
		if volume <= 0:
			# Translators: the game sound cues are switched off.
			return _("أصوات اللعبة متوقفة")
		if volume <= 30:
			# Translators: the game sound cues are at the low level.
			return _("أصوات اللعبة منخفضة")
		if volume <= 60:
			# Translators: the game sound cues are at the normal level.
			return _("أصوات اللعبة عادية")
		# Translators: the game sound cues are at the high level.
		return _("أصوات اللعبة عالية")

	def set_level(self, level: str) -> str:
		if level in LEVELS:
			self.profile["level"] = level
			self.save_profile()
		return level_label(self.level)

	def cycle_level(self) -> str:
		index = (LEVEL_ORDER.index(self.profile["level"]) + 1) % len(LEVEL_ORDER)
		return self.set_level(LEVEL_ORDER[index])

	# ------------------------------------------------------------------ campaign

	def rank(self) -> tuple[str, int, int | None]:
		return rank_for(self.profile["solved"])

	def rank_text(self) -> str:
		name, floor, next_floor = self.rank()
		if next_floor is None:
			# Translators: {rank} is the player's rank name, {solved} the number of solved cases.
			return _("رتبتك: {rank}. حلّيت {solved} قضية.").format(rank=name, solved=self.profile["solved"])
		# Translators: {rank} is the rank name, {left} how many more cases are needed, {next} the next rank name.
		return _("رتبتك: {rank}. باقي {left} قضية للوصول إلى {next}.").format(
			rank=name, left=next_floor - self.profile["solved"], next=rank_for(next_floor)[0],
		)

	def progress_text(self) -> str:
		lines = [self.rank_text()]
		# Translators: {solved} solved cases, {failed} failed ones, {streak} the current streak, {best} the best streak.
		lines.append(_("حلّيت {solved}، وفشلت في {failed}. التتابع الحالي {streak}، وأفضل تتابع {best}.").format(
			solved=self.profile["solved"], failed=self.profile["failed"],
			streak=self.profile["streak"], best=self.profile["best_streak"],
		))
		entries = self.profile["log"]
		if entries:
			lines.append(_("آخر القضايا:"))
			for entry in reversed(entries[-5:]):
				result = _("محلولة") if entry["won"] else _("فاشلة")
				# Translators: {seed} is the case number, {level} the difficulty, {result} solved or failed, {hints} hints used.
				lines.append(_("قضية {seed}، {level}، {result}، تلميحات {hints}").format(
					seed=entry["seed"], level=level_label(entry["level"]), result=result, hints=entry["hints"],
				))
		return "\n".join(lines)

	def _log_case(self, won: bool) -> None:
		if self.case is None:
			return
		self.profile["log"].append({
			"seed": self.case.seed,
			"level": self.case.level,
			"hints": self.hints_used,
			"won": won,
		})
		self.profile["log"] = self.profile["log"][-MAX_LOG:]

	# ------------------------------------------------------------------ cases

	def next_seed(self) -> int:
		self._seed_counter += 1
		return self._seed_counter

	def _apply_case(self, case: Case) -> None:
		self.case = case
		self.attempts_left = LEVELS[case.level]["attempts"]
		self.eliminated = []
		self.hints_used = 0
		self.finished = False

	def new_case(self, seed: int | None = None) -> Case:
		"""Open a case that has not already been played recently."""
		seed = self.next_seed() if seed is None else seed
		case = generate_case(seed, self.level)
		attempts = 0
		while case.signature() in self.recent_signatures and attempts < 25:
			seed = self.next_seed()
			case = generate_case(seed, self.level)
			attempts += 1
		self.recent_signatures.append(case.signature())
		self.recent_signatures = self.recent_signatures[-50:]
		self._apply_case(case)
		self.save_profile()
		return case

	def _restore_case(self) -> bool:
		"""Bring back the case in progress, if the profile holds one."""
		saved = self.profile.get("case")
		if not saved:
			return False
		try:
			case = generate_case(saved["seed"], saved["level"])
		except (RuntimeError, KeyError, TypeError):
			return False
		self._apply_case(case)
		self.attempts_left = saved["attempts_left"]
		self.eliminated = [name for name in saved["eliminated"] if name in case.suspects_by_name]
		self.hints_used = saved["hints_used"]
		self.finished = saved["finished"]
		return True

	@property
	def suspects(self) -> list[str]:
		if self.case is None:
			return []
		return [suspect[0] for suspect in self.case.suspects]

	def open_suspects(self) -> list[str]:
		return [name for name in self.suspects if name not in self.eliminated]

	def accuse(self, name: str) -> tuple[bool, str, str]:
		"""Accuse ``name``. Returns whether the case closed, the message and a cue name."""
		if self.case is None:
			# Translators: shown when the player acts before a case was generated.
			return False, _("لا توجد قضية مفتوحة. ابدأ قضية جديدة."), ""
		if self.finished:
			# Translators: shown when the player keeps accusing after the case ended.
			return True, _("القضية اتقفلت. ابدأ قضية جديدة."), ""
		if name not in self.suspects:
			# Translators: shown when the accused name is not part of the case.
			return False, _("الاسم ده مش من متهمي القضية."), ""
		if name in self.eliminated:
			# Translators: {name} is a person's name already ruled out by a hint.
			return False, _("الاسم ده مستبعد بتلميح. جرّب غيره.").format(name=name), ""
		if name == self.case.culprit:
			self.finished = True
			self.profile["solved"] += 1
			self.profile["streak"] += 1
			self.profile["best_streak"] = max(self.profile["best_streak"], self.profile["streak"])
			self.profile["hints"] += self.hints_used
			self._log_case(True)
			self.save_profile()
			# Translators: {name} is the culprit, {score} the number of solved cases, {streak} the current streak.
			return True, _("صح. الجاني: {name}. حلّيت {score} قضية، والتتابع {streak}.").format(
				name=name, score=self.profile["solved"], streak=self.profile["streak"],
			), "correct"
		self.attempts_left -= 1
		if self.attempts_left <= 0:
			self.finished = True
			self.profile["failed"] += 1
			self.profile["streak"] = 0
			self.profile["hints"] += self.hints_used
			self._log_case(False)
			self.save_profile()
			# Translators: {name} is the real culprit.
			return True, _("غلط، ومحاولاتك خلصت. الجاني: {name}.").format(name=self.case.culprit), "lose"
		self.save_profile()
		# Translators: {name} is the accused name, {attempts} the remaining attempts wording.
		return False, _("غلط. {name} مش الجاني. باقي لك {attempts}.").format(
			name=name, attempts=attempts_phrase(self.attempts_left),
		), "wrong"

	def hint(self) -> tuple[str, str]:
		"""Rule out one innocent suspect the player has not eliminated yet."""
		if self.case is None:
			# Translators: shown when the player asks for a hint before a case exists.
			return _("لا توجد قضية مفتوحة. ابدأ قضية جديدة."), ""
		if self.finished:
			# Translators: shown when the player asks for a hint after the case ended.
			return _("القضية اتقفلت. ابدأ قضية جديدة."), ""
		candidates = [name for name in self.open_suspects() if name != self.case.culprit]
		if not candidates:
			# Translators: shown when every innocent suspect is already ruled out.
			return _("مفيش تلميح إضافي. المتهمون الباقيون واحد منهم الجاني."), ""
		name = candidates[0]
		self.eliminated.append(name)
		self.hints_used += 1
		self.save_profile()
		# Translators: {name} is a person's name ruled out by the hint.
		return _("تلميح: استبعدنا {name} من قائمة المتهمين.").format(name=name), "eliminated"

	# ------------------------------------------------------------------ text

	def case_text(self) -> str:
		"""Return the full case description the player can browse."""
		if self.case is None:
			# Translators: shown when there is no open case.
			return _("لا توجد قضية مفتوحة. اضغط NVDA+Shift+P لبدء قضية.")
		lines = []
		# Translators: {seed} is the case number, {level} the difficulty name, {count} the number of suspects.
		lines.append(_("قضية رقم {seed}، مستوى {level}، {count} متهمين.").format(
			seed=self.case.seed, level=level_label(self.case.level), count=len(self.suspects),
		))
		# Translators: {suspects} is the list of suspects with their jobs.
		lines.append(_("المتهمون: {suspects}").format(suspects=self.case.suspects_text()))
		lines.append(_("كل واحد فيهم كان في مكان مختلف. واحد بس منهم هو الجاني، وكل كلامه كذب، والباقي كلامهم صدق."))
		lines.append("")
		for name in self.suspects:
			state = _(" (مستبعد)") if name in self.eliminated else ""
			# Translators: {name} is a person's name, {state} marks a ruled out suspect.
			lines.append(_("{name}{state}:").format(name=name, state=state))
			for line in self.case.lines_by(name):
				lines.append(f"  {line}")
		lines.append("")
		if self.finished:
			# Translators: shown when the case is over.
			lines.append(_("القضية اتقفلت. ابدأ قضية جديدة."))
		else:
			# Translators: {attempts} is the remaining attempts wording.
			lines.append(_("باقي لك {attempts}.").format(attempts=attempts_phrase(self.attempts_left)))
		lines.append(self.progress_text())
		# Translators: {seed} is the case number the player can share or replay.
		lines.append(_("رقم القضية: {seed}").format(seed=self.case.seed))
		return "\n".join(lines)
