import numpy as np, sys, pickle
sys.path.insert(0, 'prod')
import timeline as TL
S = pickle.load(open('ek/cache_prewalk.pkl', 'rb'))
old = S['dup_states']; new = pickle.load(open('ek/dup_states_newwalk.pkl', 'rb'))
FA, FB = 410, 456                       # blend window (frames): new walk's cloth -> original cloth
ta, tb = FA / TL.FPS, FB / TL.FPS
out = {}
nb = 0
for k in sorted(old.keys()):
    if k < ta:
        out[k] = new[k]
    elif k > tb:
        out[k] = old[k]
    else:
        w = TL.smooth((k - ta) / (tb - ta))
        out[k] = ((1.0 - w) * new[k].astype(np.float64) + w * old[k].astype(np.float64)).astype(np.float32)
        nb += 1
S['dup_states'] = out
S['dup_blend'] = (FA, FB)
pickle.dump(S, open('ek/cache.pkl', 'wb'))
same_after = all(np.array_equal(out[k], old[k]) for k in old if k > tb)
same_before = all(np.array_equal(out[k], old[k]) for k in old if k < TL.T_STEP)
print('blended samples', nb, '| identical to original after f%d: %s | before T_STEP: %s' % (FB, same_after, same_before))
# continuity check across the whole patched range: max per-vertex step between consecutive samples
ks = sorted(out.keys())
worst = []
for i in range(1, len(ks)):
    if 300 / 30 < ks[i] < 470 / 30:
        v = np.linalg.norm(out[ks[i]] - out[ks[i - 1]], axis=1).max() / (ks[i] - ks[i - 1])
        worst.append((v, ks[i] * 30))
worst.sort(reverse=True)
print('top vertex speeds in f300-f470 (m/s @ frame):', ', '.join('%.2f@f%.2f' % w for w in worst[:6]))
