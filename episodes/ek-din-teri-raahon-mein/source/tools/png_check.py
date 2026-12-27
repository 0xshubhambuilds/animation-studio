import os, sys
from multiprocessing import Pool
from PIL import Image
import numpy as np
R = '/projects/sandbox/.scratch/ek/render'
def chk(f):
    p = '%s/f%05d.png' % (R, f)
    if not os.path.exists(p):
        return (f, 'missing')
    try:
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            a = np.asarray(im.convert('RGB'))
        if a.shape != (1920, 1080, 3):
            return (f, 'bad size %s' % (a.shape,))
        if a.max() < 8:
            return (f, 'near-black')
        return (f, 'ok')
    except Exception as e:
        return (f, 'error %s' % e)
if __name__ == '__main__':
    with Pool(8) as pool:
        res = pool.map(chk, range(1005))
    rr = set(int(x) for x in open('/projects/sandbox/.scratch/ek/rerender_final.txt').read().split())
    bad = [r for r in res if r[1] not in ('ok', 'missing')]
    miss = [r[0] for r in res if r[1] == 'missing']
    print('ok', sum(r[1] == 'ok' for r in res), 'missing', len(miss), 'bad', bad)
    print('missing all in re-render set:', set(miss) <= rr, '| re-render done:', len(rr - set(miss)), 'of', len(rr))
    open('/projects/sandbox/.scratch/ek/missing_now.txt', 'w').write(' '.join(map(str, miss)))
