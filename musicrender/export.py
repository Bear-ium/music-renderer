import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import mido

from .gm import DRUM_KEYS, SYNTH_MIDI_PROGRAM
from .render import DRUM_CHANNEL, AssignChannels

TICKS_PER_BEAT = 480


def WriteMidi(score, path):
    AssignChannels(score)
    midi = mido.MidiFile(type=1, ticks_per_beat=TICKS_PER_BEAT)
    meta = mido.MidiTrack()
    midi.tracks.append(meta)
    meta.append(mido.MetaMessage("track_name", name=score.title, time=0))
    numerator, denominator = score.time_signature
    meta.append(mido.MetaMessage("time_signature", numerator=numerator, denominator=denominator, time=0))
    last_tick = 0
    for beat, bpm in score.TempoPoints():
        tick = int(round(beat * TICKS_PER_BEAT))
        meta.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=tick - last_tick))
        last_tick = tick

    spare_channels = [c for c in range(16) if c != DRUM_CHANNEL]
    spare_index = 0
    for track in score.tracks.values():
        if track.kind == "sfx":
            continue
        if track.kind == "gm":
            channel, program = track.channel, track.program
        elif track.kind == "drums":
            channel, program = DRUM_CHANNEL, 0
        else:
            channel = spare_channels[(len(spare_channels) - 1 - spare_index) % len(spare_channels)]
            spare_index += 1
            program = SYNTH_MIDI_PROGRAM.get(track.synth, 80)
        midi_track = mido.MidiTrack()
        midi.tracks.append(midi_track)
        midi_track.append(mido.MetaMessage("track_name", name=track.name, time=0))
        if track.kind != "drums":
            midi_track.append(mido.Message("program_change", channel=channel, program=program, time=0))
        midi_track.append(mido.Message("control_change", channel=channel, control=7, value=track.vol, time=0))
        midi_track.append(mido.Message("control_change", channel=channel, control=10, value=int(round((track.pan + 1) * 63.5)), time=0))
        rows = []
        for note in track.notes:
            on_tick = int(round(note.start * TICKS_PER_BEAT))
            off_tick = max(on_tick + 1, int(round((note.start + note.length * note.gate) * TICKS_PER_BEAT)))
            rows.append((on_tick, 1, int(note.pitch), note.vel))
            rows.append((off_tick, 0, int(note.pitch), 0))
        rows.sort()
        previous = 0
        for tick, order, key, vel in rows:
            kind = "note_on" if order else "note_off"
            midi_track.append(mido.Message(kind, channel=channel, note=key, velocity=vel, time=tick - previous))
            previous = tick
    midi.save(path)


def WritePianoRoll(score, path):
    melodic = [t for t in score.tracks.values() if t.kind in ("gm", "synth")]
    drums = [t for t in score.tracks.values() if t.kind == "drums"]
    palette = plt.get_cmap("tab10")
    total_beats = score.TotalBeats()
    figure, axes = plt.subplots(
        2 if drums else 1, 1, figsize=(14, 7 if drums else 5),
        gridspec_kw={"height_ratios": [3, 1]} if drums else None, sharex=True, squeeze=False,
    )
    top = axes[0][0]
    handles = []
    for index, track in enumerate(melodic):
        colour = palette(index % 10)
        handles.append(Patch(color=colour, label=f"{track.name} ({track.label})"))
        for note in track.notes:
            top.barh(note.pitch, note.length * note.gate, left=note.start, height=0.8, color=colour, alpha=0.85, linewidth=0)
    top.set_ylabel("MIDI pitch")
    top.set_title(score.title)
    top.legend(handles=handles, loc="upper left", fontsize=8, ncol=4)
    bar = score.beats_per_bar
    for position in range(0, int(total_beats // bar) + 1):
        for axis in axes[:, 0]:
            axis.axvline(position * bar, color="grey", alpha=0.25, linewidth=0.6)
    if drums:
        lower = axes[1][0]
        lanes = {}
        for track in drums:
            for note in track.notes:
                lanes.setdefault(note.pitch, []).append(note.start)
        names = {value: key for key, value in reversed(list(DRUM_KEYS.items()))}
        for lane, (key, starts) in enumerate(sorted(lanes.items())):
            lower.scatter(starts, [lane] * len(starts), marker="|", s=80, color="black")
        lower.set_yticks(range(len(lanes)))
        lower.set_yticklabels([names.get(key, str(key)) for key, _ in sorted(lanes.items())], fontsize=7)
        lower.set_ylabel("Drums")
    axes[-1][0].set_xlabel(f"Beats ({score.time_signature[0]}/{score.time_signature[1]}, bars every {bar:g} beats)")
    axes[-1][0].set_xlim(0, total_beats)
    figure.tight_layout()
    figure.savefig(path, dpi=110)
    plt.close(figure)
