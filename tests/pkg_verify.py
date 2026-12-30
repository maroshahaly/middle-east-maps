"""Check that we understand every checksum of the head-unit update package (read-only).

Usage:  python pkg_verify.py "D:\\K3\\SDHC"
        python pkg_verify.py "D:\\K3\\SDHC" quick     (skip unpacking every APP file)

It checks, without changing anything:
  1. install.md5 = MD5 of install.exe
  2. install.crc line 1 = CRC32 of the rest of install.crc
  3. every install.crc line: file size and CRC32 of each 32 MiB chunk of the file
  4. every *.hdr: magic, version 20090316, size field, MD5 at 0x28 of bytes 0x38..end
  5. APP.hdr file table: every file's zlib stream in APP.spd.000 unpacks to the stored size and MD5
If everything prints OK, a rebuilt package made the same way will pass the same checks.
"""
import os, sys, zlib, hashlib, struct, re

CHUNK = 32 << 20
root = sys.argv[1]
quick = len(sys.argv) > 2 and sys.argv[2] == 'quick'
bad = 0


def say(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(('OK   ' if ok else 'FAIL ') + msg)


def crc_chunks(path):
    res = []
    with open(path, 'rb') as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            res.append('%08x' % zlib.crc32(b))
    return res


p = lambda n: os.path.join(root, n)

# 1
md5f = open(p('install.md5'), 'rb').read().hex()
say(md5f == hashlib.md5(open(p('install.exe'), 'rb').read()).hexdigest(), 'install.md5 = MD5(install.exe)')

# 2, 3
raw = open(p('install.crc'), 'rb').read()
first, rest = raw.split(b'\r\n', 1)
say(first.decode().lower() == '%08x' % zlib.crc32(rest), 'install.crc line 1 = CRC32 of the rest')
for line in rest.decode().split('\r\n'):
    if not line.strip():
        continue
    parts = line.split('\t')
    name, size, crcs = parts[0], int(parts[1]), [c.lower() for c in parts[2:]]
    if not os.path.exists(p(name)):
        say(False, 'install.crc lists %s but it is missing' % name)
        continue
    real = os.path.getsize(p(name))
    got = crc_chunks(p(name)) if size else []
    say(real == size and got == crcs, 'install.crc %-18s size %d, %d chunk CRC(s)' % (name, size, len(crcs)))

# 4
for n in sorted(os.listdir(root)):
    if not n.lower().endswith('.hdr'):
        continue
    H = open(p(n), 'rb').read()
    ok = (H[:25] == b'HACO STDAVN UPGRADE IMAGE' and struct.unpack_from('<I', H, 0x20)[0] == 20090316
          and struct.unpack_from('<I', H, 0x24)[0] == len(H) and H[0x28:0x38] == hashlib.md5(H[0x38:]).digest())
    say(ok, '%-14s magic, version, size, header MD5' % n)

# 5
H = open(p('APP.hdr'), 'rb').read()
spd = p('APP.spd.000')
ents = []
for m in re.finditer(rb'\x01\x00\x00([\x02-\x7f])', H):
    s = m.start(); nl = H[s + 3]
    try:
        nm = H[s + 4:s + 4 + nl * 2].decode('utf-16-le')
    except UnicodeDecodeError:
        continue
    if not nm.endswith('\x00') or not nm.rstrip('\x00') or not all(32 <= ord(c) < 127 for c in nm.rstrip('\x00')):
        continue
    q = s + 4 + nl * 2
    md5 = H[q:q + 16]
    hi, off, us, cs = struct.unpack_from('<4I', H, q + 16)
    ents.append((nm.rstrip('\x00'), off, us, cs, md5))
ents.sort(key=lambda e: e[1])
if not os.path.exists(spd):
    print('APP.spd.000 missing - stopping'); print('done, %d problem(s)' % bad); sys.exit()
total = os.path.getsize(spd)
print('APP.hdr: %d files found, header count field %d, spd size field %d, real spd size %d'
      % (len(ents), struct.unpack_from('<I', H, 0x104)[0], struct.unpack_from('<I', H, 0x118)[0], total))
say(struct.unpack_from('<I', H, 0x118)[0] == total, 'APP.hdr spd size field @0x118')
say(ents[-1][1] + ents[-1][3] == total, 'last stream ends at the end of APP.spd.000')
gaps = [(a[0], b[0], b[1] - a[1] - a[3]) for a, b in zip(ents, ents[1:]) if b[1] != a[1] + a[3]]
for g in gaps:
    print('     gap after %s before %s: %d bytes' % g)
# unknown field @0x110 - try a few guesses
f110 = struct.unpack_from('<I', H, 0x110)[0]
crc_all = 0; h = hashlib.md5()
with open(spd, 'rb') as f:
    while True:
        b = f.read(1 << 22)
        if not b:
            break
        crc_all = zlib.crc32(b, crc_all)
print('     field @0x110 = %08x, CRC32(APP.spd.000) = %08x, sum usize = %08x'
      % (f110, crc_all, sum(e[2] for e in ents)))
if not quick:
    nbad = 0
    with open(spd, 'rb') as f:
        for nm, off, us, cs, md5 in ents:
            f.seek(off)
            try:
                data = zlib.decompress(f.read(cs))
            except zlib.error:
                data = b''
            if len(data) != us or hashlib.md5(data).digest() != md5:
                nbad += 1
                print('FAIL APP %s' % nm)
    say(nbad == 0, 'APP.spd.000: all %d files unpack to their size and MD5' % len(ents))
    ok = [e for e in ents if e[0].lower() == 'navi.exe']
    if ok:
        with open(spd, 'rb') as f:
            f.seek(ok[0][1]); c = f.read(ok[0][3])
        for lvl in range(1, 10):
            if zlib.compress(zlib.decompress(c), lvl) == c:
                print('     navi.exe stream = zlib level %d (byte-identical recompression possible)' % lvl)
                break
        else:
            print('     navi.exe stream is not reproduced by Python zlib levels 1-9')
print('done, %d problem(s)' % bad)
