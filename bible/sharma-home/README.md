# Sharma Home: locked recurring bible

This bible is the single source of truth for the recurring Hindi 3D series cast and set: Meera, Kabir, the Sharma
Home apartment, its props and the Samay narration voice. Every shot of every episode must match it. Change it only
on purpose, with a note in the changelog below.

| File | What it locks |
|---|---|
| `characters.md` | Meera Sharma and Kabir Sharma: face, hair, skin, wardrobe, jewellery, signature expressions |
| `set.md` | Sharma Home layout, materials, light, props and their positions |
| `voice.md` | The Samay VO: voice, delivery rules and how lines are fitted to cues |
| `style.md` | The picture standard, lenses, captions, safe areas and the audio mix |
| `bible.json` | The same values in machine-readable form (colours, positions, voice settings) |

## The code that builds it

The bible is enforced by code, not by prompts. The same functions build the cast and set every time, so nothing
drifts between shots or episodes.

| Module (in `episodes/2026-12-29-kal-kaun-sa-din/src/`) | Builds |
|---|---|
| `b3d/characters.py` (`PROFILES`, `build`) | Both characters from the CC0 Blender Studio *Human Base Meshes* (stylized), with proportions, face shape keys, eyes, curve hair, brows and lashes |
| `b3d/wardrobe.py` (`C`, `dress`) | Kurta, dupatta, salwar, bangles, bindi, nose stud; T-shirt with ivory rib, track pants, red thread |
| `b3d/rig.py` | Armature from the mesh's own face-set rings, hybrid weights (bone heat for the body, exact for head and hands) |
| `b3d/face.py` | Face controls: blink with in-betweens, jaw, smile, brow up and knit, dimple |
| `b3d/sharma_home.py` (`POS`, `FACING`, `TABLE`, `build`) | The apartment, props, calendar and lights |
| `textures.py` | Clean Devanagari textures for the calendar cards and the phone screen (HarfBuzz via Pillow + raqm) |
| `voice.py` | The Samay VO pipeline |

To start a new episode, copy the episode folder, keep `b3d/` and `textures.py` unchanged, and write new `cues.py`
and `b3d/shots.py`.

## Changelog

- 2026-12-29, episode "एआई सब जानता है? तो ‘कल’ कौन-सा दिन है?": first version of the bible, cast, set and voice.
- 2026-12-30, same episode, after full-video QA: garments are solidified without even offset and with a clamp (even offset shot single vertices metres out at folded joints); Kabir's resting hands lie rolled onto the little-finger side (the thumb sank into the table); Meera's idle left arm hangs at her side (the old table rest pushed the forearm through her belly).
