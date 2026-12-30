"""Find where the Korean map bounds (lon 108..140, lat 27.667..49) are stored in the map files.

KV (Korean hafp widened to lon 108..236) draws Korea fully, but panning stops ~1700 km west / ~1000 km east
of Seoul = exactly the ORIGINAL bounds 108..140. So another file holds the bounds the unit clamps to.
This scans every file under a folder for those values (i32 little-endian, 1/360000 deg) and prints
offsets where a lon pair or lat pair appears close together. Read-only.

Usage:  python find_bbox.py "D:\\K3\\SDHC"          (first 16 MB of each file)
        python find_bbox.py "D:\\K3\\SDHC" all      (whole files, slow)
"""
import os, sys, struct

# the same bounds in every unit seen so far: 1/360000 deg (hafp header), 1/3600000 deg (navi.exe internal = x10),
# 1e-5 / 1e-6 deg, plus float32 / float64 degrees
V = {}
for unit, sc in (('u36e4', 360000), ('u36e5', 3600000), ('u1e5', 100000), ('u1e6', 1000000)):
    V[unit + ':lon108'] = struct.pack('<i', 108 * sc)
    V[unit + ':lon140'] = struct.pack('<i', 140 * sc)
    V[unit + ':lat27.667'] = struct.pack('<i', round((27 + 2 / 3) * sc))
    V[unit + ':lat49'] = struct.pack('<i', 49 * sc)
for unit, fmt in (('f32', '<f'), ('f64', '<d')):
    V[unit + ':lon108'] = struct.pack(fmt, 108.0)
    V[unit + ':lon140'] = struct.pack(fmt, 140.0)
    V[unit + ':lat27.667'] = struct.pack(fmt, 27 + 2 / 3)
    V[unit + ':lat49'] = struct.pack(fmt, 49.0)
PAT = V
CHUNK = 64 << 20
MAXB = 16 << 20   # only the first 16 MB of each file (headers); pass "all" as 2nd arg for full scan


def scan(path):
    hits = {k: [] for k in PAT}
    size = os.path.getsize(path)
    if MAXB:
        size = min(size, MAXB)
    with open(path, 'rb') as f:
        pos = 0
        while pos < size:
            f.seek(pos)
            buf = f.read(CHUNK + 3)
            for k, p in PAT.items():
                i = buf.find(p)
                while i != -1 and len(hits[k]) < 2000:
                    if i < CHUNK:
                        hits[k].append(pos + i)
                    i = buf.find(p, i + 1)
            pos += CHUNK
    pairs = []
    units = sorted({k.split(':')[0] for k in PAT})
    for u in units:
      for a, b in ((u + ':lon108', u + ':lon140'), (u + ':lat27.667', u + ':lat49')):
        sb = set(hits[b])
        for o in hits[a]:
            for d in range(-32, 33, 4):
                if d and o + d in sb:
                    pairs.append('%s@%#x %s@%#x' % (a, o, b, o + d))
    return hits, pairs


def main():
    global MAXB
    root = sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[2] == 'all':
        MAXB = 0
    for dp, _, fn in os.walk(root):
        for n in sorted(fn):
            p = os.path.join(dp, n)
            print('  scanning', os.path.relpath(p, root), flush=True)
            try:
                hits, pairs = scan(p)
            except OSError as e:
                print('SKIP', p, e)
                continue
            if pairs:
                print('%s  (%d B)' % (os.path.relpath(p, root), os.path.getsize(p)))
                for s in pairs[:12]:
                    print('   ', s)
                if len(pairs) > 12:
                    print('    ... %d pairs in total' % len(pairs))
    print('done')


if __name__ == '__main__':
    main()
