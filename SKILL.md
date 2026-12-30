---
name: animation-studio
description: Run Shubham's Animation Studio for the Dusk channels - plan, script, voice, storyboard, animate, sound-design and master animated shorts (What If, anatomy, isometric, voxel, kinetic type and stick-figure formats) in Remotion and SVG, routing through the 45 Kiro skills in .kiro/skills. Use when asked to make an episode or short for Dusk or duskfacts, in Hindi or English.
---

# Animation Studio

The working studio behind the Dusk channels (YouTube + Instagram) and duskfacts. Episodes are drawn frame by frame in code (SVG rendered by Remotion), voiced and sound-designed with ElevenLabs, and mastered vertical at 1080x1920.

## Start here

1. Read `.kiro/skills/README.md` - the 45-skill index, the per-episode stack picker and the locked rules.
2. Pick the format stack (for example: what-if-script + stick-figure-animation for a What If episode; anatomy-reveal + isometric-explainer for an anatomy short; voxel-art for a voxel episode).
3. For the What If format, read `references/formula.md`, `references/look.md`, `references/kit.md`, `references/sound.md` and `references/traps.md`.
4. Reference episodes `rewind` and `copy-paste` live in `studio/src/episodes/`; episode branches (`episode/*`) hold the channel work in progress.

## Locked rules

- 28 s exactly, 1080x1920; frame 1 is the thumbnail/hook, clean and readable.
- Hindi: Yash voice, Roman Hinglish on screen (no Devanagari), natural hands, soft ASMR sound. English (duskfacts): retention-first.
- Original characters and original stories only; do not remake another channel's episode or title.
- Every fact is real: claim, working and source go in the episode's `science` field before scripting around it.
- Storyboard before animation: no video render until the stills pass the self-check in `references/look.md`.
- Keys by name only (`ELEVENLABS_API_KEY`); never print, paste or hardcode a key. Report ElevenLabs credits for every run (`out/<slug>/costs.json`, totalled in `report.json`).

## Setup (once per machine)

Node 18+, ffmpeg and ffprobe on the PATH, Python 3.9+ with numpy and Pillow, and an ElevenLabs key.

```bash
cd studio && npm install
```

Everything below runs from `studio/`; `<root>` is this repo's root. A display font can go in `public/fonts/` with `titleFont` set in `src/studio.config.ts`.

## Pipeline

1. **Script** - choose topic and format; check the premise is not already an existing episode. Write `src/episodes/<slug>/episode.json` (id, slug, topic, two-line title, script beats, science). Read it aloud at pace.
2. **Voice** - `python <root>/scripts/voice.py <slug>`; check length and word times. Pause retunes via `gaps` are cached and free.
3. **Shot list** - one shot per picture, varying size and angle; `python <root>/scripts/plan.py <slug>` for timeline, shot list and pace.
4. **Storyboard** - `shots.tsx` (one pure component per shot) and `index.tsx`; register in `src/episodes/index.ts`; typecheck, render stills, build the board.
5. **Self-check the stills** - every still full-size against the `references/look.md` checklist; fix, re-render those shots, repeat. Check `references/traps.md` before inventing a fix.
6. **Animate** - pose keys with anticipation and overshoot, expressions, camera moves, effects; draft render and motion grids.
7. **Sound** - sound events per visible action; `scripts/sfx.py` then `scripts/mixcheck.py` until only deliberate overlaps remain.
8. **Master and hand over** - `scripts/master.py <slug>` (-14 LUFS, peaks under -1 dBTP); watch the final with sound; hand over the mp4 and storyboard with length, credits and open improvements.

## Where an episode lives

| Path | What |
| --- | --- |
| `src/episodes/<slug>/episode.json` | Script, science, shots, edit, fx, sound |
| `src/episodes/<slug>/shots.tsx`, `index.tsx` | The drawing and the episode's look |
| `src/episodes/<slug>/words.json`, `timeline.json` | Written by voice/plan/sfx scripts |
| `public/<slug>/` | voice.wav, sfx.wav, music.wav |
| `out/<slug>/` | Stills, storyboard, shot list, motion grids, renders, costs, report |
| `library/sfx/` | Generated sound clips shared by all episodes |
