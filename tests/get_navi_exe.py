"""Find navi.exe inside the head-unit update package (*.hdr + *.spd.000 ...) and save it unpacked.

Usage:  python get_navi_exe.py "D:\\K3\\SDHC" "D:\\K3\\navi_out"
        python get_navi_exe.py "D:\\K3\\SDHC" "D:\\K3\\app_out" all   (every .exe/.dll/.xml/.inf/.ini/.txt in the package)
        python get_navi_exe.py "D:\\K3\\SDHC" "D:\\K3\\res_out" ext:mst,iaf   (only these extensions)
Only reads the package; writes navi.exe (and other found .exe/.dll/.inf named *navi*) to the output folder.
"""
import os, sys, zlib, glob, re

root, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
WANT = ('navi.exe', 'navi_sd.inf', 'mnsearch_dll.dll', 'auxmath.dll')


class Parts:
    """The .spd.000/.001/... parts read as one stream."""
    def __init__(self, base):
        self.files = sorted(glob.glob(glob.escape(base) + '.[0-9][0-9][0-9]'))
        self.sizes = [os.path.getsize(f) for f in self.files]
        self.total = sum(self.sizes)

    def read(self, off, n):
        res = b''
        for f, s in zip(self.files, self.sizes):
            if off < s and n > 0:
                with open(f, 'rb') as fh:
                    fh.seek(off)
                    b = fh.read(min(n, s - off))
                res += b; n -= len(b); off = 0
            else:
                off -= s
        return res


def unpack(parts, off, limit=60_000_000):
    head = parts.read(off, 2)
    if len(head) < 2 or head[0] & 0x0f != 8 or (head[0] << 8 | head[1]) % 31:
        return None
    d = zlib.decompressobj()
    res = bytearray(); pos = off
    while len(res) < limit and not d.eof:
        chunk = parts.read(pos, 1 << 20)
        if not chunk:
            break
        pos += len(chunk)
        try:
            res += d.decompress(chunk)
        except zlib.error:
            return None
    return bytes(res) if d.eof else None


found = 0
for hdr in glob.glob(os.path.join(root, '**', '*.hdr'), recursive=True):
    base = hdr[:-4] + '.spd'
    parts = Parts(base)
    if not parts.files:
        continue
    H = open(hdr, 'rb').read()
    wants = WANT
    exts = ('exe', 'dll', 'xml', 'inf', 'ini', 'txt')
    if len(sys.argv) > 3 and sys.argv[3].startswith('ext:'):
        exts = tuple(sys.argv[3][4:].lower().split(','))
    if len(sys.argv) > 3 and (sys.argv[3] == 'all' or sys.argv[3].startswith('ext:')):
        wants = sorted({m.group(0).decode('utf-16-le').lower() for m in
                        re.finditer(rb'(?:[A-Za-z0-9_\-]\x00){1,60}\.\x00(?:(?:[A-Za-z]\x00){3})', H)
                        if m.group(0).decode('utf-16-le').lower().rsplit('.', 1)[1] in exts})
        print(len(wants), 'names in', os.path.basename(hdr))
    for want in wants:
        low = H.lower()
        name16 = want.encode('utf-16-le')
        i = low.find(name16)
        while i >= 0:
            # the entry continues after the name: try every 4-byte value nearby as offset / size
            vals = [int.from_bytes(H[j:j + 4], 'little') for j in range(i, min(i + 400, len(H) - 4))]
            sizes = set(vals)
            for a in sorted(set(vals)):
                if a >= parts.total:
                    continue
                data = unpack(parts, a)
                if data and len(data) in sizes:
                    p = os.path.join(out, want)
                    open(p, 'wb').write(data)
                    print('saved', p, len(data), 'bytes (from', os.path.basename(base), ')')
                    found += 1
                    break
            i = low.find(name16, i + 2)
print('done,', found, 'file(s) saved' if found else 'nothing found - send the list: dir /s *.hdr *.spd*')
