import re
import shlex
from dataclasses import dataclass, field

from .gm import (
    GM_NAMES, SYNTH_NAMES, ResolveDrum, ResolveInstrument, ResolveKit,
)
from .synth import SFX_PRESETS

PITCH_CLASS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
NOTE_RE = re.compile(r"^([A-G])(#{0,2}|b{0,2})(-?\d)?$")
SUFFIX_RE = re.compile(r"^(?:/(\d+)(\.{0,2})(t?))?([~'^_]*)$")
TOKEN_RE = re.compile(r"\{[^}]*\}[^\s]*|\[[^\]]*\][^\s]*|[^\s]+")
REPEAT_RE = re.compile(r"x(\d+)\(")
COMMENT_RE = re.compile(r"(^|\s)#.*$")
CHORD_RE = re.compile(r"^([A-G][#b]?)([^@/]*)(?:/([A-G][#b]?))?(?:@(-?\d))?$")

DYNAMICS = {"ppp": 24, "pp": 36, "p": 52, "mp": 68, "mf": 84, "f": 100, "ff": 116, "fff": 126}

CHORD_QUALITIES = {
    "": [0, 4, 7], "maj": [0, 4, 7], "m": [0, 3, 7], "min": [0, 3, 7], "dim": [0, 3, 6],
    "aug": [0, 4, 8], "sus2": [0, 2, 7], "sus4": [0, 5, 7], "5": [0, 7],
    "6": [0, 4, 7, 9], "m6": [0, 3, 7, 9], "7": [0, 4, 7, 10], "maj7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10], "mmaj7": [0, 3, 7, 11], "dim7": [0, 3, 6, 9], "m7b5": [0, 3, 6, 10],
    "9": [0, 4, 7, 10, 14], "maj9": [0, 4, 7, 11, 14], "m9": [0, 3, 7, 10, 14],
    "add9": [0, 4, 7, 14], "7sus4": [0, 5, 7, 10],
}

ATTRIBUTE_TYPES = {
    "vol": int, "pan": float, "reverb": float, "chorus": float, "bank": int,
    "shift": int, "gate": float,
}
SYNTH_PARAMS = {
    "attack", "decay", "sustain", "release", "vibrato", "duty", "detune",
    "ratio", "index", "brightness",
}


HEADER_WORDS = ("title", "tempo", "time", "reverb", "humanize", "soundfont", "seed")


class ScoreError(Exception):
    pass


@dataclass
class Note:
    start: float
    length: float
    pitch: object
    vel: int
    gate: float = 0.92


@dataclass
class Track:
    name: str
    kind: str
    label: str = ""
    program: int = 0
    bank: int = 0
    kit: int = 0
    synth: str = "square"
    vol: int = 100
    pan: float = 0.0
    reverb: float = 0.25
    chorus: float = 0.0
    shift: int = 0
    gate: float = 0.92
    params: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    channel: int = -1
    cursor: float = 0.0
    last_dur: float = 1.0
    last_octave: int = 4
    dynamic: int = 84
    last_bar: float = 0.0
    bar_count: int = 0
    open_ties: dict = field(default_factory=dict)


@dataclass
class Score:
    title: str = "Untitled"
    tempo: float = 100.0
    beats_per_bar: float = 4.0
    time_signature: tuple = (4, 4)
    reverb: float = 0.25
    humanize: float = 0.0
    seed: int = 1
    soundfont: str = ""
    tempo_changes: dict = field(default_factory=dict)
    tracks: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)

    def TotalBeats(self):
        return max((track.cursor for track in self.tracks.values()), default=0.0)

    def TempoPoints(self):
        points = {0.0: self.tempo}
        points.update(self.tempo_changes)
        return sorted(points.items())


def ExpandRepeats(text):
    while True:
        match = REPEAT_RE.search(text)
        if not match:
            return text
        depth = 1
        i = match.end()
        while i < len(text) and depth:
            if text[i] == "(":
                depth += 1
            elif text[i] == ")":
                depth -= 1
            i += 1
        if depth:
            raise ScoreError(f"unclosed repeat starting at '{text[match.start():match.start() + 20]}'")
        body = text[match.end(): i - 1]
        text = text[: match.start()] + (" " + body + " ") * int(match.group(1)) + text[i:]


def ParseNoteName(text, track):
    match = NOTE_RE.match(text)
    if not match:
        raise ScoreError(f"track '{track.name}': '{text}' is not a note (examples: C4, F#3, Bb5)")
    letter, accidental, octave_text = match.groups()
    octave = int(octave_text) if octave_text is not None else track.last_octave
    track.last_octave = octave
    semitone = PITCH_CLASS[letter] + accidental.count("#") - accidental.count("b")
    midi = 12 * (octave + 1) + semitone + track.shift
    if not 0 <= midi <= 127:
        raise ScoreError(f"track '{track.name}': note '{text}' is outside the MIDI range")
    return midi


def ParseChordName(text, track):
    match = CHORD_RE.match(text)
    if not match:
        raise ScoreError(f"track '{track.name}': '{{{text}}}' is not a chord (examples: Am, F#m7, Gsus4, C/E, Dm7@3)")
    root, quality, bass, octave_text = match.groups()
    if quality not in CHORD_QUALITIES:
        raise ScoreError(f"track '{track.name}': unknown chord quality '{quality}'. Choose from: {', '.join(q or 'maj' for q in CHORD_QUALITIES)}")
    octave = int(octave_text) if octave_text is not None else 3
    root_pc = PITCH_CLASS[root[0]] + (1 if root.endswith("#") else -1 if root.endswith("b") else 0)
    base = 12 * (octave + 1) + root_pc + track.shift
    pitches = [base + interval for interval in CHORD_QUALITIES[quality]]
    if bass:
        bass_pc = PITCH_CLASS[bass[0]] + (1 if bass.endswith("#") else -1 if bass.endswith("b") else 0)
        pitches = [p for p in pitches if p % 12 != bass_pc % 12]
        pitches.insert(0, 12 * octave + bass_pc + track.shift)
    for pitch in pitches:
        if not 0 <= pitch <= 127:
            raise ScoreError(f"track '{track.name}': chord '{{{text}}}' is outside the MIDI range")
    return pitches


def ParseVoiceNames(items, track):
    pitches = []
    for item in items:
        if track.kind == "drums":
            try:
                pitches.append(ResolveDrum(item))
            except ValueError as error:
                raise ScoreError(f"track '{track.name}': {error}")
        elif track.kind == "sfx":
            if item not in SFX_PRESETS:
                raise ScoreError(f"track '{track.name}': unknown sound effect '{item}'. Choose from: {', '.join(SFX_PRESETS)}")
            pitches.append(item)
        else:
            pitches.append(ParseNoteName(item, track))
    return pitches


def DurationFromSuffix(suffix, track, token):
    match = SUFFIX_RE.match(suffix)
    if not match:
        raise ScoreError(f"track '{track.name}': cannot read the ending '{suffix}' of '{token}' (use /4, /8., /8t, ~ ' ^ _)")
    denominator, dots, triplet, marks = match.groups()
    if denominator is not None:
        denominator = int(denominator)
        if denominator not in (1, 2, 4, 8, 16, 32, 64):
            raise ScoreError(f"track '{track.name}': duration /{denominator} in '{token}' is not 1, 2, 4, 8, 16, 32 or 64")
        beats = 4.0 / denominator
        if dots:
            beats *= 2.0 - 0.5 ** len(dots)
        if triplet:
            beats *= 2.0 / 3.0
        track.last_dur = beats
    return track.last_dur, marks


def AddNotes(track, pitches, beats, marks, token):
    velocity = track.dynamic + (18 if "^" in marks else 0)
    velocity = max(1, min(127, velocity))
    gate = track.gate
    if "'" in marks:
        gate = 0.45
    elif "_" in marks:
        gate = 1.0
    tie = "~" in marks
    for pitch in pitches:
        open_note = track.open_ties.get(pitch)
        if open_note and abs(open_note.start + open_note.length - track.cursor) < 1e-9:
            open_note.length += beats
            open_note.gate = gate
            note = open_note
        else:
            note = Note(track.cursor, beats, pitch, velocity, gate)
            track.notes.append(note)
        if tie:
            track.open_ties[pitch] = note
        else:
            track.open_ties.pop(pitch, None)
    track.cursor += beats


def CheckBar(score, track):
    elapsed = track.cursor - track.last_bar
    if elapsed > 1e-9:
        bars = elapsed / score.beats_per_bar
        whole = round(bars)
        if whole >= 1 and abs(bars - whole) < 1e-6:
            track.bar_count += whole
        else:
            score.warnings.append(
                f"track '{track.name}': the bar after bar {track.bar_count} has {elapsed:g} beats, expected {score.beats_per_bar:g}"
            )
            track.bar_count += 1
        track.last_bar = track.cursor


def ParseToken(score, track, token):
    if set(token) <= set("|:]") and "|" in token:
        CheckBar(score, track)
        return
    if token.startswith("!"):
        name = token[1:]
        if name in DYNAMICS:
            track.dynamic = DYNAMICS[name]
        elif re.fullmatch(r"v\d+", name) and 1 <= int(name[1:]) <= 127:
            track.dynamic = int(name[1:])
        else:
            raise ScoreError(f"track '{track.name}': unknown dynamic '{token}' (use !pp !p !mp !mf !f !ff or !v90)")
        return
    if token.startswith("@"):
        match = re.fullmatch(r"@tempo=(\d+(?:\.\d+)?)", token)
        if not match:
            raise ScoreError(f"track '{track.name}': unknown marker '{token}' (supported: @tempo=90)")
        score.tempo_changes[round(track.cursor, 6)] = float(match.group(1))
        return
    if token[0] in "{[":
        closer = "}" if token[0] == "{" else "]"
        end = token.index(closer)
        inner, suffix = token[1:end], token[end + 1:]
        if token[0] == "{":
            if track.kind != "gm" and track.kind != "synth":
                raise ScoreError(f"track '{track.name}': chord names like {token} only work on melodic tracks")
            pitches = ParseChordName(inner.strip(), track)
        else:
            pitches = ParseVoiceNames(inner.split(), track)
        beats, marks = DurationFromSuffix(suffix, track, token)
        AddNotes(track, pitches, beats, marks, token)
        return
    match = re.match(r"^([^/~'^_]+)(.*)$", token)
    if not match:
        raise ScoreError(f"track '{track.name}': cannot read '{token}'")
    head, suffix = match.groups()
    beats, marks = DurationFromSuffix(suffix, track, token)
    if head in ("r", "R"):
        track.cursor += beats
        return
    AddNotes(track, ParseVoiceNames([head], track), beats, marks, token)


def ProcessBlock(score, track, text):
    for token in TOKEN_RE.findall(ExpandRepeats(text)):
        ParseToken(score, track, token)


def ConfigureTrack(track, attributes, line_no):
    for key, value in attributes.items():
        if key in ("instrument", "i"):
            continue
        try:
            if key == "kit":
                track.kit = ResolveKit(value)
            elif key in ATTRIBUTE_TYPES:
                setattr(track, key, ATTRIBUTE_TYPES[key](value))
            elif key in SYNTH_PARAMS:
                track.params[key] = float(value)
            else:
                raise ScoreError(f"line {line_no}: unknown track setting '{key}'")
        except ValueError as error:
            raise ScoreError(f"line {line_no}: bad value for '{key}': {error}")
    track.vol = max(0, min(127, track.vol))
    track.pan = max(-1.0, min(1.0, track.pan))
    track.reverb = max(0.0, min(1.0, track.reverb))
    track.chorus = max(0.0, min(1.0, track.chorus))


def MakeTrack(name, attributes, line_no):
    instrument = attributes.get("instrument", attributes.get("i", "piano"))
    lowered = instrument.lower()
    if lowered == "drums":
        track = Track(name, "drums", label="Drums")
    elif lowered == "sfx":
        track = Track(name, "sfx", label="Sound effects")
    elif lowered.startswith("synth:"):
        kind = lowered.split(":", 1)[1]
        if kind not in SYNTH_NAMES:
            raise ScoreError(f"line {line_no}: unknown synth '{kind}'. Choose from: {', '.join(SYNTH_NAMES)}")
        track = Track(name, "synth", label=f"Synth {kind}", synth=kind)
    else:
        try:
            program = ResolveInstrument(instrument)
        except ValueError as error:
            raise ScoreError(f"line {line_no}: {error}")
        track = Track(name, "gm", label=GM_NAMES[program], program=program)
    return track


def ParseScore(text):
    score = Score()
    block_track = None
    block_lines = []
    block_start = 0

    def Flush():
        if block_track is not None and block_lines:
            try:
                ProcessBlock(score, block_track, "\n".join(block_lines))
            except ScoreError as error:
                raise ScoreError(f"{error} (block starting at line {block_start})")

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = COMMENT_RE.sub("", raw).strip()
        if not line:
            continue
        word = line.split(None, 1)[0]
        rest = line[len(word):].strip()
        if word == "track":
            Flush()
            block_lines = []
            block_start = line_no
            try:
                parts = shlex.split(line)
            except ValueError as error:
                raise ScoreError(f"line {line_no}: {error}")
            if len(parts) < 2 or "=" in parts[1]:
                raise ScoreError(f"line {line_no}: write 'track NAME instrument=... vol=...'")
            name = parts[1]
            attributes = {}
            for item in parts[2:]:
                if "=" not in item:
                    raise ScoreError(f"line {line_no}: '{item}' should look like key=value")
                key, value = item.split("=", 1)
                attributes[key] = value
            if name in score.tracks:
                if "instrument" in attributes or "i" in attributes:
                    raise ScoreError(f"line {line_no}: track '{name}' already exists; continue it without 'instrument=' or use a new name")
                block_track = score.tracks[name]
            else:
                block_track = MakeTrack(name, attributes, line_no)
                block_track.reverb = score.reverb
                score.tracks[name] = block_track
            ConfigureTrack(block_track, attributes, line_no)
        elif word in HEADER_WORDS:
            ApplyHeader(score, word, rest, line_no)
        else:
            if block_track is None:
                raise ScoreError(f"line {line_no}: notes must come after a 'track' line")
            block_lines.append(line)
    Flush()
    if not score.tracks:
        raise ScoreError("the score has no tracks")
    ends = {name: track.cursor for name, track in score.tracks.items()}
    longest = max(ends.values())
    for name, end in ends.items():
        if abs(end - longest) > 1e-6:
            score.warnings.append(f"track '{name}' ends at beat {end:g} but the longest track ends at {longest:g}")
    return score


def ApplyHeader(score, word, rest, line_no):
    try:
        if word == "title":
            score.title = rest
        elif word == "tempo":
            score.tempo = float(rest)
            if not 20 <= score.tempo <= 300:
                raise ValueError("tempo must be between 20 and 300")
        elif word == "time":
            numerator, denominator = rest.split("/")
            score.time_signature = (int(numerator), int(denominator))
            score.beats_per_bar = int(numerator) * 4.0 / int(denominator)
        elif word == "reverb":
            score.reverb = max(0.0, min(1.0, float(rest)))
        elif word == "humanize":
            score.humanize = max(0.0, float(rest))
        elif word == "soundfont":
            score.soundfont = rest
        elif word == "seed":
            score.seed = int(rest)
    except ValueError as error:
        raise ScoreError(f"line {line_no}: bad '{word}' value '{rest}': {error}")
