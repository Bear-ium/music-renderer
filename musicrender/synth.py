import numpy as np
from scipy import signal

SAMPLE_RATE = 44100

SYNTH_DEFAULTS = {
    "sine": dict(attack=0.01, decay=0.1, sustain=0.8, release=0.15),
    "square": dict(attack=0.005, decay=0.1, sustain=0.6, release=0.08, duty=0.5),
    "pulse": dict(attack=0.005, decay=0.1, sustain=0.6, release=0.08, duty=0.25),
    "saw": dict(attack=0.01, decay=0.15, sustain=0.6, release=0.12),
    "triangle": dict(attack=0.008, decay=0.1, sustain=0.8, release=0.12),
    "pluck": dict(attack=0.002, decay=0.1, sustain=1.0, release=0.12),
    "fm": dict(attack=0.005, decay=0.2, sustain=0.7, release=0.3, ratio=2.0, index=3.0),
    "noise": dict(attack=0.002, decay=0.05, sustain=0.5, release=0.05),
}

OVERSAMPLE = 2


def MidiToFreq(midi_note):
    return 440.0 * 2.0 ** ((midi_note - 69) / 12.0)


def Envelope(n_total, n_gate, sr, attack, decay, sustain, release):
    t = np.arange(n_total) / sr
    gate_t = n_gate / sr
    attack = max(attack, 0.003)
    decay = max(decay, 1e-4)
    rise = np.interp(t, [0.0, attack, attack + decay], [0.0, 1.0, sustain])
    level_at_gate = float(np.interp(gate_t, [0.0, attack, attack + decay], [0.0, 1.0, sustain]))
    fall = np.clip(1.0 - (t - gate_t) / max(release, 1e-4), 0.0, 1.0) ** 2
    return np.where(t < gate_t, rise, level_at_gate * fall)


def Oscillator(kind, freq, n, sr, duty=0.5, vibrato_cents=0.0, vibrato_rate=5.5):
    sr_hi = sr * OVERSAMPLE
    n_hi = n * OVERSAMPLE
    t_hi = np.arange(n_hi) / sr_hi
    inst_freq = np.full(n_hi, freq)
    if vibrato_cents:
        depth = 2.0 ** (vibrato_cents / 1200.0) - 1.0
        fade = np.clip(t_hi / 0.25, 0.0, 1.0)
        inst_freq = inst_freq * (1.0 + depth * fade * np.sin(2 * np.pi * vibrato_rate * t_hi))
    phase = np.cumsum(inst_freq) / sr_hi
    frac = phase % 1.0
    if kind == "sine":
        wave = np.sin(2 * np.pi * phase)
    elif kind in ("square", "pulse"):
        wave = np.where(frac < duty, 1.0, -1.0) * 0.7
    elif kind == "saw":
        wave = (2.0 * frac - 1.0) * 0.8
    elif kind == "triangle":
        wave = 4.0 * np.abs(frac - 0.5) - 1.0
    else:
        raise ValueError(f"unknown oscillator '{kind}'")
    return signal.resample_poly(wave, 1, OVERSAMPLE)[:n]


def PluckVoice(freq, n, sr, brightness=1.0):
    t = np.arange(n) / sr
    out = np.zeros(n)
    harmonic_count = int(min(40, (0.45 * sr) // freq))
    for k in range(1, harmonic_count + 1):
        decay_rate = (1.4 + 0.9 * k * brightness) * (1.0 + 0.0008 * freq)
        out += (1.0 / k) * np.exp(-t * decay_rate) * np.sin(2 * np.pi * k * freq * t)
    return out * 0.9


def FmVoice(freq, n, sr, ratio=2.0, index=3.0):
    t = np.arange(n) / sr
    index_env = index * np.exp(-t * 3.5) + 0.2
    modulator = np.sin(2 * np.pi * freq * ratio * t)
    return np.sin(2 * np.pi * freq * t + index_env * modulator) * 0.9


def NoiseVoice(freq, n, sr, rng):
    white = rng.uniform(-1, 1, n)
    cutoff = float(np.clip(freq * 4, 200, 0.45 * sr))
    sos = signal.butter(2, cutoff / (sr / 2), output="sos")
    return signal.sosfilt(sos, white)


def RenderNote(kind, midi_note, gate_seconds, vel, sr, params, rng):
    settings = dict(SYNTH_DEFAULTS[kind])
    settings.update(params)
    freq = MidiToFreq(midi_note)
    release = settings["release"]
    n_gate = max(int(gate_seconds * sr), 1)
    n_total = n_gate + int(release * sr)
    if kind == "pluck":
        raw = PluckVoice(freq, n_total, sr, settings.get("brightness", 1.0))
    elif kind == "fm":
        raw = FmVoice(freq, n_total, sr, settings["ratio"], settings["index"])
    elif kind == "noise":
        raw = NoiseVoice(freq, n_total, sr, rng)
    else:
        vib = settings.get("vibrato", 0.0)
        raw = Oscillator(kind, freq, n_total, sr, settings.get("duty", 0.5), vib)
        detune = settings.get("detune", 0.0)
        if detune:
            up = Oscillator(kind, freq * 2 ** (detune / 1200.0), n_total, sr, settings.get("duty", 0.5), vib)
            down = Oscillator(kind, freq * 2 ** (-detune / 1200.0), n_total, sr, settings.get("duty", 0.5), vib)
            raw = (raw + up + down) / 2.0
    env = Envelope(n_total, n_gate, sr, settings["attack"], settings["decay"], settings["sustain"], release)
    amp = (vel / 127.0) ** 1.3 * 0.35
    return raw * env * amp


def SweepFreq(f_start, f_end, n, curve="exp"):
    x = np.linspace(0.0, 1.0, n)
    if curve == "exp":
        return f_start * (f_end / f_start) ** x
    return f_start + (f_end - f_start) * x


def SweepOsc(kind, freqs, sr, duty=0.5):
    phase = np.cumsum(freqs) / sr
    frac = phase % 1.0
    if kind == "sine":
        return np.sin(2 * np.pi * phase)
    if kind == "square":
        return np.where(frac < duty, 1.0, -1.0) * 0.7
    if kind == "saw":
        return (2.0 * frac - 1.0) * 0.8
    return 4.0 * np.abs(frac - 0.5) - 1.0


def Decay(n, rate, sr):
    return np.exp(-np.arange(n) / sr * rate)


def Tone(kind, midi_note, seconds, sr, decay_rate=6.0, duty=0.5):
    n = int(seconds * sr)
    freqs = np.full(n, MidiToFreq(midi_note))
    ramp = np.clip(np.arange(n) / (0.003 * sr), 0, 1)
    return SweepOsc(kind, freqs, sr, duty) * Decay(n, decay_rate, sr) * ramp


def Concat(parts):
    return np.concatenate(parts) if parts else np.zeros(1)


def SfxCoin(sr, rng):
    return Concat([Tone("square", 83, 0.07, sr, 4.0, 0.5), Tone("square", 88, 0.4, sr, 7.0, 0.5)]) * 0.6


def SfxLaser(sr, rng):
    n = int(0.3 * sr)
    wave = SweepOsc("saw", SweepFreq(2400, 180, n), sr) * 0.7 + SweepOsc("square", SweepFreq(1200, 90, n), sr, 0.25) * 0.3
    return wave * Decay(n, 5.0, sr) * 0.6


def SfxJump(sr, rng):
    n = int(0.22 * sr)
    wave = SweepOsc("square", SweepFreq(220, 700, n, "lin"), sr, 0.5)
    return wave * np.linspace(1, 0, n) ** 1.5 * 0.5


def SfxPowerup(sr, rng):
    notes = [72, 76, 79, 84, 88, 91]
    parts = [Tone("square", note, 0.07, sr, 3.0, 0.5) for note in notes]
    parts.append(Tone("square", 96, 0.35, sr, 6.0, 0.5))
    return Concat(parts) * 0.5


def SfxExplosion(sr, rng):
    n = int(1.6 * sr)
    noise = rng.uniform(-1, 1, n)
    low = signal.sosfilt(signal.butter(3, 500 / (sr / 2), output="sos"), noise)
    high = signal.sosfilt(signal.butter(3, 3500 / (sr / 2), output="sos"), noise)
    thump = SweepOsc("sine", SweepFreq(90, 28, n), sr) * Decay(n, 3.0, sr)
    body = low * Decay(n, 2.6, sr) * 2.0 + high * Decay(n, 9.0, sr) * 0.7 + thump * 1.2
    return np.tanh(body) * 0.8


def SfxHit(sr, rng):
    n = int(0.18 * sr)
    noise = signal.sosfilt(signal.butter(2, 2500 / (sr / 2), output="sos"), rng.uniform(-1, 1, n))
    thump = SweepOsc("sine", SweepFreq(180, 55, n), sr)
    return np.tanh((noise * Decay(n, 30.0, sr) + thump * Decay(n, 14.0, sr)) * 1.4) * 0.8


def SfxWhoosh(sr, rng):
    n = int(1.0 * sr)
    noise = rng.uniform(-1, 1, n)
    centres = np.geomspace(250, 5000, 7)
    x = np.linspace(0, 1, n)
    path = 250 * (20.0 ** np.sin(np.pi * x))
    out = np.zeros(n)
    for centre in centres:
        sos = signal.butter(2, [centre / 1.5 / (sr / 2), min(centre * 1.5 / (sr / 2), 0.99)], btype="band", output="sos")
        band = signal.sosfilt(sos, noise)
        weight = np.exp(-((np.log(path) - np.log(centre)) / 0.5) ** 2)
        out += band * weight
    return out * np.sin(np.pi * x) ** 2 * 1.6


def SfxBlip(sr, rng):
    return Tone("sine", 81, 0.08, sr, 20.0) * 0.7


def SfxClick(sr, rng):
    n = int(0.02 * sr)
    noise = signal.sosfilt(signal.butter(2, 2000 / (sr / 2), btype="high", output="sos"), rng.uniform(-1, 1, n))
    return noise * Decay(n, 200.0, sr) * 0.8


def SfxError(sr, rng):
    return Concat([Tone("saw", 57, 0.14, sr, 4.0), Tone("saw", 52, 0.28, sr, 5.0)]) * 0.6


def SfxMagic(sr, rng):
    notes = [76, 79, 83, 88, 91, 95]
    total = int(1.6 * sr)
    out = np.zeros(total)
    for i, note in enumerate(notes):
        start = int(i * 0.09 * sr)
        t = np.arange(total - start) / sr
        freq = MidiToFreq(note)
        bell = np.sin(2 * np.pi * freq * t + 2.0 * np.exp(-t * 6) * np.sin(2 * np.pi * freq * 3.5 * t))
        out[start:] += bell * np.exp(-t * 3.0) * 0.25
    return out


def SfxAlarm(sr, rng):
    return Concat([Tone("square", 81, 0.18, sr, 1.0), Tone("square", 76, 0.18, sr, 1.0)] * 3) * 0.4


def SfxSparkle(sr, rng):
    total = int(1.4 * sr)
    out = np.zeros(total)
    for _ in range(14):
        start = int(rng.uniform(0, 0.8) * sr)
        freq = MidiToFreq(rng.integers(88, 104))
        n = total - start
        t = np.arange(n) / sr
        out[start:] += np.sin(2 * np.pi * freq * t) * np.exp(-t * rng.uniform(8, 16)) * 0.16
    return out


SFX_PRESETS = {
    "coin": SfxCoin, "laser": SfxLaser, "jump": SfxJump, "powerup": SfxPowerup,
    "explosion": SfxExplosion, "hit": SfxHit, "whoosh": SfxWhoosh, "blip": SfxBlip,
    "click": SfxClick, "error": SfxError, "magic": SfxMagic, "alarm": SfxAlarm,
    "sparkle": SfxSparkle,
}


def RenderSfx(name, sr=SAMPLE_RATE, seed=7):
    if name not in SFX_PRESETS:
        raise ValueError(f"unknown sound effect '{name}'. Choose from: {', '.join(SFX_PRESETS)}")
    rng = np.random.default_rng(seed)
    wave = SFX_PRESETS[name](sr, rng)
    fade = min(int(0.005 * sr), len(wave) // 4)
    if fade:
        wave[-fade:] *= np.linspace(1, 0, fade)
    return wave


def ReverbImpulse(sr, seconds=2.2, damping_hz=5000.0, seed=11):
    rng = np.random.default_rng(seed)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    sos = signal.butter(2, damping_hz / (sr / 2), output="sos")
    channels = []
    for _ in range(2):
        noise = signal.sosfilt(sos, rng.standard_normal(n))
        env = np.exp(-t * 6.9 / seconds * 1.6) * np.clip(t / 0.012, 0, 1)
        channels.append(noise * env)
    ir = np.stack(channels, axis=1)
    return ir / np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True) + 1e-9)


def ApplyReverb(stereo, sr, wet_gain):
    if wet_gain <= 0 or not np.any(stereo):
        return np.zeros_like(stereo)
    ir = ReverbImpulse(sr)
    left = signal.fftconvolve(stereo[:, 0], ir[:, 0])[: len(stereo)]
    right = signal.fftconvolve(stereo[:, 1], ir[:, 1])[: len(stereo)]
    return np.stack([left, right], axis=1) * wet_gain * 0.5
