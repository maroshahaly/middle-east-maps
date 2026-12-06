"""Print the header and index start of one or more .hafp files as hex, so they can be compared.

Usage:  python hdrdump.py "D:\\K3\\SDHC\\map\\KOR_G30\\HM_LE_3d.hafp" "D:\\K3\\HM_LE_3D_W.hafp"
Only reads the files.
"""
import sys, struct

for path in sys.argv[1:]:
    with open(path, 'rb') as f:
        h = f.read(0x240)
        hdr = ((struct.unpack_from('<I', h, 0x23c)[0] >> 8) + 0x11e) * 2
        f.seek(0)
        H = f.read(hdr)
        ioff = struct.unpack_from('<I', H, 0x200)[0] * 4
        f.seek(ioff)
        I = f.read(0xa0)
    print('==', path.split('\\')[-1], 'hdr', hex(hdr), 'index@', hex(ioff))
    for name, buf, a, b in (('H', H, 0x80, 0x248), ('I', I, 0, 0xa0)):
        for o in range(a, b, 32):
            print('%s%03x %s' % (name, o, buf[o:o + 32].hex()))
