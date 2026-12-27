"""Master timeline: 12 bars at 85.97 BPM = 33.5 s, 30 fps, 1005 frames."""
import numpy as np

FPS = 30
NF = 1005
DUR = NF / FPS  # 33.5
BAR = DUR / 12
BEAT = BAR / 4
S16 = BEAT / 4
SHUTTER = 0.5 / FPS  # 180-degree shutter


def bar(b, beat=0.0):
    """time of bar b (1-based) + beat offset (0-based beats)"""
    return (b - 1) * BAR + beat * BEAT


# ---- story beats (seconds)
T_FLOOR = (bar(1, 1.0), bar(1, 2.5))
T_PARAPET = (bar(1, 2.0), bar(2, 0.0))
T_PROPS = (bar(1, 3.0), bar(2, 1.0))
T_EASEL = (bar(1, 3.0), bar(2, 1.25))
T_PAINT = (bar(2, 0.5), bar(2, 2.5))
T_GIRL = (bar(2, 1.5), bar(2, 3.25))
T_DUPATTA = (bar(2, 3.0), bar(2, 3.75))
T_LIGHTS_ON = bar(3, 0.0)
T_WIND = bar(3, 0.0)
T_TURN = bar(3, 2.0)
T_REACH = bar(4, 0.0)
T_TOUCH = bar(4, 1.5)
T_MORPH = bar(4, 2.0)
T_STEP = bar(4, 2.5)
T_CROSS_GIRL = bar(5, 0.5)
T_CROSS_CAM = bar(5, 1.0)
T_MORPH_END = bar(5, 3.0)
T_BOY_ARRIVE = bar(5, 3.5)
T_BELL = bar(6, 0.0)
T_SIT = (bar(6, 0.5), bar(6, 2.0))
T_RIDE = bar(6, 2.0)
T_EXIT = bar(11, 0.0)
T_REFORM = (bar(11, 2.0), bar(11, 3.5))
T_UNBUILD = (bar(12, 0.0), bar(12, 2.4))
DEP_LIFE = 1.0
T_APP0 = bar(5, 0.0)
T_PORTAL_SWITCH = bar(7, 0.0)


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def smoother(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (x * 6 - 15) + 10)
