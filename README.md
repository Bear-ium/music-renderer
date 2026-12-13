# Music Render music

A Claude skill, and also a stand-alone command-line tool, that turns text scores into music and sound effects.

- Real instrument sounds from the free GeneralUser GS SoundFont (downloaded by `scripts/setup.sh`)
- Built-in synths and sound-effect presets
- Output: WAV, MP3, MIDI and a piano-roll picture

`SKILL.md` is what Claude reads. This file is for people.

## Use as a Claude skill

Upload or install this folder as a skill (the folder name and the `name:` in `SKILL.md` are both `music-render`). Then ask Claude for music, for example "write a calm piano and strings piece at 80 bpm" or "make a set of retro game sound effects". Claude writes a score, renders it and sends you the files.

## Use on your own computer

```bash
pip install -r requirements.txt
pip install --no-deps tinysoundfont      # easiest SoundFont player, no system library needed
bash scripts/setup.sh                      # or run this to do all of the above and fetch the SoundFont
python -m musicrender doctor               # shows what is installed
python -m musicrender render scores/starlight_drift.sheet
```

`pyfluidsynth` in `requirements.txt` is an alternative SoundFont player that needs the FluidSynth library (`brew install fluid-synth`, `sudo apt install libfluidsynth3`, or `winget install FluidSynth.FluidSynth`). It adds built-in reverb and chorus. If it cannot load, Music Render falls back to tinysoundfont automatically. MP3 output needs `ffmpeg`.

More commands:

```bash
python -m musicrender check scores/starlight_drift.sheet
python -m musicrender render scores/starlight_drift.sheet --solo piano,bass
python -m musicrender sfx all
python -m musicrender instruments strings
```

The score format is documented in `reference/score-format.md`.

## Layout

| Path | Contents |
|------|----------|
| `SKILL.md` | Instructions for Claude |
| `reference/score-format.md` | Full score format |
| `musicrender/` | The Python package (parser, synths, renderer, exporters) |
| `soundfonts/` | Licence for GeneralUser GS; `setup.sh` downloads the 32 MB `.sf2` here |
| `scores/` | Two example scores |
| `scripts/setup.sh` | Installs dependencies and runs the doctor check |

## Licence notes

GeneralUser GS is free for private and commercial music (see `soundfonts/GeneralUser-GS-LICENSE.txt`). Its author notes that the origin of some samples cannot be fully verified, which matters mainly if you ship it inside a commercial software product. Add your own licence for the code before publishing the repository.
