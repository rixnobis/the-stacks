import sys, glob, re, numpy as np
from PIL import Image
log, outdir = sys.argv[1], sys.argv[2]
for l in open(log, errors='replace'):
    m = re.match(r'SHOT (\d+) (\d+) (\d+)', l)
    if not m: continue
    fr, w, h = map(int, m.groups())
    raw = open(f'{outdir}/shot-{fr}.raw', 'rb').read()
    if len(raw) == w*h*2:
        d = np.frombuffer(raw, dtype='<u2')[:w*h].reshape(h, w)
        rgb = (np.stack([d & 31, (d >> 5) & 31, (d >> 10) & 31], -1).astype(np.uint16)*255//31).astype(np.uint8)
    else:
        rgb = np.frombuffer(raw, dtype=np.uint8)[:w*h*3].reshape(h, w, 3)
    Image.fromarray(rgb).save(f'{outdir}/shot-{fr:05d}.png')
