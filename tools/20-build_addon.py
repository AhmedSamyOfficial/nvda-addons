#!/usr/bin/env python3
# -*- coding: UTF-8 -*-
# SPDX-FileCopyrightText: 2026 Ahmed Sami
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the One Liar NVDA add-on package.

Usage::

    python tools/build_addon.py --check
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addon"
DIST = ROOT / "dist"

REQUIRED = (
	"manifest.ini",
	"globalPlugins/oneLiar.py",
	"globalPlugins/oneLiarEngine.py",
	"globalPlugins/oneLiarAudio.py",
	"globalPlugins/oneLiarUi.py",
	"sounds/correct.wav",
	"sounds/wrong.wav",
	"sounds/eliminated.wav",
	"sounds/new_case.wav",
	"sounds/select.wav",
	"sounds/win.wav",
	"sounds/lose.wav",
	"CREDITS.md",
	"doc/ar/readme.html",
	"doc/en/readme.html",
)

FORBIDDEN_SUFFIXES = {".pyc", ".pyo", ".png", ".jpg", ".jpeg", ".mp3", ".ogg", ".mp4", ".exe", ".dll"}
FORBIDDEN_PARTS = {"__pycache__", ".git", ".github"}
MAX_PACKAGE_BYTES = 1024 * 1024


def read_manifest(path: Path) -> dict:
	"""Read manifest.ini the way NVDA's ConfigObj parser does.

	ConfigObj keeps the key case and strips one pair of surrounding quotes, so
	configparser's defaults cannot be used here.
	"""
	values: dict[str, str] = {}
	for raw_line in path.read_text(encoding="utf-8").splitlines():
		line = raw_line.strip()
		if not line or line.startswith(("#", ";")):
			continue
		if "=" not in line:
			continue
		key, value = line.split("=", 1)
		value = value.strip()
		if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
			value = value[1:-1]
		values[key.strip()] = value
	return values


def collect_files() -> list[Path]:
	files = []
	for path in sorted(ADDON.rglob("*")):
		if not path.is_file():
			continue
		relative = path.relative_to(ADDON)
		if FORBIDDEN_PARTS & set(relative.parts):
			continue
		if path.suffix.lower() in FORBIDDEN_SUFFIXES:
			continue
		files.append(path)
	return files


def validate(files: list[Path]) -> None:
	names = {path.relative_to(ADDON).as_posix() for path in files}
	for required in REQUIRED:
		if required not in names:
			raise SystemExit(f"missing required add-on file: {required}")


def build(files: list[Path], version: str) -> Path:
	DIST.mkdir(parents=True, exist_ok=True)
	output = DIST / f"oneLiar-{version}.nvda-addon"
	with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
		for path in files:
			name = path.relative_to(ADDON).as_posix()
			info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
			info.compress_type = ZIP_DEFLATED
			info.external_attr = 0o644 << 16
			archive.writestr(info, path.read_bytes())
	return output


def check_package(output: Path, manifest: dict) -> None:
	with ZipFile(output) as archive:
		names = set(archive.namelist())
		if "manifest.ini" not in names:
			raise SystemExit("the package has no manifest.ini at its root")
		if any(name.endswith((".pyc", ".pyo")) for name in names):
			raise SystemExit("the package contains bytecode")
		temporary = Path(tempfile.mkdtemp()) / "manifest.ini"
		temporary.write_bytes(archive.read("manifest.ini"))
		packed = read_manifest(temporary)
		if packed.get("version") != manifest.get("version"):
			raise SystemExit("the packaged manifest version does not match the source manifest")
		doc = packed.get("docFileName")
		if doc and not any(name.startswith("doc/") and name.endswith(doc) for name in names):
			raise SystemExit(f"docFileName {doc} is not in the package")
		uncompressed = sum(info.file_size for info in archive.infolist())
		for required in REQUIRED:
			if required not in names:
				raise SystemExit(f"the package is missing {required}")
	size = output.stat().st_size
	if size > MAX_PACKAGE_BYTES:
		raise SystemExit(f"the package is {size} bytes, over the {MAX_PACKAGE_BYTES} byte budget")
	print(f"package: {len(names)} files, {size:,} bytes ({uncompressed:,} bytes unpacked)")


def main() -> int:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--check", action="store_true", help="verify the archive after building it")
	parser.add_argument("--expect-version", default=None, help="fail unless the manifest has this version")
	arguments = parser.parse_args()

	manifest = read_manifest(ADDON / "manifest.ini")
	version = manifest.get("version", "").strip()
	if not version:
		raise SystemExit("the manifest has no version")
	if arguments.expect_version and arguments.expect_version != version:
		raise SystemExit(f"manifest version {version} does not match the expected {arguments.expect_version}")

	files = collect_files()
	validate(files)
	output = build(files, version)
	digest = hashlib.sha256(output.read_bytes()).hexdigest()
	if arguments.check:
		check_package(output, manifest)
	output.with_suffix(".nvda-addon.sha256").write_text(f"{digest}  {output.name}\n", encoding="utf-8")
	print(f"built {output.relative_to(ROOT)} ({output.stat().st_size:,} bytes)")
	print(f"sha256 {digest}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
