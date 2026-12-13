---
name: music-render
description: Compose and render music and sound effects from text scores, using a free SoundFont, built-in synths and effect presets. Use when asked to make music, a melody, a soundtrack, chiptune or game sound effects as MP3, WAV or MIDI.
---

# Music Render music

Music Render turns a text score (a `.sheet` file) into audio. Claude writes the score, the tool renders it. Sounds come from a bundled free SoundFont (GeneralUser GS: 261 instruments, 13 drum kits), built-in synths (sine, square, pulse, saw, triangle, pluck, fm, noise) and built-in sound effects (coin, laser, jump, powerup, explosion, hit, whoosh, blip, click, error, magic, alarm, sparkle).

Claude cannot hear audio. Never claim it sounds good; say what was written and checked, and invite the user to listen and ask for changes.

All commands run from the folder that contains this SKILL.md (call it the skill folder). Write outputs to the working directory with `-o`, not into the skill folder.

## Workflow

1. **Set up once per session.** Run `bash scripts/setup.sh`. It installs the Python packages, downloads the SoundFont (about 32 MB, first run only, needs git and internet access) and prints a `doctor` report. At least one SoundFont player must be listed as `ok`. MP3 needs ffmpeg; without it deliver WAV and say so.
2. **Decide the brief.** Mood, tempo, length, instruments, key. If the request is vague, pick sensible defaults and state them; do not interrogate the user for a short piece.
3. **Write the score** to a `.sheet` file in the working directory. Format summary below, full detail in `reference/score-format.md`. Read that file before writing anything unusual (tempo changes, slash chords, ties).
4. **Check it.** `python3 -m musicrender check my.sheet`. Fix every warning: they mean a bar has the wrong number of beats or a track ends early, and the song will drift out of sync.
5. **Render.** `python3 -m musicrender render my.sheet -o /path/to/workdir/name` writes `name.wav`, `name.mp3`, `name.mid` and `name.png` (piano roll). Use `--formats mp3,mid` to limit output, `--solo track1,track2` or `--mute drums` to isolate parts.
6. **Verify.** Open the PNG with the Read tool and confirm the structure matches the plan (sections line up, drums enter where intended). If one part seems wrong, render it with `--solo`.
7. **Deliver** with SendUserFile: the MP3 (or WAV if no ffmpeg), the MIDI, and the piano-roll PNG. Offer the `.sheet` file too, since it is the editable "sheet music". Add one line on what was made, then stop; do not recap the steps.

## Score format cheat sheet

```
title Night Drive
tempo 96
time 4/4
reverb 0.3
humanize 0.006

track piano instrument=piano vol=100 pan=-0.2 reverb=0.4
!mp
{Am7}/1 | {Fmaj7}/1 | C4/8 E4 G4 C5 G4 E4 C4 E4 |

track drums instrument=drums kit=standard vol=80
x4( [kick hat]/8 hat [snare hat] hat | )
```

- Tracks: `instrument=` takes a SoundFont name or number (`piano`, `violin`, `"String Ensemble 1"`, `40`), `drums` (with `kit=standard|room|power|electronic|808|jazz|brush|orchestra`), `synth:square` (and the other synths), or `sfx`. List everything with `python3 -m musicrender instruments [filter]`.
- Notes: `C4/4` (octave 4, quarter), `F#3/8.` (dotted), `E4/8t` (triplet), `r/4` rest. A note with no `/dur` reuses the previous duration; no octave reuses the previous octave. Durations are 1 2 4 8 16 32 64.
- Chords: `[C4 E4 G4]/2` exact notes, `{Am7}/1` by name, `{Dm7@3}` sets the octave, `{C/E}` slash bass.
- Marks: `~` tie, `'` staccato, `_` legato, `^` accent. `|` barline (checked). `!pp !p !mp !mf !f !ff` or `!v90` dynamics. `x4( ... )` repeats, nestable. `@tempo=80` changes tempo.
- Drums: names such as `kick snare rim clap hat openhat tomlow tommid tomhigh crash ride cowbell shaker`; hit several at once with `[kick hat]/8`.
- Writing `track NAME` again later, without `instrument=`, continues that track, so a song can be written section by section.
- Comments start with `#` at the beginning of a line or after a space (a `#` inside `F#4` is a sharp).

## Composing well

- Plan before writing: key, chord progression (4 or 8 bars), form (for example intro, A, B, outro), tempo. Write the progression first and build melody and bass from its chord tones.
- Every track must have the same total length. Pad with `x8( r/1 )` rests. The checker reports tracks that end at different beats.
- Keep notes inside realistic ranges: flute C4 to C7, violin G3 to E7, cello C2 to A5, bass guitar E1 to G3, piano A0 to C8. Chord names default to octave 3; use `@4` for higher pads.
- Balance with `vol` (0 to 127) and dynamics, not by making everything loud. Typical starting points: melody 90 to 100, bass 90 to 100, pads 70 to 85, drums 75 to 90, arpeggio synths 60 to 75.
- Build over time: thin intro, add layers each section, let the last bar breathe. Use `humanize 0.005` to avoid a mechanical feel; use `0` when exact timing matters.
- Limits: at most 15 SoundFont instrument tracks plus one drum kit, no vocals or lyrics, and the output is a rendered score, not engraved printed sheet music.
- A reverb tail is added after the last note, so the audio runs about 3 seconds past the score.

## Sound effects

- One effect: `python3 -m musicrender sfx coin -d /path/to/outdir` (use `all` for every preset).
- Inside a song: a track with `instrument=sfx` and notes like `coin/4`, `explosion/2`.
- A new effect means a new function in `musicrender/synth.py` that returns a mono numpy array, registered in `SFX_PRESETS`. Keep functions in PascalCase, variables in snake_case, and no decorative comment separators.

## Troubleshooting

- `no SoundFont player available`: run `pip install --no-deps tinysoundfont` (needs no system library). `MUSICRENDER_BACKEND=tinysoundfont` or `=fluidsynth` forces one player.
- `unknown instrument`: the error suggests close names; `python3 -m musicrender instruments` lists all.
- Notes sound wrong or missing: check the octave (middle C is `C4`), that durations add up per bar, and that the track has the right `instrument=`.
- To use another SoundFont: `--soundfont path.sf2` on render, or a `soundfont path.sf2` line in the score.
