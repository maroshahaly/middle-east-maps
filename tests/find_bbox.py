"""Find where the Korean map bounds (lon 108..140, lat 27.667..49) are stored in the map files.

KV (Korean hafp widened to lon 108..236) draws Korea fully, but panning stops ~1700 km west / ~1000 km east
of Seoul = exactly the ORIGINAL bounds 108..140. So another file holds the bounds the unit clamps to.
This scans every file under a folder for those values (i32 little-endian, 1/360000 deg) and prints
offsets where a lon pair or lat pair appears close together. Read-only.

Usage:  python find_bbox.py "D:\\K3\\SDHC"          (first 16 MB of each file)
        python find_bbox.py "D:\\K3\\SDHC" all      (whole files, slow)
"""
import os, sys, struct

V = {'lon108': 108 * 360000, 'lon140': 140 * 360000, 'lat27.667': 9960000, 'lat49': 49 * 360000}
PAT = {k: struct.pack('<i', v) for k, v in V.items()}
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
    for a, b in (('lon108', 'lon140'), ('lat27.667', 'lat49')):
        sb = set(hits[b])
        for o in hits[a]:
            for d in range(-16, 17, 4):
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
