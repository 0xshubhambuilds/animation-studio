# Samay: the Hindi narration voice (locked)

Samay is the narrator's voice only. Samay is never a character on screen. Samay voices every line, including quoted
dialogue. On screen, only the character who "says" a quoted line moves their mouth.

## Which voice "Samay" is here

No file in this repo named or configured a "Samay" voice. Nothing on any branch, in the commit history or in the
sandbox did either, and the sandbox has no ElevenLabs key. (The ElevenLabs voice library has several voices named
Samay, but none can be used without a key.) The repo's established voice route is edge-tts, which needs no key.
Its only Hindi male voice, `hi-IN-MadhurNeural`, matches the narrator of the earlier Hindi reel
`dusk-facts/28-december/tokens-20m-free-hindi.mp4`: resemblyzer speaker similarity 0.845, against 0.567 for the
female Hindi voice. Until a different Samay is supplied, **Samay = edge-tts `hi-IN-MadhurNeural`** with the settings
below. To switch to an ElevenLabs Samay voice, replace `take()` in `voice.py`. The cue fitting, captions and
lip-sync do not change.

| Setting | Locked value |
|---|---|
| Voice | `hi-IN-MadhurNeural` (edge-tts, 96 kb/s stream) |
| Base rate | +12 % (energetic, conversational). Per-phrase rate 0 to +34 %, chosen to fit the cue window |
| Pitch | +0 Hz. The mother's comeback is +4 Hz, slightly brighter, for affectionate sarcasm |
| Takes | One take per caption phrase. Phrases with clue words are built from separate takes so each clue gets its own beat |
| Fitting | Pauses first, then rubberband (`transients=crisp:detector=compound:window=short`, pitch and formants preserved) between 0.84× and 1.12× only. Never pitch-shifted, so never chipmunk |
| Words | Never changed. Spelling hints go to the TTS input only, and captions use the script spelling: `धोऊँगा` is sent as `धोऊँऊँगा` (Madhur drops the ऊ otherwise), and `माँ` is sent as `मां` (a cleaner nasal vowel). "माँ ने" and "माने" are the same sounds, so Whisper still writes either one depending on the context window |
| Pauses | About 0.10 s before each next cue, 0.14 s at line ends, **0.30 s before the final question** |
| Check | Whisper large-v3 on the final MP4, phrase by phrase and line by line, must hear every script word. Spelling variants and moved word boundaries (`धो उंगा`, `माने`) count as heard and are listed in the report |
