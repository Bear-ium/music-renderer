import os
import subprocess
import wave

import numpy as np

from .synth import SAMPLE_RATE, ApplyReverb, RenderNote, RenderSfx

DEFAULT_SOUNDFONT = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "soundfonts", "GeneralUser-GS.sf2"
)
DRUM_CHANNEL = 9
TAIL_SECONDS = 3.0


class TempoMap:
    def __init__(self, points):
        self.beats = np.array([beat for beat, _ in points], dtype=float)
        self.bpms = np.array([bpm for _, bpm in points], dtype=float)
        seconds = [0.0]
        for i in range(1, len(points)):
            seconds.append(seconds[-1] + (self.beats[i] - self.beats[i - 1]) * 60.0 / self.bpms[i - 1])
        self.seconds = np.array(seconds)

    def ToSeconds(self, beat):
        index = int(np.searchsorted(self.beats, beat, side="right")) - 1
        return float(self.seconds[index] + (beat - self.beats[index]) * 60.0 / self.bpms[index])


def CollectEvents(score, tempo_map):
    rng = np.random.default_rng(score.seed)
    jitter = score.humanize
    events = {}
    for name, track in score.tracks.items():
        rows = []
        for note in track.notes:
            start = tempo_map.ToSeconds(note.start)
            end = tempo_map.ToSeconds(note.start + note.length * note.gate)
            vel = note.vel
            if jitter > 0 and track.kind != "sfx":
                start = max(0.0, start + rng.normal(0, jitter))
                vel = int(np.clip(vel + rng.normal(0, jitter * 400), 1, 127))
            end = max(end, start + 0.02)
            rows.append((start, end, note.pitch, vel))
        events[name] = rows
    return events


def AssignChannels(score):
    next_channel = 0
    drum_seen = None
    for track in score.tracks.values():
        if track.kind == "drums":
            track.channel = DRUM_CHANNEL
            if drum_seen is None:
                drum_seen = track
            elif drum_seen.kit != track.kit:
                score.warnings.append(f"drum tracks '{drum_seen.name}' and '{track.name}' share one kit; using kit {drum_seen.kit}")
        elif track.kind == "gm":
            if next_channel == DRUM_CHANNEL:
                next_channel += 1
            if next_channel > 15:
                raise ValueError("too many instrument tracks: at most 15 SoundFont instrument tracks are supported")
            track.channel = next_channel
            next_channel += 1


class FluidBackend:
    name = "fluidsynth"
    has_effects = True

    def __init__(self, path, sr):
        import fluidsynth

        self.synth = fluidsynth.Synth(gain=0.4, samplerate=float(sr))
        self.sf_id = self.synth.sfload(path)
        if self.sf_id < 0:
            raise RuntimeError(f"could not load SoundFont {path}")
        self.synth.set_reverb(roomsize=0.7, damping=0.4, width=0.9, level=0.9)
        self.synth.set_chorus(nr=3, level=1.5, speed=0.3, depth=4.0, type=0)

    def Program(self, channel, bank, preset, drums):
        self.synth.program_select(channel, self.sf_id, bank, preset)

    def Control(self, channel, controller, value):
        self.synth.cc(channel, controller, value)

    def NoteOn(self, channel, key, vel):
        self.synth.noteon(channel, key, vel)

    def NoteOff(self, channel, key):
        self.synth.noteoff(channel, key)

    def Samples(self, count):
        return self.synth.get_samples(count).reshape(-1, 2).astype(np.float64) / 32768.0

    def Close(self):
        self.synth.delete()


class TinyBackend:
    name = "tinysoundfont"
    has_effects = False

    def __init__(self, path, sr):
        import tinysoundfont

        self.synth = tinysoundfont.Synth(gain=-4, samplerate=sr)
        self.sf_id = self.synth.sfload(path)

    def Program(self, channel, bank, preset, drums):
        self.synth.program_select(channel, self.sf_id, bank, preset, drums)

    def Control(self, channel, controller, value):
        if controller in (7, 10):
            self.synth.control_change(channel, controller, value)

    def NoteOn(self, channel, key, vel):
        self.synth.noteon(channel, key, vel)

    def NoteOff(self, channel, key):
        self.synth.noteoff(channel, key)

    def Samples(self, count):
        return np.frombuffer(self.synth.generate(count), dtype=np.float32).reshape(-1, 2).astype(np.float64)

    def Close(self):
        pass


def OpenBackend(path, sr):
    wanted = os.environ.get("MUSICRENDER_BACKEND", "").lower()
    errors = []
    for cls in (FluidBackend, TinyBackend):
        if wanted and cls.name != wanted:
            continue
        try:
            return cls(path, sr)
        except Exception as error:
            errors.append(f"{cls.name}: {error}")
    raise RuntimeError(
        "no SoundFont player available. Run 'pip install pyfluidsynth' (needs the FluidSynth library) "
        "or 'pip install tinysoundfont --no-deps'. Details: " + "; ".join(errors)
    )


def RenderSoundFont(score, events, soundfont_path, sr, total_seconds):
    gm_tracks = [t for t in score.tracks.values() if t.kind in ("gm", "drums")]
    total = int(total_seconds * sr)
    if not gm_tracks:
        return np.zeros((total, 2))
    if not os.path.exists(soundfont_path):
        raise FileNotFoundError(f"SoundFont not found: {soundfont_path}")
    backend = OpenBackend(soundfont_path, sr)
    score.backend_name = backend.name

    queue = []
    configured_drums = False
    for track in gm_tracks:
        channel = track.channel
        is_drums = track.kind == "drums"
        if not (is_drums and configured_drums):
            if is_drums:
                backend.Program(channel, 128, track.kit, True)
                configured_drums = True
            else:
                backend.Program(channel, track.bank, track.program, False)
            backend.Control(channel, 7, track.vol)
            backend.Control(channel, 10, int(round((track.pan + 1) * 63.5)))
            backend.Control(channel, 91, int(track.reverb * 127))
            backend.Control(channel, 93, int(track.chorus * 127))
        for start, end, pitch, vel in events[track.name]:
            queue.append((int(start * sr), 1, channel, int(pitch), vel))
            queue.append((int(end * sr), 0, channel, int(pitch), 0))
    queue.sort()

    chunks = []
    position = 0
    for sample, order, channel, key, vel in queue:
        sample = min(sample, total)
        if sample > position:
            chunks.append(backend.Samples(sample - position))
            position = sample
        if order == 1:
            backend.NoteOn(channel, key, vel)
        else:
            backend.NoteOff(channel, key)
    if total > position:
        chunks.append(backend.Samples(total - position))
    backend.Close()
    audio = np.concatenate(chunks) if chunks else np.zeros((total, 2))
    if not backend.has_effects:
        send = float(np.mean([t.reverb for t in gm_tracks]))
        audio = audio + ApplyReverb(audio, sr, send * 1.6)
    return audio


def PanGains(pan):
    angle = (pan + 1.0) * np.pi / 4.0
    return np.cos(angle), np.sin(angle)


def RenderBuiltIn(score, events, sr, total_seconds):
    total = int(total_seconds * sr)
    dry = np.zeros((total, 2))
    wet = np.zeros((total, 2))
    rng = np.random.default_rng(score.seed + 100)
    for track in score.tracks.values():
        if track.kind not in ("synth", "sfx"):
            continue
        left_gain, right_gain = PanGains(track.pan)
        level = track.vol / 100.0
        for start, end, pitch, vel in events[track.name]:
            if track.kind == "sfx":
                mono = RenderSfx(pitch, sr) * (vel / 100.0)
            else:
                mono = RenderNote(track.synth, pitch, end - start, vel, sr, track.params, rng)
            begin = int(start * sr)
            if begin >= total:
                continue
            piece = mono[: total - begin] * level
            span = slice(begin, begin + len(piece))
            dry[span, 0] += piece * left_gain
            dry[span, 1] += piece * right_gain
            if track.reverb > 0:
                wet[span, 0] += piece * left_gain * track.reverb
                wet[span, 1] += piece * right_gain * track.reverb
    return dry + ApplyReverb(wet, sr, 1.0)


def TrimAndNormalise(audio, sr, peak=0.9):
    level = np.max(np.abs(audio))
    if level > 0:
        audio = audio * (peak / level)
    active = np.where(np.max(np.abs(audio), axis=1) > 1e-3)[0]
    if len(active):
        audio = audio[: min(len(audio), active[-1] + int(0.3 * sr))]
    fade = min(int(0.25 * sr), len(audio))
    audio[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return audio


def RenderScore(score, soundfont_path=None, sr=SAMPLE_RATE):
    from .score import Score

    soundfont_path = soundfont_path or score.soundfont or DEFAULT_SOUNDFONT
    AssignChannels(score)
    tempo_map = TempoMap(score.TempoPoints())
    events = CollectEvents(score, tempo_map)
    last_end = max((row[1] for rows in events.values() for row in rows), default=1.0)
    total_seconds = last_end + TAIL_SECONDS
    sound_font_audio = RenderSoundFont(score, events, soundfont_path, sr, total_seconds)
    built_in_audio = RenderBuiltIn(score, events, sr, total_seconds)
    length = min(len(sound_font_audio), len(built_in_audio))
    mix = sound_font_audio[:length] + built_in_audio[:length]
    return TrimAndNormalise(mix, sr)


def WriteWav(path, audio, sr=SAMPLE_RATE):
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(sr)
        handle.writeframes(pcm.tobytes())


def WriteMp3(wav_path, mp3_path):
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path, "-codec:a", "libmp3lame", "-q:a", "2", mp3_path],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr.strip()}")
