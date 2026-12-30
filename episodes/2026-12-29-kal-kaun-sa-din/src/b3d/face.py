"""Face controls shared by lookdev and the shot animation (one function, one convention)."""
import math

BLINK_STEPS = (0, 25, 50, 75, 100)
LID_DEG = 52.0        # lash pivot travel at a full blink (matches the lid key's centre travel)
JAW_DEG = 15.0        # teeth/tongue pivot travel at jaw_open = 1 (matches the jaw_open key)
BROW_UP = 0.0052      # m at brow_up = 1 (matches the brow_up key)


def set_face(ch, blink=0.0, blink_l=None, blink_r=None, jaw=0.0, smile=0.0, brow_l=0.0, brow_r=0.0, knit=0.0,
             dimple=0.0, rnd=0.0):
    """blink includes the character's resting lid (profile rest_lid) so 0 = their neutral, 1 = closed."""
    kb = ch['body'].data.shape_keys.key_blocks
    rest = ch['profile'].get('rest_lid', 0.0)
    for side, b0 in (('L', blink_l), ('R', blink_r)):
        b = blink if b0 is None else b0
        b = rest + (1 - rest) * max(0.0, min(1.0, b))
        for k in BLINK_STEPS[1:]:
            kb[f'blink{k}.{side}'].value = 0.0
        x = b * 100
        for i in range(4):
            lo, hi = BLINK_STEPS[i], BLINK_STEPS[i + 1]
            if lo <= x <= hi and x > 0:
                f = (x - lo) / 25.0
                if lo:
                    kb[f'blink{lo}.{side}'].value = 1 - f
                kb[f'blink{hi}.{side}'].value = f
                break
        lp = ch['pivots'][f'lidpivot.{side}']
        lp.rotation_euler.x = lp['rx0'] + math.radians(LID_DEG) * b
    kb['jaw_open'].value = jaw
    ch['jaw'].rotation_euler.x = ch['jaw']['rx0'] + math.radians(JAW_DEG) * jaw
    kb['smile'].value = smile
    kb['brow_up.L'].value = brow_l
    kb['brow_up.R'].value = brow_r
    kb['brow_knit.L'].value = knit
    kb['brow_knit.R'].value = knit
    kb['dimple.R'].value = dimple
    kb['round'].value = rnd
    s = ch['s']
    for side, v in (('L', brow_l), ('R', brow_r)):
        piv = ch['pivots'][f'browpivot.{side}']
        l0 = piv['loc0']
        # bone space: +Y = world up, +Z = world forward (-Y)
        piv.location = (l0[0] + (-1 if side == 'L' else 1) * 0.0018 * s * knit,
                        l0[1] + BROW_UP * s * v - 0.0030 * s * knit,
                        l0[2] + 0.0008 * s * v + 0.0010 * s * knit)
        r0 = piv['rot0']
        sg = 1 if side == 'L' else -1
        piv.rotation_euler = (r0[0], r0[1] + sg * math.radians(6) * knit, r0[2])
