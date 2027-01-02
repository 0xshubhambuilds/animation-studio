"""Lock geometry constants and the key/pin contact model (units: mm, lock-local frame).

Frame: plug axis = +Z (key inserts along +Z), +X points from the plug axis toward the pin chambers,
Y is body depth (camera sits on -Y). Z = 0 is the bottom (keyway) face of the body.
"""
import numpy as np

# ---- body ----
BODY_X = (-22.0, 22.0)
BODY_Y = (-10.0, 10.0)
BODY_Z = (0.0, 41.0)
BODY_CORNER_R = 3.5
BODY_BEVEL = 1.0
SPLIT_X = -7.5          # exploded covers span X > SPLIT_X
COVER_T = 3.1           # cover plate thickness (front Y -10..-6.9, back 6.9..10)

# ---- plug ----
R_PLUG = 6.35           # shear line radius
PLUG_Z = (0.0, 27.0)
PLUG_LIP_R = 7.2
PLUG_LIP_H = 0.9
KEYWAY_END = 26.4

# ---- pins ----
PIN_Z = np.array([5.87 + 3.96 * i for i in range(5)])
PIN_R = 1.46
BORE_R = 1.50
CAP_X = 17.6            # spring seat (inner face of the seal plug)
SEAL_X = (17.6, 22.0)
DRIVER_L = 4.2
U_REST = -0.5           # key-pin bottom with no key
TIP_R = 1.2             # rounded key-pin tip radius used for contact

# ---- key blade (key-local: s along blade from shoulder, u across blade toward bitting edge) ----
BLADE_T = 2.0
BLADE_BOT = -4.6
BLADE_TOP = 3.4
CUT_STEP = 0.38
CUT_FLAT = 0.8
RAMP = 1.0              # tan(45 deg)
TIP_S = 26.0
TIP_U = -0.8
BEVEL_S0 = 23.2
KEY_FULL_TIP = 26.0     # tip Z at full insertion (shoulder at Z=0)

CORRECT_CUTS = [3, 7, 4, 8, 2]
WRONG_CUTS = [3, 7, 9, 8, 2]     # pin index 2 cut too deep -> its driver pin straddles the shear line
BLOCK_PIN = 2

KEY_PIN_L = None  # set below from the contact model, so the correct key aligns every split exactly at R_PLUG

# ---- cam / bolt ----
CAM_Z = (27.0, 28.2)
CAM_R = 5.5
LOBE_RADIUS = 3.0
LOBE_R = 0.8
LOBE_Z = (28.2, 29.6)
BOLT_Z = (29.8, 33.0)
BOLT_NOSE_LOCKED = 11.8
TAB_RIGHT_REST = 1.13          # lobe meets the tab at ~-50 deg (the plug reaches that at 19.2 s)
BOLT_MIN_NOSE = 9.0
TOE_SURFACE_X = 13.5 - 3.0      # toe leg inner surface
NOSE_BEVEL_Z = (31.4, 33.0)

# ---- shackle ----
SHACKLE_R = 3.0
LEG_X = 13.5
TOE_BOTTOM_LOCKED = 29.4
HEEL_BOTTOM_LOCKED = 14.0
ARC_CENTER_LOCKED = 52.5
POP_H = 12.4
NOTCH_Z_REL = (0.6, 3.4)        # above toe end
NOTCH_DEPTH = 1.3


def blade_edge(s, cuts):
    """Top (bitting) edge height u of the blade at blade coordinate s (vectorised)."""
    s = np.asarray(s, dtype=float)
    u = np.full_like(s, BLADE_TOP)
    for z, c in zip(PIN_Z, cuts):
        e = BLADE_TOP - CUT_STEP * c
        v = e + np.maximum(0.0, np.abs(s - z) - CUT_FLAT / 2) * RAMP
        u = np.minimum(u, v)
    # tip bevel
    slope = (BLADE_TOP - TIP_U) / (TIP_S - BEVEL_S0)
    u = np.minimum(u, BLADE_TOP - np.maximum(0.0, s - BEVEL_S0) * slope)
    # shoulder region: blade is full height right at the shoulder
    u = np.where(s < 0, BLADE_TOP, u)
    return u


_DS = np.linspace(-TIP_R, TIP_R, 121)
_SAG = TIP_R - np.sqrt(np.maximum(0.0, TIP_R ** 2 - _DS ** 2))


def pin_bottom(s, cuts):
    """Key-pin bottom height u for a pin whose axis is at blade coordinate s.

    Rounded tip of radius TIP_R resting on the blade edge: the highest contact over the tip footprint.
    Beyond the tip (no blade under the pin) the pin rests at U_REST.
    """
    s = np.atleast_1d(np.asarray(s, dtype=float))
    ss = s[:, None] + _DS[None, :]
    e = blade_edge(ss, cuts)
    e = np.where(ss > TIP_S, -1e9, e)       # no blade past the tip
    u = np.max(e - _SAG[None, :], axis=1)
    return np.maximum(U_REST, u)


KEY_PIN_L = R_PLUG - pin_bottom(PIN_Z, CORRECT_CUTS)


if __name__ == '__main__':
    print('key pin lengths', np.round(KEY_PIN_L, 3))
    for name, cuts in (('correct', CORRECT_CUTS), ('wrong', WRONG_CUTS)):
        u = pin_bottom(PIN_Z, cuts)
        split = u + KEY_PIN_L
        print(name, 'pin bottoms', np.round(u, 3), 'splits', np.round(split, 3), 'shear', R_PLUG)
    u0 = np.full(5, U_REST)
    print('rest splits', np.round(u0 + KEY_PIN_L, 3), 'driver tops', np.round(u0 + KEY_PIN_L + DRIVER_L, 3))
    # max lift check (spring room)
    s = np.linspace(-2, 27, 3000)
    top = max(pin_bottom(s, CORRECT_CUTS).max(), pin_bottom(s, WRONG_CUTS).max())
    print('max pin bottom', round(top, 3), 'max driver top', np.round(top + KEY_PIN_L + DRIVER_L, 3),
          'spring min len', np.round(CAP_X - (top + KEY_PIN_L + DRIVER_L), 3))
