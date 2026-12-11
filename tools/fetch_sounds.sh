#!/bin/sh
# How the sound effects in addon/sounds were made.
#
# Every source file is CC0 1.0 from a Kenney pack; see addon/CREDITS.md.
# The packs are downloaded, the chosen files are converted to mono 16 bit
# 22050 Hz WAV with the silence trimmed and the peak set to -2 dBFS, and the
# result is copied into addon/sounds. Run from the repository root with ffmpeg
# and curl installed.
set -eu

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
UA='Mozilla/5.0 (X11; Linux x86_64)'

fetch_pack() {
	slug=$1
	id=$(printf 'assets/%s' "$slug" | od -An -tx1 | tr -d ' \n')
	url=$(curl -sL -A "$UA" -H "Referer: https://kenney.nl/assets/$slug" \
		"https://kenney.nl/download-link/$id" |
		python3 -c 'import json,sys; print(json.load(sys.stdin)["url"])')
	curl -sL -A "$UA" -o "$work/$slug.zip" "$url"
	mkdir -p "$work/$slug"
	unzip -qo "$work/$slug.zip" -d "$work/$slug"
}

fetch_pack interface-sounds
fetch_pack ui-audio
fetch_pack music-jingles

convert() {
	source=$1
	name=$2
	trim='silenceremove=start_periods=1:start_silence=0.02:start_threshold=-50dB:detection=peak,areverse,silenceremove=start_periods=1:start_silence=0.02:start_threshold=-50dB:detection=peak,areverse'
	ffmpeg -v quiet -y -i "$source" -af "$trim" -ac 1 -ar 22050 -sample_fmt s16 "$work/$name.raw.wav"
	peak=$(ffmpeg -v info -i "$work/$name.raw.wav" -af volumedetect -f null - 2>&1 |
		sed -n 's/.*max_volume: \(-\{0,1\}[0-9.]*\) dB.*/\1/p')
	gain=$(python3 -c "print(f'{-2.0 - float($peak):.2f}')")
	ffmpeg -v quiet -y -i "$work/$name.raw.wav" -af "volume=${gain}dB" \
		-ac 1 -ar 22050 -sample_fmt s16 -bitexact "addon/sounds/$name.wav"
}

convert "$work/interface-sounds/Audio/open_001.ogg" new_case
convert "$work/ui-audio/Audio/rollover1.ogg" select
convert "$work/interface-sounds/Audio/drop_002.ogg" eliminated
convert "$work/interface-sounds/Audio/error_006.ogg" wrong
convert "$work/interface-sounds/Audio/confirmation_001.ogg" correct
convert "$work/music-jingles/Audio/Pizzicato jingles/jingles_PIZZI02.ogg" win
convert "$work/music-jingles/Audio/Pizzicato jingles/jingles_PIZZI00.ogg" lose

ls -l addon/sounds
