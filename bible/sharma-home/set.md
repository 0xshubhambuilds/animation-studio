# Sharma Home (locked set)

A warm, middle-class apartment in Ghaziabad, lit by late-afternoon sun from the left. The set is built by
`b3d/sharma_home.py`. The floor is at z = 0, the camera side is -Y, the kitchen wall is at y = +2.35 and the window
wall is at x = -1.70 (metres).

| Element | Locked value |
|---|---|
| Dining table | **Honey wood** (procedural grain `#C98C42`/`#9C6226`, clear coat), 1.30 × 0.82 m, 0.762 m high, centred at (0.00, 0.42) |
| Walls | **Warm cream** `#EEDDBC`, matte |
| Floor | **Terracotta tiles** 45 cm, `#B8613A`/`#A4512F`, light coat |
| Kitchen (back wall) | **Sage-green cabinets** `#93A882` (upper and lower) with steel handles, a cream tiled backsplash, a rail of **steel ladles**, steel dabbas, a pressure cooker, a black stove |
| Left wall | **Grilled window** with a black decorative grille, **cotton curtains** (cream with ochre stripes), a **money plant** in a terracotta pot on the sill, warm sky and blocks outside |
| Rear left | **Fridge** (off-white) with **fruit magnets**: mango, banana, apple, orange, grapes, strawberry, watermelon |
| Right wall | Counter with a **steel sink** and a **steel drying rack** of washed plates, glasses and katoris, at (1.66, 1.86) |
| Light | Sun from the left (warm `1.0/0.72/0.45`, 6.5, low and slightly from behind), window sky fill, a soft overhead bounce, a dim kitchen tube |

## Props (positions are x, y on the table top, z = 0.762)

| Prop | Locked value |
|---|---|
| Chai cup | **Ivory ceramic with a green rim**, chai inside, near Meera at (-0.62, 0.64) |
| Phone | **Mint-green case**. Screen is an AI chat with a cyan pulse orb (see `textures.py`). Lies at (-0.55, 0.40) when it is not in Meera's hand |
| Desk calendar | **Cream** A-frame stand with a steel ring rail, at (-0.30, 0.56), turned -10°. Three cards: **१४ (blue, yesterday)** and **१६ (orange, tomorrow)** are flip tabs; **१५ आज (today) is fixed** on the front |
| Steel bowls | Three katoris with dal residue, at (-0.16, 0.70) |
| Biscuit saucer | Ivory saucer with five round biscuits, near Kabir at (0.33, 0.66) |
| Sponge | **Yellow foam with a green scrub layer**, at (-0.42, 0.74) |

## Calendar logic (every episode)

- १५ आज is today and never moves.
- १४ (blue) flips to the front for the past ("कल" = yesterday). १६ (orange) flips to the front for the future ("कल" = tomorrow).
- A tab flips over the ring rail in 0.26 s with a small overshoot. Each flip has a soft paper flick on the cue.
- All calendar and phone text is typeset with HarfBuzz (Noto Sans Devanagari Bold) into textures, so it is clean Devanagari. It is never generated text.
