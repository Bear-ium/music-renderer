import difflib
import re

GM_NAMES = [
    "Acoustic Grand Piano", "Bright Acoustic Piano", "Electric Grand Piano", "Honky-tonk Piano",
    "Electric Piano 1", "Electric Piano 2", "Harpsichord", "Clavinet",
    "Celesta", "Glockenspiel", "Music Box", "Vibraphone",
    "Marimba", "Xylophone", "Tubular Bells", "Dulcimer",
    "Drawbar Organ", "Percussive Organ", "Rock Organ", "Church Organ",
    "Reed Organ", "Accordion", "Harmonica", "Tango Accordion",
    "Acoustic Guitar Nylon", "Acoustic Guitar Steel", "Electric Guitar Jazz", "Electric Guitar Clean",
    "Electric Guitar Muted", "Overdriven Guitar", "Distortion Guitar", "Guitar Harmonics",
    "Acoustic Bass", "Electric Bass Finger", "Electric Bass Pick", "Fretless Bass",
    "Slap Bass 1", "Slap Bass 2", "Synth Bass 1", "Synth Bass 2",
    "Violin", "Viola", "Cello", "Contrabass",
    "Tremolo Strings", "Pizzicato Strings", "Orchestral Harp", "Timpani",
    "String Ensemble 1", "String Ensemble 2", "Synth Strings 1", "Synth Strings 2",
    "Choir Aahs", "Voice Oohs", "Synth Voice", "Orchestra Hit",
    "Trumpet", "Trombone", "Tuba", "Muted Trumpet",
    "French Horn", "Brass Section", "Synth Brass 1", "Synth Brass 2",
    "Soprano Sax", "Alto Sax", "Tenor Sax", "Baritone Sax",
    "Oboe", "English Horn", "Bassoon", "Clarinet",
    "Piccolo", "Flute", "Recorder", "Pan Flute",
    "Blown Bottle", "Shakuhachi", "Whistle", "Ocarina",
    "Lead 1 Square", "Lead 2 Sawtooth", "Lead 3 Calliope", "Lead 4 Chiff",
    "Lead 5 Charang", "Lead 6 Voice", "Lead 7 Fifths", "Lead 8 Bass and Lead",
    "Pad 1 New Age", "Pad 2 Warm", "Pad 3 Polysynth", "Pad 4 Choir",
    "Pad 5 Bowed", "Pad 6 Metallic", "Pad 7 Halo", "Pad 8 Sweep",
    "FX 1 Rain", "FX 2 Soundtrack", "FX 3 Crystal", "FX 4 Atmosphere",
    "FX 5 Brightness", "FX 6 Goblins", "FX 7 Echoes", "FX 8 Sci-fi",
    "Sitar", "Banjo", "Shamisen", "Koto",
    "Kalimba", "Bagpipe", "Fiddle", "Shanai",
    "Tinkle Bell", "Agogo", "Steel Drums", "Woodblock",
    "Taiko Drum", "Melodic Tom", "Synth Drum", "Reverse Cymbal",
    "Guitar Fret Noise", "Breath Noise", "Seashore", "Bird Tweet",
    "Telephone Ring", "Helicopter", "Applause", "Gunshot",
]

ALIASES = {
    "piano": 0, "grandpiano": 0, "epiano": 4, "rhodes": 4, "organ": 16, "guitar": 24,
    "nylon": 24, "steelguitar": 25, "cleanguitar": 27, "eguitar": 27, "bass": 33,
    "fingerbass": 33, "pickbass": 34, "synthbass": 38, "strings": 48, "pizzicato": 45,
    "harp": 46, "choir": 52, "ooh": 53, "brass": 61, "horn": 60, "sax": 65,
    "pad": 89, "warmpad": 89, "lead": 80, "squarelead": 80, "sawlead": 81,
    "bells": 14, "chimes": 14, "musicbox": 10, "bell": 112, "steeldrum": 114,
    "whistling": 78, "banjo": 105,
}

DRUM_KEYS = {
    "kick": 36, "kick2": 35, "snare": 38, "snare2": 40, "rim": 37, "sidestick": 37,
    "clap": 39, "hat": 42, "closedhat": 42, "hihat": 42, "pedalhat": 44, "openhat": 46,
    "tomlow": 41, "tomlow2": 43, "tommid": 45, "tommid2": 47, "tomhigh": 48, "tomhigh2": 50,
    "crash": 49, "crash2": 57, "ride": 51, "ridebell": 53, "china": 52, "splash": 55,
    "tambourine": 54, "cowbell": 56, "vibraslap": 58, "bongohigh": 60, "bongolow": 61,
    "congahigh": 62, "conga": 63, "congalow": 64, "agogo": 67, "agogolow": 68,
    "cabasa": 69, "maracas": 70, "shaker": 70, "whistle": 71, "guiro": 73,
    "claves": 75, "woodblock": 76, "woodblocklow": 77, "triangle": 81,
}

KIT_PRESETS = {
    "standard": 0, "room": 8, "power": 16, "electronic": 24, "808": 25,
    "jazz": 32, "brush": 40, "orchestra": 48, "sfx": 56,
}

SYNTH_NAMES = ["sine", "square", "pulse", "saw", "triangle", "pluck", "fm", "noise"]

SYNTH_MIDI_PROGRAM = {
    "sine": 79, "square": 80, "pulse": 80, "saw": 81, "triangle": 79,
    "pluck": 24, "fm": 4, "noise": 120,
}


def Normalise(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def ResolveInstrument(text):
    text = str(text).strip()
    if text.isdigit():
        number = int(text)
        if not 0 <= number <= 127:
            raise ValueError(f"program number {number} is outside 0-127")
        return number
    key = Normalise(text)
    if key in ALIASES:
        return ALIASES[key]
    keyed = [(Normalise(name), index) for index, name in enumerate(GM_NAMES)]
    for name_key, index in keyed:
        if name_key == key:
            return index
    for name_key, index in keyed:
        if name_key.startswith(key):
            return index
    for name_key, index in keyed:
        if key in name_key:
            return index
    candidates = {Normalise(name): name for name in GM_NAMES}
    candidates.update({alias: alias for alias in ALIASES})
    close = [candidates[c] for c in difflib.get_close_matches(key, list(candidates), n=3, cutoff=0.6)]
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise ValueError(f"unknown instrument '{text}'.{hint} (run 'python -m musicrender instruments' for the full list)")


def ResolveDrum(text):
    text = str(text).strip()
    key = Normalise(text)
    if key in DRUM_KEYS:
        return DRUM_KEYS[key]
    if re.fullmatch(r"n?\d+", key):
        number = int(key.lstrip("n"))
        if 0 <= number <= 127:
            return number
    close = difflib.get_close_matches(key, list(DRUM_KEYS), n=3, cutoff=0.5)
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise ValueError(f"unknown drum '{text}'.{hint}")


def ResolveKit(text):
    key = Normalise(text)
    if key in KIT_PRESETS:
        return KIT_PRESETS[key]
    if key.isdigit():
        return int(key)
    raise ValueError(f"unknown drum kit '{text}'. Choose from: {', '.join(KIT_PRESETS)}")
