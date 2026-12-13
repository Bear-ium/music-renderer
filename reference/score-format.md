# Music Render score format

A score is a plain text file (`.sheet`). It has a few header lines, then tracks.

## Header lines

| Line | Meaning |
|------|---------|
| `title My Song` | Title, shown on the piano roll |
| `tempo 100` | Beats per minute at the start (20 to 300) |
| `time 4/4` | Time signature, used by the bar checker and the piano roll |
| `reverb 0.3` | Default reverb amount for tracks, 0 to 1 |
| `humanize 0.006` | Random timing (seconds) and loudness wobble. 0 is exact |
| `seed 1` | Seed for the humanize randomness |
| `soundfont path.sf2` | Use another SoundFont |

Header lines go before the first `track` line.

## Tracks

```
track NAME instrument=... vol=100 pan=0 reverb=0.25 chorus=0
```

| Setting | Meaning |
|---------|---------|
| `instrument=` | `piano`, a General MIDI name (`"Electric Bass Finger"`), a number 0 to 127, `drums`, `sfx`, or `synth:KIND` |
| `vol=` | 0 to 127 |
| `pan=` | -1 (left) to 1 (right) |
| `reverb=` `chorus=` | 0 to 1 send levels |
| `bank=` | SoundFont bank for variation sounds (default 0) |
| `kit=` | Drum kit: `standard room power electronic 808 jazz brush orchestra sfx` |
| `shift=` | Transpose melodic notes by semitones |
| `gate=` | Fraction of each note length that sounds (default 0.92) |
| Synth only | `attack decay sustain release` (seconds, sustain 0 to 1), `vibrato` (cents), `duty` (pulse width 0 to 1), `detune` (cents, adds a thicker chorus), `ratio` and `index` (fm), `brightness` (pluck) |

Synth kinds: `sine square pulse saw triangle pluck fm noise`.

Writing `track NAME` again (without `instrument=`) continues that track and may change settings such as `vol`.

## Notes and rests

- Pitch: letter A to G (capital), optional `#` or `b`, optional octave. `C4` is middle C, `A4` is 440 Hz.
- Duration: `/1` whole, `/2` half, `/4` quarter, `/8` eighth, `/16`, `/32`, `/64`. Add `.` for dotted (1.5 times), `..` for double dotted (1.75 times), `t` for a triplet (2/3 of the length), for example `/8.`, `/8t`.
- A token without `/duration` repeats the previous duration on that track. A note without an octave repeats the previous octave on that track.
- Rest: `r/4`.
- Tie: `C4/2~ C4/4` sounds one note of 3 beats. Works for chords too.
- Marks after the duration: `'` staccato (45% of length), `_` legato (100%), `^` accent (louder).

## Chords

- Exact notes: `[C4 E4 G4]/2`.
- By name: `{Am7}/1`. The root sits in octave 3 unless you write `@N`, for example `{Fmaj7@4}`. A slash adds a bass note an octave below: `{C/E}`.
- Qualities: (none) major, `m`, `dim`, `aug`, `sus2`, `sus4`, `5`, `6`, `m6`, `7`, `maj7`, `m7`, `mmaj7`, `dim7`, `m7b5`, `9`, `maj9`, `m9`, `add9`, `7sus4`.

## Drums and effects

- Drum tracks use drum names instead of pitches: `kick kick2 snare snare2 rim clap hat openhat pedalhat tomlow tommid tomhigh crash ride ridebell china splash tambourine cowbell conga bongohigh agogo cabasa maracas shaker guiro claves woodblock triangle`, or a General MIDI drum number such as `n38`.
- Several hits at once: `[kick hat]/8`.
- Sound effect tracks use effect names: `coin laser jump powerup explosion hit whoosh blip click error magic alarm sparkle`. The duration only moves the cursor; the effect plays in full.

## Structure helpers

| Write | Meaning |
|-------|---------|
| `\|` | Barline. The checker warns if a bar does not add up. Several whole bars between barlines are accepted |
| `x4( ... )` | Repeat the contents 4 times. Can be nested |
| `!pp !p !mp !mf !f !ff` | Dynamics (velocity 36, 52, 68, 84, 100, 116) for later notes on the track |
| `!v90` | Exact velocity 1 to 127 |
| `@tempo=80` | Tempo change at this point (any track, takes effect for all) |
| `# comment` | Comment. The `#` must start a line or follow a space |

## Output files

`render` writes `NAME.wav`, `NAME.mp3` (needs ffmpeg), `NAME.mid` (every track except sound effects) and `NAME.png` (piano roll with a drum lane). Synth tracks appear in the MIDI file as a similar General MIDI instrument.
