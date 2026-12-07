"""Widen a hafp map so Seoul (the unit's fixed start position) lies inside, growing the SECOND index tier.

make_egypt_wide.py grew the top tier; the unit then drew labels only (W) or crashed (W2). Every original
Korean file has at most 2x2 top-tier cells, so this version keeps the top tier as it is and multiplies the
second tier instead (x WX east, x WY north, same south-west corner, same tile size). All old tiles move into
top-tier cell (0,0); the per-tile tier-3 tables in the file are untouched.
The old index is kept, the tier-1 tables are rewritten in place and the new tier-2 tables are appended;
the index-size fields (header u16@0x204 and index u16@0) are updated together.

Usage:  python make_egypt_wide2.py "D:\\K3\\HM_LE_3D.hafp" "D:\\K3\\HM_LE_3D_V.hafp" [WX WY]
(WX WY default 4 2; any source in this format works, e.g. the Korean original for control tests)
The source file is only read.
"""
import sys, shutil, struct

WX, WY = 4, 2
SEOUL = (127.03 * 360000, 37.50 * 360000)
NLEVELS = 7


def load(path):
    with open(path, 'rb') as f:
        h = f.read(0x240)
        hdr = ((struct.unpack_from('<I', h, 0x23c)[0] >> 8) + 0x11e) * 2
        f.seek(0)
        H = f.read(hdr)
        ioff = struct.unpack_from('<I', H, 0x200)[0] * 4
        isz = struct.unpack_from('<H', H, 0x204)[0] * 2
        f.seek(ioff)
        I = f.read(isz)
        size = f.seek(0, 2)
    return H, I, size


def levels(I):
    out = []
    for L in range(NLEVELS):
        b = L * 0x14
        dims = [(I[b + 0xe + 2 * k] + 1, I[b + 0xf + 2 * k] + 1) for k in range(4)]
        out.append((dims, struct.unpack_from('<H', I, b + 0x1e)[0] * 2))
    return out


def t2_entry(I, lv, L, i1, i2):
    """6-byte tier-2 entry or None when the tier-1 cell is empty."""
    dims, tbl = lv[L]
    t2 = struct.unpack_from('<i', I, tbl + i1 * 8 + 2)[0]
    if t2 == -1:
        return None
    return I[t2 * 2 + i2 * 6: t2 * 2 + i2 * 6 + 6]


def main():
    global WX, WY
    src, dst = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 4:
        WX, WY = int(sys.argv[3]), int(sys.argv[4])
    H, I, size = load(src)
    if not H.startswith(b'FORMAT_VERSION_03.05.05'):
        sys.exit('ERROR: not a FORMAT_VERSION_03.05.05 hafp')
    if struct.unpack_from('<H', I, 0)[0] != len(I) // 2:
        sys.exit('ERROR: unexpected index size field %#x' % struct.unpack_from('<H', I, 0)[0])
    lon0, lat0, lon1, lat1 = struct.unpack_from('<4i', H, 0x80)
    print('source bounds lon %.3f..%.3f  lat %.3f..%.3f' % (lon0 / 360000, lon1 / 360000, lat0 / 360000, lat1 / 360000))
    if lon0 <= SEOUL[0] <= lon1 and lat0 <= SEOUL[1] <= lat1:
        print('NOTE: Seoul is already inside this map (control test) - widening anyway')
    lv = levels(I)

    # an empty tier-2 entry the file already uses (offset -1)
    empty2 = None
    for L, (dims, tbl) in enumerate(lv):
        for i1 in range(dims[0][0] * dims[0][1]):
            for i2 in range(dims[1][0] * dims[1][1]):
                e = t2_entry(I, lv, L, i1, i2)
                if e is not None and struct.unpack_from('<i', e, 0)[0] == -1:
                    empty2 = e
                    break
            if empty2: break
        if empty2: break
    if empty2 is None:
        empty2 = struct.pack('<iH', -1, 0)
    print('empty tier-2 entry', empty2.hex())

    newI = bytearray(I)
    moved = 0
    for L, (dims, tbl) in enumerate(lv):
        (n1x, n1y), (n2x, n2y) = dims[0], dims[1]
        N2X, N2Y = n2x * WX, n2y * WY        # total grid x WX, x WY; old tiles fit in top-tier cell (0,0)
        if n1x > WX or n1y > WY:
            sys.exit('ERROR: level %d top tier %dx%d does not fit' % (L, n1x, n1y))
        if N2X > 256 or N2Y > 256:
            sys.exit('ERROR: level %d tier 2 %dx%d too large' % (L, N2X, N2Y))
        # one new tier-2 table per top-tier cell
        new_t2 = {}
        for i1 in range(n1x * n1y):
            new_t2[i1] = bytearray(empty2 * (N2X * N2Y))
        any_data = [False] * (n1x * n1y)
        for y1 in range(n1y):
            for x1 in range(n1x):
                for y2 in range(n2y):
                    for x2 in range(n2x):
                        e = t2_entry(I, lv, L, y1 * n1x + x1, y2 * n2x + x2)
                        if e is None:
                            continue
                        gx, gy = x1 * n2x + x2, y1 * n2y + y2
                        j = gy * N2X + gx
                        new_t2[0][j * 6: j * 6 + 6] = e
                        any_data[0] = True
                        moved += struct.unpack_from('<i', e, 0)[0] != -1
        # first non-empty tier-1 entry is the template for cell 0 (keeps its file id byte)
        t1 = [bytes(I[tbl + i * 8: tbl + i * 8 + 8]) for i in range(n1x * n1y)]
        tmpl = next((e for e in t1 if struct.unpack_from('<i', e, 2)[0] != -1), None)
        for i1 in range(n1x * n1y):
            if i1 == 0 and any_data[0]:
                while len(newI) % 4:
                    newI += b'\0'
                off = len(newI) // 2
                newI += new_t2[0]
                e = bytearray(tmpl)
                struct.pack_into('<i', e, 2, off)
            else:
                if struct.unpack_from('<i', t1[i1], 2)[0] == -1:
                    e = bytearray(t1[i1])                      # was empty: keep as is
                else:
                    e = bytearray(t1[i1][:2] + struct.pack('<i', -1) + b'\0\0')   # data moved to cell 0
            newI[tbl + i1 * 8: tbl + i1 * 8 + 8] = e
        b = L * 0x14
        newI[b + 0x10] = N2X - 1
        newI[b + 0x11] = N2Y - 1
        print('level %d: top %dx%d kept, tier2 %dx%d -> %dx%d, tiers3/4 %s' % (L, n1x, n1y, n2x, n2y, N2X, N2Y, dims[2:]))
    while len(newI) % 4:
        newI += b'\0'
    if len(newI) // 2 > 0xffff:
        sys.exit('ERROR: index too large (%d bytes)' % len(newI))
    struct.pack_into('<H', newI, 0, len(newI) // 2)

    new_ioff = (size + 3) // 4 * 4
    print('copying', src, '->', dst)
    shutil.copyfile(src, dst)
    with open(dst, 'r+b') as f:
        f.seek(size)
        f.write(b'\0' * (new_ioff - size))
        f.write(newI)
        f.seek(0x80)
        f.write(struct.pack('<4i', lon0, lat0, lon0 + (lon1 - lon0) * WX, lat0 + (lat1 - lat0) * WY))
        f.seek(0x200)
        f.write(struct.pack('<I', new_ioff // 4))
        f.seek(0x204)
        f.write(struct.pack('<H', len(newI) // 2))

    # self-check: every old tile is found at the same place on the ground
    H2, I2, _ = load(dst)
    lv2 = levels(I2)
    a, b_, c, d = struct.unpack_from('<4i', H2, 0x80)
    n_ok = 0
    for L in range(NLEVELS):
        (n1x, n1y), (n2x, n2y), (n3x, n3y) = lv[L][0][:3]
        (m1x, m1y), (m2x, m2y), (m3x, m3y) = lv2[L][0][:3]
        assert (m1x, m1y, m3x, m3y) == (n1x, n1y, n3x, n3y) and lv[L][0][3] == lv2[L][0][3]
        assert abs((lon1 - lon0) / (n1x * n2x * n3x) - (c - a) / (m1x * m2x * m3x)) < 1e-6
        assert abs((lat1 - lat0) / (n1y * n2y * n3y) - (d - b_) / (m1y * m2y * m3y)) < 1e-6
        for y1 in range(n1y):
            for x1 in range(n1x):
                for y2 in range(n2y):
                    for x2 in range(n2x):
                        e = t2_entry(I, lv, L, y1 * n1x + x1, y2 * n2x + x2)
                        gx, gy = x1 * n2x + x2, y1 * n2y + y2
                        X1, X2, Y1, Y2 = gx // m2x, gx % m2x, gy // m2y, gy % m2y
                        e2 = t2_entry(I2, lv2, L, Y1 * m1x + X1, Y2 * m2x + X2)
                        if e is None:
                            assert e2 is None or struct.unpack_from('<i', e2, 0)[0] == -1
                        else:
                            assert e == e2, (L, x1, y1, x2, y2)
                            n_ok += 1
    assert a <= SEOUL[0] <= c and b_ <= SEOUL[1] <= d
    print('new bounds lon %.3f..%.3f  lat %.3f..%.3f (Seoul inside)' % (a / 360000, c / 360000, b_ / 360000, d / 360000))
    print('checked %d tier-2 entries, %d with data' % (n_ok, moved))
    print('OK - wide map ready:', dst)


if __name__ == '__main__':
    main()
