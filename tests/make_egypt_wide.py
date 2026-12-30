"""Grow the Egypt v1.1 map grid so Seoul (the unit's fixed start position) lies inside the map bounds.

The unit always starts drawing at Seoul (Navi_sd.inf default 127.03E 37.50N); if that point is outside the
hafp bbox the first draw fails and the watchdog reboots (tests Z3/Z5/Z7 vs Z6/Z8).
This keeps the south-west corner and the tile size, and multiplies the top-tier grid of every level by
WX (east) and WY (north). Egypt parcels keep their place; the new cells are empty.
Only the header bbox and the parcel index change; the new index is appended at the end of the copy.

Usage:  python make_egypt_wide.py "D:\\K3\\HM_LE_3D.hafp" "D:\\K3\\HM_LE_3D_W.hafp"
The source file is only read.
"""
import sys, shutil, struct

WX, WY = 4, 2                       # lon 16..144, lat 13.667..56.333 -> contains Seoul
OX, OY = 0, 0                       # where the old map sits in the new grid (in old-map widths/heights)
SEOUL = (127.03 * 360000, 37.50 * 360000)
NLEVELS = 7


def load(path):
    with open(path, 'rb') as f:
        data = f.read(0x240)
        hdr_size = ((struct.unpack_from('<I', data, 0x23c)[0] >> 8) + 0x11e) * 2
        f.seek(0)
        H = f.read(hdr_size)
        ioff = struct.unpack_from('<I', H, 0x200)[0] * 4
        isz = struct.unpack_from('<H', H, 0x204)[0] * 2
        f.seek(ioff)
        I = f.read(isz)
        size = f.seek(0, 2)
    return H, ioff, I, size


def levels(I):
    out = []
    for L in range(NLEVELS):
        b = L * 0x14
        dims = [(I[b + 0xe + 2 * k] + 1, I[b + 0xf + 2 * k] + 1) for k in range(4)]
        tbl = struct.unpack_from('<H', I, b + 0x1e)[0] * 2
        out.append((dims, tbl))
    return out


def t1_entry(I, lv, L, i1):
    dims, tbl = lv[L]
    return I[tbl + i1 * 8: tbl + i1 * 8 + 8]


def main():
    global WX, WY, OX, OY
    src, dst = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:               # test mode: WX WY OX OY
        WX, WY, OX, OY = (int(v) for v in sys.argv[3:7])
    H, ioff, I, size = load(src)
    if not H.startswith(b'FORMAT_VERSION_03.05.05'):
        sys.exit('ERROR: not a FORMAT_VERSION_03.05.05 hafp')
    lon0, lat0, lon1, lat1 = struct.unpack_from('<4i', H, 0x80)
    print('source bounds lon %.3f..%.3f  lat %.3f..%.3f' % (lon0 / 360000, lon1 / 360000, lat0 / 360000, lat1 / 360000))
    if len(sys.argv) <= 3 and lon0 <= SEOUL[0] <= lon1 and lat0 <= SEOUL[1] <= lat1:
        sys.exit('ERROR: Seoul is already inside this map - nothing to do')
    lv = levels(I)

    # empty top-tier entry: copy one the file already uses (t2 == -1), else a plain one
    empty = None
    for L, (dims, tbl) in enumerate(lv):
        for i1 in range(dims[0][0] * dims[0][1]):
            e = t1_entry(I, lv, L, i1)
            if struct.unpack_from('<i', e, 2)[0] == -1:
                empty = e
                break
        if empty:
            break
    if empty is None:
        empty = b'\x00\x00' + struct.pack('<i', -1) + b'\x00\x00'
    print('empty entry', empty.hex())

    newI = bytearray(I)
    for L, (dims, tbl) in enumerate(lv):
        (nx, ny) = dims[0]
        NX, NY = nx * WX, ny * WY
        if NX > 256 or NY > 256:
            sys.exit('ERROR: level %d top tier %dx%d too large' % (L, NX, NY))
        if len(newI) % 2:
            newI += b'\0'
        start = len(newI)
        tab = bytearray(empty * (NX * NY))
        for y in range(ny):
            for x in range(nx):
                j = (y + OY * ny) * NX + x + OX * nx
                tab[j * 8: j * 8 + 8] = t1_entry(I, lv, L, y * nx + x)
        newI += tab
        b = L * 0x14
        newI[b + 0xe] = NX - 1
        newI[b + 0xf] = NY - 1
        struct.pack_into('<H', newI, b + 0x1e, start // 2)
        if start // 2 > 0xffff:
            sys.exit('ERROR: index too large')
        print('level %d: top tier %dx%d -> %dx%d, tiers %s' % (L, nx, ny, NX, NY, dims[1:]))
    while len(newI) % 4:
        newI += b'\0'
    if len(newI) // 2 > 0xffff:
        sys.exit('ERROR: index too large (%d bytes)' % len(newI))
    # the index starts with its own size (u16 units), same value as the header field @0x204
    if struct.unpack_from('<H', I, 0)[0] == len(I) // 2:
        struct.pack_into('<H', newI, 0, len(newI) // 2)
        print('index size field: %#x -> %#x' % (len(I) // 2, len(newI) // 2))
    else:
        print('WARNING: index size field %#x differs from header %#x - left as is' % (struct.unpack_from('<H', I, 0)[0], len(I) // 2))

    new_ioff = (size + 3) // 4 * 4
    print('copying', src, '->', dst)
    shutil.copyfile(src, dst)
    with open(dst, 'r+b') as f:
        f.seek(size)
        f.write(b'\0' * (new_ioff - size))
        f.write(newI)
        f.seek(0x80)
        n0, a0 = lon0 - (lon1 - lon0) * OX, lat0 - (lat1 - lat0) * OY
        f.write(struct.pack('<4i', n0, a0, n0 + (lon1 - lon0) * WX, a0 + (lat1 - lat0) * WY))
        f.seek(0x200)
        f.write(struct.pack('<I', new_ioff // 4))
        f.seek(0x204)
        f.write(struct.pack('<H', len(newI) // 2))

    # self-check: every old top-tier entry is found at the same place in the new grid, new cells are empty
    H2, ioff2, I2, _ = load(dst)
    lv2 = levels(I2)
    n_used = 0
    for L in range(NLEVELS):
        (nx, ny), (NX, NY) = lv[L][0][0], lv2[L][0][0]
        assert lv[L][0][1:] == lv2[L][0][1:]
        for y in range(NY):
            for x in range(NX):
                e2 = t1_entry(I2, lv2, L, y * NX + x)
                if OX * nx <= x < (OX + 1) * nx and OY * ny <= y < (OY + 1) * ny:
                    e = t1_entry(I, lv, L, (y - OY * ny) * nx + x - OX * nx)
                    assert e == e2, (L, x, y)
                    n_used += struct.unpack_from('<i', e, 2)[0] != -1
                else:
                    assert e2 == empty, (L, x, y)
    # tier-2 tables are untouched and still addressed from the start of the index
    assert I2[0x98:len(I)] == I[0x98:]
    a, b_, c, d = struct.unpack_from('<4i', H2, 0x80)
    assert a <= SEOUL[0] <= c and b_ <= SEOUL[1] <= d
    # tile size unchanged on every level
    for L in range(NLEVELS):
        o, n = lv[L][0], lv2[L][0]
        w_old = (lon1 - lon0) / (o[0][0] * o[1][0] * o[2][0]); w_new = (c - a) / (n[0][0] * n[1][0] * n[2][0])
        h_old = (lat1 - lat0) / (o[0][1] * o[1][1] * o[2][1]); h_new = (d - b_) / (n[0][1] * n[1][1] * n[2][1])
        assert abs(w_old - w_new) < 1e-6 and abs(h_old - h_new) < 1e-6, L
    print('new bounds lon %.3f..%.3f  lat %.3f..%.3f (Seoul inside)' % (a / 360000, c / 360000, b_ / 360000, d / 360000))
    print('checked %d used top-tier cells' % n_used)
    print('OK - wide Egypt map ready:', dst)


if __name__ == '__main__':
    main()
