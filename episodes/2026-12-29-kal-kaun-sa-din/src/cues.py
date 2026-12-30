"""Single source of truth for the episode clock: VO phrases, caption cues, colour roles, SFX and shot windows.

Times are seconds on the 28.000 s / 840-frame master clock (30 fps).
"""
FPS = 30
FRAMES = 840
DUR = 28.0

# Caption phrases == VO phrases. 'speaker' = whose mouth moves (quoted dialogue only); None = narrator only.
# 'tts' is the exact same words, only quote marks removed so the TTS does not read them.
# 'anchor' = (word index in phrase, target onset s): the word is time-warped to land on that onset.
PHRASES = [
    dict(t0=0.0,  t1=2.0,  text='एआई ‘कल’ पर अटक गया!', speaker=None),
    dict(t0=2.0,  t1=3.9,  text='माँ ने सिर्फ़ ‘कल’ लिखा।', speaker=None),
    dict(t0=3.9,  t1=5.8,  text='बीता हुआ या आने वाला?', speaker=None, anchors=[(0, 3.98), (3, 4.92)]),
    dict(t0=5.8,  t1=7.8,  text='“मैंने कल बर्तन धोए थे।”', speaker='kabir', anchors=[(3, 6.95)]),
    dict(t0=7.8,  t1=9.2,  text='यानी बीता हुआ कल।', speaker=None),
    # natural read (no anchor): धोऊँगा lands ~10.0 s, so the 10.2 s flick falls inside the word
    dict(t0=9.2,  t1=10.8, text='“मैं कल बर्तन धोऊँगा।”', speaker='kabir', chunks=[dict(w=(0, 4), rate=12)]),
    dict(t0=10.8, t1=12.4, text='यानी आने वाला कल।', speaker=None),
    dict(t0=12.4, t1=14.2, text='एआई पूरा वाक्य देखता है।', speaker=None),
    # three takes, each clue on its own beat; the pauses (not time-stretch) put the clues on the 14.9/15.9 whooshes
    dict(t0=14.2, t1=16.5, text='सुराग हैं ‘धोए थे’ और ‘धोऊँगा’।', speaker=None, anchors=[(2, 14.92), (5, 15.80)], gap=0.04,
         chunks=[dict(w=(0, 2), rate=14), dict(w=(2, 4), rate=8), dict(w=(4, 6), rate=0)]),
    dict(t0=16.5, t1=18.5, text='असली समझदारी है कॉन्टेक्स्ट पकड़ना।', speaker=None),
    dict(t0=18.5, t1=21.1, text='वरना एआई अंदाज़ा लगाएगा या पूछेगा।', speaker=None),
    # narrator "बेटा बोला," then Kabir's quoted line (lip-sync covers the quote only)
    dict(t0=21.1, t1=23.0, text='बेटा बोला, “माँ, कल धोऊँगा।”', speaker='kabir', quoted_from=2,
         gap=0.04, chunks=[dict(w=(0, 2), rate=34, squeeze=True),
                           dict(w=(2, 5), rate=6, say={'धोऊँगा': 'धो ऊँगा', 'माँ': 'माँ'})]),
    dict(t0=23.0, t1=24.0, text='माँ बोलीं,', speaker=None),
    # drawn-out affectionate sarcasm; ends ~0.35 s before the final question (the brief's tiny pause)
    dict(t0=24.0, t1=26.2, text='“ये तूने कल भी कहा था!”', speaker='meera', chunks=[dict(w=(0, 6), rate=-8, pitch='+4Hz')],
         stretch=1.06, gap=0.30),
    dict(t0=26.2, t1=28.0, text='तुम्हारा ‘कल’ कब आएगा?', speaker=None),
]

# VO lines (the brief's eight timed lines) for the QA report
LINES = [
    (0.0, 2.0), (2.0, 5.8), (5.8, 9.2), (9.2, 12.4), (12.4, 16.5), (16.5, 21.1), (21.1, 24.0), (24.0, 28.0),
]

# Caption colour roles. Words are matched after stripping punctuation/quotes.
YELLOW = '#FFDD6B'   # the ambiguous word ‘कल’
BLUE = '#75D8FF'     # yesterday / past
ORANGE = '#FFB279'   # tomorrow / future
WHITE = '#FFFFFF'
NAVY = '#0E1A3A'     # outline
# per phrase: list of (word index, colour); other words white
COLOURS = {
    0: [(1, YELLOW)],
    1: [(3, YELLOW)],
    2: [(0, BLUE), (1, BLUE), (3, ORANGE), (4, ORANGE)],
    3: [(1, BLUE), (3, BLUE), (4, BLUE)],
    4: [(1, BLUE), (2, BLUE), (3, BLUE)],
    5: [(1, ORANGE), (3, ORANGE)],
    6: [(1, ORANGE), (2, ORANGE), (3, ORANGE)],
    7: [],
    8: [(2, BLUE), (3, BLUE), (5, ORANGE)],
    9: [],
    10: [],
    11: [(3, ORANGE), (4, ORANGE)],
    12: [],
    13: [(2, BLUE)],
    14: [(1, YELLOW)],
}

# Soft SFX (s). Levels are set relative to the VO in audio.py (14-18 dB under).
SFX = [
    dict(t=0.10, kind='phone_tap'),
    dict(t=4.00, kind='calendar_flick'),
    dict(t=5.00, kind='calendar_flick'),
    dict(t=7.00, kind='calendar_flick'),
    dict(t=10.20, kind='calendar_flick'),
    dict(t=14.90, kind='whoosh'),
    dict(t=15.90, kind='whoosh'),
    dict(t=20.80, kind='chai_cup'),
    dict(t=24.80, kind='calendar_flick'),
]

# Shot windows (s)
SHOTS = [
    dict(id=1, t0=0.0,  t1=2.0,  lens=85, name='ECU phone, cyan pulse, dates flip opposite, Meera confused'),
    dict(id=2, t0=2.0,  t1=5.8,  lens=50, name='pull back, Meera one finger, tabs left/right'),
    dict(id=3, t0=5.8,  t1=9.2,  lens=50, name='Kabir points at drying rack, blue 14 flips on dhoe the'),
    dict(id=4, t0=9.2,  t1=12.4, lens=35, name='Meera slides dirty bowls, Kabir grin fades, orange 16 flips on dhoonga'),
    dict(id=5, t0=12.4, t1=16.5, lens=85, name='push to calendar, blue/orange repeat on cues'),
    dict(id=6, t0=16.5, t1=21.1, lens=50, name='tabs settle, phone pulses uncertain, Kabir shrugs / palm for biscuit'),
    dict(id=7, t0=21.1, t1=24.0, lens=35, name='medium two-shot, Kabir points tomorrow, palm out'),
    dict(id=8, t0=24.0, t1=28.0, lens=50, name='blue flips on punchline, sponge in palm, eyebrow, look to camera, hold'),
]


def words(text):
    return text.split()


def clean(w):
    return w.strip('‘’“”"\'!?,।.')
