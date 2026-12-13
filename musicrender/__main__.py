import argparse
import importlib
import os
import shutil
import sys

from .gm import DRUM_KEYS, GM_NAMES, KIT_PRESETS, SYNTH_NAMES
from .render import DEFAULT_SOUNDFONT, RenderScore, WriteMp3, WriteWav
from .score import ParseScore, ScoreError
from .synth import SAMPLE_RATE, SFX_PRESETS, RenderSfx

import numpy as np


def LoadScore(path):
    with open(path, encoding="utf-8") as handle:
        return ParseScore(handle.read())


def PrintSummary(score):
    print(f"Title: {score.title}")
    print(f"Tempo: {score.tempo:g} bpm, time {score.time_signature[0]}/{score.time_signature[1]}")
    for track in score.tracks.values():
        bars = track.cursor / score.beats_per_bar
        print(f"  {track.name:<10} {track.label:<24} {len(track.notes):>4} notes, {bars:g} bars")
    for warning in score.warnings:
        print(f"warning: {warning}")


def FilterTracks(score, solo, mute):
    names = set(score.tracks)
    for label, chosen in (("--solo", solo), ("--mute", mute)):
        unknown = set(chosen.split(",")) - names - {""} if chosen else set()
        if unknown:
            raise ValueError(f"{label}: no such track {', '.join(sorted(unknown))}. Tracks are: {', '.join(score.tracks)}")
    if solo:
        keep = set(solo.split(","))
        score.tracks = {n: t for n, t in score.tracks.items() if n in keep}
    if mute:
        drop = set(mute.split(","))
        score.tracks = {n: t for n, t in score.tracks.items() if n not in drop}


def CommandCheck(args):
    PrintSummary(LoadScore(args.score))


def CommandRender(args):
    from .export import WriteMidi, WritePianoRoll

    score = LoadScore(args.score)
    FilterTracks(score, args.solo, args.mute)
    PrintSummary(score)
    base = args.out or os.path.join("out", os.path.splitext(os.path.basename(args.score))[0])
    os.makedirs(os.path.dirname(base) or ".", exist_ok=True)
    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    if "wav" in formats or "mp3" in formats:
        audio = RenderScore(score, args.soundfont, args.sample_rate)
        WriteWav(base + ".wav", audio, args.sample_rate)
        backend = getattr(score, "backend_name", "built-in synths only")
        print(f"wrote {base}.wav ({len(audio) / args.sample_rate:.1f} s, SoundFont player: {backend})")
        if "mp3" in formats:
            WriteMp3(base + ".wav", base + ".mp3")
            print(f"wrote {base}.mp3")
        if "wav" not in formats:
            os.remove(base + ".wav")
    if "mid" in formats:
        WriteMidi(score, base + ".mid")
        print(f"wrote {base}.mid")
    if "png" in formats:
        WritePianoRoll(score, base + ".png")
        print(f"wrote {base}.png")


def CommandSfx(args):
    names = list(SFX_PRESETS) if args.name == "all" else [args.name]
    os.makedirs(args.out_dir, exist_ok=True)
    for name in names:
        audio = RenderSfx(name, SAMPLE_RATE)
        audio = audio / max(np.max(np.abs(audio)), 1e-9) * 0.9
        path = os.path.join(args.out_dir, f"{name}.wav")
        WriteWav(path, np.stack([audio, audio], axis=1))
        print(f"wrote {path}")


def CommandInstruments(args):
    needle = (args.filter or "").lower()
    print("SoundFont instruments (use the name or number in instrument=...):")
    for number, name in enumerate(GM_NAMES):
        if needle in name.lower():
            print(f"  {number:>3}  {name}")
    if not needle:
        print("\nDrum kits (kit=...):", ", ".join(KIT_PRESETS))
        print("Drum names:", ", ".join(DRUM_KEYS))
        print("Built-in synths (instrument=synth:NAME):", ", ".join(SYNTH_NAMES))
        print("Sound effects (instrument=sfx):", ", ".join(SFX_PRESETS))


def CommandDoctor(args):
    from .render import FluidBackend, TinyBackend

    problems = 0
    for module in ("numpy", "scipy", "mido", "matplotlib"):
        try:
            importlib.import_module(module)
            print(f"ok       python package {module}")
        except ImportError:
            print(f"MISSING  python package {module}  (pip install {module})")
            problems += 1
    font = DEFAULT_SOUNDFONT
    if os.path.exists(font):
        print(f"ok       SoundFont {font} ({os.path.getsize(font) / 1e6:.0f} MB)")
    else:
        print(f"MISSING  SoundFont {font}")
        problems += 1
    working = []
    for cls in (FluidBackend, TinyBackend):
        try:
            cls(font, SAMPLE_RATE).Close()
            working.append(cls.name)
            print(f"ok       SoundFont player {cls.name}")
        except Exception as error:
            print(f"absent   SoundFont player {cls.name}: {str(error).splitlines()[0][:90]}")
    if not working:
        print("MISSING  no SoundFont player. Fix: pip install --no-deps tinysoundfont")
        problems += 1
    if shutil.which("ffmpeg"):
        print("ok       ffmpeg (MP3 output)")
    else:
        print("absent   ffmpeg: WAV and MIDI still work, MP3 does not")
    print("Everything needed is present." if not problems else f"{problems} problem(s) found.")
    return 1 if problems else 0


def Main(argv=None):
    parser = argparse.ArgumentParser(prog="musicrender", description="Turn text scores into music and sound effects.")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="parse a score and report problems")
    check.add_argument("score")
    check.set_defaults(func=CommandCheck)

    render = sub.add_parser("render", help="render a score to wav/mp3/mid/png")
    render.add_argument("score")
    render.add_argument("-o", "--out", help="output path without extension (default out/<score name>)")
    render.add_argument("--formats", default="wav,mp3,mid,png")
    render.add_argument("--soundfont", default=None, help=f"path to a .sf2 file (default {DEFAULT_SOUNDFONT})")
    render.add_argument("--solo", help="comma-separated track names to keep")
    render.add_argument("--mute", help="comma-separated track names to leave out")
    render.add_argument("--sample-rate", type=int, default=SAMPLE_RATE)
    render.set_defaults(func=CommandRender)

    sfx = sub.add_parser("sfx", help="render a built-in sound effect (or 'all')")
    sfx.add_argument("name", help=f"one of: all, {', '.join(SFX_PRESETS)}")
    sfx.add_argument("-d", "--out-dir", default="out/sfx")
    sfx.set_defaults(func=CommandSfx)

    instruments = sub.add_parser("instruments", help="list instruments, drums, synths and effects")
    instruments.add_argument("filter", nargs="?")
    instruments.set_defaults(func=CommandInstruments)

    doctor = sub.add_parser("doctor", help="check that everything needed is installed")
    doctor.set_defaults(func=CommandDoctor)

    args = parser.parse_args(argv)
    try:
        return args.func(args) or 0
    except (ScoreError, ValueError, FileNotFoundError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(Main())
