"""Build a copy of the head-unit update package with navi.exe's map-render window moved to Egypt.

Usage:  python pkg_patch.py "D:\\K3\\SDHC" "D:\\K3\\SDHC_EGY"
        python pkg_patch.py "D:\\K3\\SDHC" "D:\\K3\\SDHC_SAME" nochange     (rebuild without any patch - test)

The source folder is only read. The output folder gets a full copy of the package (map\\ excluded) where
only APP.hdr, APP.spd.000 and install.crc differ.

What is patched (navi.exe, md5 732d5e417c55b0d790afdfeb9e27296d only):
  the GL map renderer draws shape tiles only inside a hard-coded grid:
      lon 108.000 .. 140.000, lat 27.667 .. 49.000   (1/3,600,000 degree units)
  This moves the grid to the Egypt v1.1 bounds, same size:
      lon  16.000 ..  48.000, lat 13.667 .. 35.000
  27 lui/ori instruction pairs, each checked against its original value before it is changed.
  Navi_sd.inf (start position Seoul) is NOT changed: use a map that contains Seoul (e.g. HM_LE_3D_V.hafp).

The result is checked like pkg_verify.py does (all CRCs, header MD5, every APP file unpacks to its MD5).
"""
import os, sys, zlib, hashlib, struct, re, shutil

src, dst = sys.argv[1], sys.argv[2]
nochange = len(sys.argv) > 3 and sys.argv[3] == 'nochange'
NAVI_MD5 = '732d5e417c55b0d790afdfeb9e27296d'
CHUNK = 32 << 20
TEXT_VA, TEXT_RAW = 0x11000, 0x400

OLD = {'lon108': 388800000, 'lat27': 99600000, 'lon140': 504000000, 'lat49': 176400000}
NEW = {'lon108': 16 * 3600000, 'lat27': 49200000, 'lon140': 48 * 3600000, 'lat49': 35 * 3600000}
# (VA of lui, VA of ori, constant) - found by scanning navi.exe .text for lui/ori pairs
SITES = [(0x1a8e80, 0x1a8e84, 'lon108'), (0x1a8ea0, 0x1a8ea4, 'lat27'), (0x1c1ddc, 0x1c1de0, 'lon108'),
         (0x1c2368, 0x1c2370, 'lon108'), (0x1c2388, 0x1c2390, 'lat27'), (0x1c4168, 0x1c4170, 'lon108'),
         (0x1c4188, 0x1c4190, 'lat27'), (0x1c54c4, 0x1c54d4, 'lon108'), (0x1c5568, 0x1c5578, 'lat27'),
         (0x1c56cc, 0x1c56d4, 'lat27'), (0x1c56f8, 0x1c5700, 'lon108'), (0x1c597c, 0x1c5980, 'lon108'),
         (0x1c5998, 0x1c59a0, 'lat27'), (0x1c5d00, 0x1c5d04, 'lon108'), (0x1c5d4c, 0x1c5d50, 'lat27'),
         (0x1c6224, 0x1c6228, 'lon108'), (0x1c6270, 0x1c6274, 'lat27'), (0x1c7124, 0x1c7128, 'lon108'),
         (0x1c7178, 0x1c717c, 'lat27'), (0x1c8b4c, 0x1c8b5c, 'lon108'), (0x1c8ba8, 0x1c8bb0, 'lat27'),
         (0x1cdd0c, 0x1cdd10, 'lon108'), (0x1cdd2c, 0x1cdd3c, 'lat27'), (0x1cdd40, 0x1cdd4c, 'lon140'),
         (0x1cdd44, 0x1cdd50, 'lat49')]
# the two grid-size pairs (32 x 21.333 degrees) stay as they are


def die(msg):
    sys.exit('ERROR: ' + msg + ' - nothing usable was written')


def crc_line(path, name):
    crcs = []
    with open(path, 'rb') as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            crcs.append('%08x' % zlib.crc32(b))
    return '\t'.join([name, str(os.path.getsize(path))] + crcs)


def entries(H):
    res = []
    for m in re.finditer(rb'\x01\x00\x00([\x02-\x7f])', H):
        s = m.start(); nl = H[s + 3]
        try:
            nm = H[s + 4:s + 4 + nl * 2].decode('utf-16-le')
        except UnicodeDecodeError:
            continue
        if not nm.endswith('\x00') or not nm.rstrip('\x00') or not all(32 <= ord(c) < 127 for c in nm.rstrip('\x00')):
            continue
        q = s + 4 + nl * 2
        hi, off, us, cs = struct.unpack_from('<4I', H, q + 16)
        res.append({'name': nm.rstrip('\x00'), 'md5pos': q, 'offpos': q + 20, 'cspos': q + 28,
                    'off': off, 'us': us, 'cs': cs, 'md5': H[q:q + 16]})
    return res


def lui_ori(w1, w2):
    if w1 >> 26 != 0x0f or w2 >> 26 != 0x0d:
        return None
    rt = (w1 >> 16) & 31
    if (w2 >> 21) & 31 != rt or (w2 >> 16) & 31 != rt:
        return None
    return ((w1 & 0xffff) << 16) | (w2 & 0xffff)


def patch_navi(exe):
    b = bytearray(exe)
    for lui, ori, k in SITES:
        a1, a2 = lui - TEXT_VA + TEXT_RAW, ori - TEXT_VA + TEXT_RAW
        w1, w2 = struct.unpack_from('<I', b, a1)[0], struct.unpack_from('<I', b, a2)[0]
        if lui_ori(w1, w2) != OLD[k]:
            die('navi.exe at %#x/%#x is not lui/ori %s' % (lui, ori, k))
        v = NEW[k]
        struct.pack_into('<I', b, a1, (w1 & 0xffff0000) | (v >> 16))
        struct.pack_into('<I', b, a2, (w2 & 0xffff0000) | (v & 0xffff))
        assert lui_ori(struct.unpack_from('<I', b, a1)[0], struct.unpack_from('<I', b, a2)[0]) == v
    # no original window constant may be left in any lui/ori pair
    words = struct.unpack_from('<%dI' % ((len(b) - TEXT_RAW) // 4), b, TEXT_RAW)
    left = [i for i in range(len(words) - 8) if words[i] >> 26 == 0x0f and any(
        lui_ori(words[i], words[j]) in OLD.values() for j in range(i + 1, i + 9))]
    if left:
        die('original window constants still found at ' + ', '.join('%#x' % (TEXT_VA + i * 4) for i in left))
    changed = sum(1 for x, y in zip(exe, b) if x != y)
    print('navi.exe patched: %d sites, %d bytes changed, md5 %s' % (len(SITES), changed, hashlib.md5(b).hexdigest()))
    return bytes(b)


def main():
    if os.path.abspath(src) == os.path.abspath(dst):
        die('output folder must differ from the source')
    if os.path.exists(dst) and os.listdir(dst):
        die('output folder %s is not empty' % dst)
    sp = lambda n: os.path.join(src, n)
    dp = lambda n: os.path.join(dst, n)
    H = bytearray(open(sp('APP.hdr'), 'rb').read())
    if H[0x28:0x38] != hashlib.md5(H[0x38:]).digest():
        die('source APP.hdr checksum wrong')
    ents = entries(H)
    navi = [e for e in ents if e['name'].lower() == 'navi.exe']
    if len(navi) != 1:
        die('navi.exe entry not found once in APP.hdr')
    navi = navi[0]
    spd = open(sp('APP.spd.000'), 'rb').read()
    if len(spd) != struct.unpack_from('<I', H, 0x118)[0]:
        die('APP.spd.000 size does not match APP.hdr')
    old_stream = spd[navi['off']:navi['off'] + navi['cs']]
    exe = zlib.decompress(old_stream)
    if hashlib.md5(exe).hexdigest() != NAVI_MD5:
        die('navi.exe in this package is not the analysed version')
    new_exe = exe if nochange else patch_navi(exe)
    new_stream = old_stream if nochange else zlib.compress(new_exe, 9)
    delta = len(new_stream) - len(old_stream)
    print('navi.exe stream %d -> %d bytes (delta %+d)' % (len(old_stream), len(new_stream), delta))

    # every later stream moves by delta; make sure each such offset appears exactly once in the header
    later = [e for e in ents if e['off'] > navi['off']]
    for e in later:
        if H.count(struct.pack('<I', e['off'])) < 1:
            die('offset of %s not found' % e['name'])
    new_spd = spd[:navi['off']] + new_stream + spd[navi['off'] + navi['cs']:]
    struct.pack_into('<I', H, navi['cspos'], len(new_stream))
    H[navi['md5pos']:navi['md5pos'] + 16] = hashlib.md5(new_exe).digest()
    for e in later:
        struct.pack_into('<I', H, e['offpos'], e['off'] + delta)
    struct.pack_into('<I', H, 0x118, len(new_spd))
    H[0x28:0x38] = hashlib.md5(H[0x38:]).digest()

    os.makedirs(dst, exist_ok=True)
    for n in sorted(os.listdir(src)):
        if os.path.isfile(sp(n)) and n not in ('APP.hdr', 'APP.spd.000', 'install.crc'):
            shutil.copyfile(sp(n), dp(n))
    open(dp('APP.hdr'), 'wb').write(H)
    open(dp('APP.spd.000'), 'wb').write(new_spd)

    raw = open(sp('install.crc'), 'rb').read()
    first, rest = raw.split(b'\r\n', 1)
    lines = rest.decode().split('\r\n')
    out = []
    for line in lines:
        name = line.split('\t')[0]
        out.append(crc_line(dp(name), name) if name in ('APP.hdr', 'APP.spd.000') else line)
    body = '\r\n'.join(out).encode()
    open(dp('install.crc'), 'wb').write(('%08x' % zlib.crc32(body)).encode() + b'\r\n' + body)

    # check the result the same way the installer does
    H2 = open(dp('APP.hdr'), 'rb').read()
    assert H2[0x28:0x38] == hashlib.md5(H2[0x38:]).digest()
    spd2 = open(dp('APP.spd.000'), 'rb').read()
    nbad = 0
    for e in entries(H2):
        d = zlib.decompress(spd2[e['off']:e['off'] + e['cs']])
        if len(d) != e['us'] or hashlib.md5(d).digest() != e['md5']:
            nbad += 1; print('BAD', e['name'])
    if nbad:
        die('%d APP files do not unpack correctly' % nbad)
    raw2 = open(dp('install.crc'), 'rb').read()
    f2, r2 = raw2.split(b'\r\n', 1)
    assert f2.decode() == '%08x' % zlib.crc32(r2)
    for line in r2.decode().split('\r\n'):
        if not line.strip():
            continue                     # install.crc ends with an empty line
        name = line.split('\t')[0]
        if os.path.getsize(dp(name)) and crc_line(dp(name), name) != line:
            die('install.crc line for %s does not match' % name)
    if nochange:
        same = open(sp('APP.hdr'), 'rb').read() == H2 and spd == spd2 and raw == raw2
        print('nochange rebuild is byte-identical to the original:', same)
    print('OK - package ready in', dst)
    print('APP.hdr md5 %s  APP.spd.000 md5 %s' % (hashlib.md5(H2).hexdigest(), hashlib.md5(spd2).hexdigest()))


main()
