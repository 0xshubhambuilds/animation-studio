# Animation Studio

Shubham's own animated-shorts studio: one repo for the code, episodes, data and agent skills behind the Dusk channels. Every frame is drawn in code (SVG + Remotion); voice and sound come from ElevenLabs. This is a working studio, not a packaged giveaway skill.

## Channels and formats

- **Dusk (YouTube + Instagram)** - Hindi-first animated shorts, including the premium 3D and voxel episode lines.
- **duskfacts (English)** - retention-first fact shorts.
- Formats in rotation: What If premise episodes, anatomy reveals, isometric explainers, voxel scenes, kinetic type, stick-figure stories, UI/screen stories and object transformations. What If is one format here, not the name of the studio.

## The 51 Kiro skills

Agent skills live in `.kiro/skills/` (51 skills, each with its own `SKILL.md`). Start from `.kiro/skills/README.md` for the index, the per-episode stack picker and the locked production rules. The library covers:

- **Direction and story:** cinematic-direction, story-writing, script-writing, hook-and-title, what-if-script, fact-checking, viral-youtube-short-anatomy, virality-reviewer, retention-optimizer
- **Look and motion:** motion-design, motion-graphics, animation-3d, remotion-3d-animation, claude-3d-animated-shorts, cinetic, kinetic-typography, isometric-illustration, isometric-explainer, anatomy-isometric, anatomy-reveal, voxel-art, stick-figure-animation, transitions-and-effects, ui-screen-animation, object-transformation, parallax-and-depth, lighting-and-color
- **Characters and assets:** character-consistency, character-design, image-generation, image-prompting, background-generation, thumbnail-design
- **Voice, sound and captions:** voiceover-production, voice-direction, sound-design, music-selection, caption-and-subtitle
- **Production and publishing:** assembly-and-delivery, remotion-video, remotion-best-practices, video-production-workflow, video-quality-check, youtube-publishing, instagram-publishing

## Locked production rules

- 28 s exactly, 1080x1920 vertical; frame 1 is the thumbnail/hook and stays clean and readable.
- Hindi episodes: Yash voice, Roman Hinglish on screen (no Devanagari), natural hands, soft ASMR-level sound design.
- English episodes are retention-first for duskfacts.
- Storyboard stills pass self-check before any video render; final QA watches the master with sound.
- Every fact is worked out and sourced in the episode's `science` field first. Original characters and original stories only.
- Keys by name only (`ELEVENLABS_API_KEY` from the environment or a `.env` above the studio); never print or hardcode a key. Report ElevenLabs credits for every run.

## Pipeline

1. **Script** - pick the format and skill stack, write the beat script (`references/formula.md` for the What If format).
2. **Voice** - `scripts/voice.py <slug>` (one ElevenLabs take with word timestamps).
3. **Shot list** - `scripts/plan.py <slug>` writes the timeline and shot list.
4. **Storyboard** - shots as pure functions of their clock in `studio/src/episodes/<slug>/`; render stills and the board.
5. **Self-check** - every still at full size against the checklist in `references/look.md`; fix and re-render.
6. **Animate** - pose, face, camera and effects; check motion grids like a flipbook.
7. **Sound** - `scripts/sfx.py` and `scripts/mixcheck.py`; every word stays clear of the effects.
8. **Master** - `scripts/master.py <slug>` renders and masters to -14 LUFS, peaks under -1 dBTP, with a cost/pace report.

## Repo layout

| Path | What |
| --- | --- |
| `.kiro/skills/` | The 51 Kiro agent skills plus their index and stack picker |
| `SKILL.md` | The studio's root agent skill: routing, rules and pipeline |
| `references/` | Formula, look, kit, sound and traps references for episode work |
| `studio/` | The Remotion project: engine, cast, sets and episodes (`rewind`, `copy-paste` are the reference episodes) |
| `scripts/` | voice, plan, stills, board, sfx, mixcheck, motiongrid, master (Python 3.9+ and Node) |
| `opencode/` | OpenCode command entry point for the studio |

Episode work lives on `episode/*` branches (Hindi premium 3D, voxel, Dusk YouTube/Instagram episodes, gravity-off, moon-disappeared and more); `main` carries the shared engine, references and skills. Analytics and tooling experiments live on their own branches.

## Setup

Needs Node 18+, ffmpeg and ffprobe on the PATH, Python 3.9+ with numpy and Pillow, and an ElevenLabs key.

```bash
cd studio && npm install
```

## License

See `LICENSE`. The engine and reference episodes keep their original attribution there.
