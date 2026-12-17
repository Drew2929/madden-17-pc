"""Madden 17 (PS4) team logo swapper for qkl_interface.ast.

usage:  python logo_swap.py <qkl_interface.ast in> <logo folder> <qkl_interface.ast out>

Put one PNG per team in the logo folder, named by the team code below
(e.g. LAC.png, LAR.png, WAS.png).  Transparent background works best.
Each PNG replaces 4 menu images: color 256, color 128, white 256, white 128.
Only teams with a PNG are touched.  Optional TEAM_white.png sets the
white (outline) version; otherwise a white silhouette is made from TEAM.png.  The output pack is the same size as the
input and every replaced stream keeps its exact compressed size, so the pack's
table of contents does not change.

Pure Python (PIL is used if installed, but not required).
"""
import sys, os, struct, zlib

# Team order = TEAM table TGID 1..32 (Madden 17 order)
TEAMS = ['CHI','CIN','BUF','DEN','CLE','TB','ARI','LAC','KC','IND','DAL','MIA',
         'PHI','ATL','SF','NYG','JAX','NYJ','DET','GB','CAR','NE','LV','LAR',
         'BAL','WAS','NO','SEA','PIT','TEN','MIN','HOU']
ALIASES = {'SD':'LAC','OAK':'LV','LA':'LAR','STL':'LAR'}

C256 = '054bc024 054be404 054bfbe4 054c1e34 054c3bb4 054c6944 054caa5c 054cc614 054ce46c 054d0394 054d26d4 054d3ea4 054d7594 054d9df4 054dc41c 054de99c 054dff2c 054e324c 054e51a4 054e78a4 054e9554 054eb6fc 054ed0ac 054ef6ac 054f1a94 054f3f04 054f6ac4 054f91ec 054fa78c 054fc9bc 054ff584 055020dc'
W256 = '05877bb8 05878918 058797b8 0587a820 0587b418 0587c9b8 0587e4b8 0587f470 0587ff90 05881370 058822e0 05883200 05884750 05885a98 058871a8 058886d0 05888c48 0588a728 0588b858 0588c950 0588d760 0588e468 0588f120 05890890 05891d18 05892e58 05894960 05895b70 058967c0 05897aa8 05899550 0589acf8'
C128 = '055ab494 055ac29c 055acd44 055adb24 055ae624 055af624 055b0c5c 055b1774 055b22bc 055b2edc 055b3d3c 055b4784 055b5ac4 055b6924 055b770c 055b8594 055b8ecc 055ba194 055baea4 055bbcf4 055bc8b4 055bd54c 055bdf44 055bee64 055bfc6c 055c0924 055c197c 055c278c 055c3024 055c3ea4 055c4f04 055c5e54'
W128 = '0589e410 0589ea10 0589f100 0589f810 0589fd98 058a05f8 058a1058 058a1718 058a1c18 058a24b0 058a2b88 058a3220 058a3b80 058a43d0 058a4d68 058a56d0 058a59f0 058a64a8 058a6cd8 058a7428 058a7af8 058a80b8 058a8650 058a9088 058a9908 058aa010 058aab28 058ab268 058ab7d0 058ac090 058acb58 058ad448'
SLOTS = [(256, False, C256), (128, False, C128), (256, True, W256), (128, True, W128)]

# ---------------------------------------------------------------- PNG in
def load_png(path):
    """-> (w, h, list of (r,g,b,a))"""
    try:
        from PIL import Image
        im = Image.open(path).convert('RGBA')
        return im.width, im.height, list(im.getdata()) if not hasattr(im,'get_flattened_data') else list(im.get_flattened_data())
    except ImportError:
        pass
    d = open(path, 'rb').read()
    assert d[:8] == b'\x89PNG\r\n\x1a\n', 'not a PNG'
    p = 8; idat = b''; pal = []; trns = b''
    while p < len(d):
        n, t = struct.unpack('>I4s', d[p:p+8]); c = d[p+8:p+8+n]; p += 12 + n
        if t == b'IHDR':
            w, h, bd, ct, _, _, il = struct.unpack('>IIBBBBB', c)
        elif t == b'PLTE':
            pal = [tuple(c[i:i+3]) for i in range(0, n, 3)]
        elif t == b'tRNS': trns = c
        elif t == b'IDAT': idat += c
    if bd != 8 or il: raise ValueError(path + ': save it as an 8-bit, non-interlaced PNG')
    ch = {0:1, 2:3, 3:1, 4:2, 6:4}[ct]
    raw = zlib.decompress(idat); stride = w * ch
    out = bytearray(); prev = bytearray(stride); i = 0
    for y in range(h):
        f = raw[i]; line = bytearray(raw[i+1:i+1+stride]); i += 1 + stride
        for x in range(stride):
            a = line[x-ch] if x >= ch else 0; b = prev[x]; c2 = prev[x-ch] if x >= ch else 0
            if f == 1: line[x] = (line[x] + a) & 255
            elif f == 2: line[x] = (line[x] + b) & 255
            elif f == 3: line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                pp = a + b - c2; pa, pb, pc = abs(pp-a), abs(pp-b), abs(pp-c2)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c2)
                line[x] = (line[x] + pr) & 255
        out += line; prev = line
    px = []
    for k in range(w * h):
        s = out[k*ch:(k+1)*ch]
        if ct == 6: px.append(tuple(s))
        elif ct == 2: px.append((s[0], s[1], s[2], 255))
        elif ct == 0: px.append((s[0], s[0], s[0], 255))
        elif ct == 4: px.append((s[0], s[0], s[0], s[1]))
        else:
            r, g, b = pal[s[0]]; a = trns[s[0]] if s[0] < len(trns) else 255
            px.append((r, g, b, a))
    return w, h, px

def fit_square(w, h, px, size, margin=0.09):
    """Scale to fit size x size (keep aspect, centered, transparent pad).
    Area-averaged with premultiplied alpha."""
    inner = size * (1 - 2 * margin)
    s = inner / max(w, h)
    ow, oh = max(1, round(w * s)), max(1, round(h * s))
    ox, oy = (size - ow) // 2, (size - oh) // 2
    out = [(0, 0, 0, 0)] * (size * size)
    for y in range(oh):
        y0 = y * h / oh; y1 = (y + 1) * h / oh
        ys = range(int(y0), max(int(y0) + 1, min(h, int(-(-y1 // 1)))))
        for x in range(ow):
            x0 = x * w / ow; x1 = (x + 1) * w / ow
            xs = range(int(x0), max(int(x0) + 1, min(w, int(-(-x1 // 1)))))
            R = G = B = A = n = 0
            for yy in ys:
                row = yy * w
                for xx in xs:
                    r, g, b, a = px[row + xx]
                    R += r * a; G += g * a; B += b * a; A += a; n += 1
            if A:
                out[(oy + y) * size + ox + x] = (R // A, G // A, B // A, A // n)
    return out

# ---------------------------------------------------------------- DXT5
def _c565(r, g, b): return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
def _rgb(c):
    r = (c >> 11) & 31; g = (c >> 5) & 63; b = c & 31
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))

def _alpha_block(al):
    a0, a1 = max(al), min(al)
    if a0 == a1:
        return bytes([a0, a1]) + b'\0' * 6
    pal = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    bits = 0
    for k, a in enumerate(al):
        best = min(range(8), key=lambda i: abs(pal[i] - a))
        bits |= best << (3 * k)
    return bytes([a0, a1]) + bits.to_bytes(6, 'little')

def _color_block(pix):
    vis = [p for p in pix if p[3] > 8] or pix
    # endpoints = extremes along the principal (max-range) axis
    rs = [p[0] for p in vis]; gs = [p[1] for p in vis]; bs = [p[2] for p in vis]
    ax = max((max(rs) - min(rs), 0), (max(gs) - min(gs), 1), (max(bs) - min(bs), 2))[1]
    hi = max(vis, key=lambda p: (p[ax], p[0] + p[1] + p[2]))
    lo = min(vis, key=lambda p: (p[ax], p[0] + p[1] + p[2]))
    c0, c1 = _c565(*hi[:3]), _c565(*lo[:3])
    if c0 < c1: c0, c1 = c1, c0
    if c0 == c1:
        return struct.pack('<HHI', c0, c1, 0)
    e0, e1 = _rgb(c0), _rgb(c1)
    pal = [e0, e1,
           tuple((2 * a + b) // 3 for a, b in zip(e0, e1)),
           tuple((a + 2 * b) // 3 for a, b in zip(e0, e1))]
    idx = 0
    for k, p in enumerate(pix):
        best = min(range(4), key=lambda i: (pal[i][0]-p[0])**2 + (pal[i][1]-p[1])**2 + (pal[i][2]-p[2])**2)
        idx |= best << (2 * k)
    return struct.pack('<HHI', c0, c1, idx)

def simplify(px, ncolors):
    """Flatten to a few colors (cleans scan/JPEG noise so it compresses like
    the original art). Alpha snapped to 0/255 except a thin edge."""
    out = []
    # median-cut-lite: bucket colors on a coarse grid, keep the most used
    from collections import Counter
    q = lambda p: (p[0] >> 4, p[1] >> 4, p[2] >> 4)
    cnt = Counter(q(p) for p in px if p[3] > 128)
    sums = {}
    for p in px:
        if p[3] > 128:
            k = q(p); s = sums.setdefault(k, [0, 0, 0, 0]); s[0] += p[0]; s[1] += p[1]; s[2] += p[2]; s[3] += 1
    pal = [tuple(v // sums[k][3] for v in sums[k][:3]) for k, _ in cnt.most_common(ncolors)] or [(0, 0, 0)]
    cache = {}
    for p in px:
        if p[3] < 40:
            out.append((0, 0, 0, 0)); continue
        k = q(p)
        c = cache.get(k)
        if c is None:
            c = min(pal, key=lambda c: (c[0]-p[0])**2 + (c[1]-p[1])**2 + (c[2]-p[2])**2); cache[k] = c
        out.append((c[0], c[1], c[2], 255 if p[3] > 200 else 128))
    return out

def encode_dxt5(px, size):
    out = bytearray()
    for by in range(0, size, 4):
        for bx in range(0, size, 4):
            blk = [px[(by + y) * size + bx + x] for y in range(4) for x in range(4)]
            out += _alpha_block([p[3] for p in blk])
            out += _color_block(blk)
    return bytes(out)

def decode_dxt5(data, size):
    px = [None] * (size * size); o = 0
    for by in range(0, size, 4):
        for bx in range(0, size, 4):
            a0, a1 = data[o], data[o+1]; ab = int.from_bytes(data[o+2:o+8], 'little')
            ap = [a0, a1] + ([((7-i)*a0 + i*a1)//7 for i in range(1, 7)] if a0 > a1 else
                             [((5-i)*a0 + i*a1)//5 for i in range(1, 5)] + [0, 255])
            c0, c1, idx = struct.unpack_from('<HHI', data, o + 8); o += 16
            e0, e1 = _rgb(c0), _rgb(c1)
            cp = [e0, e1, tuple((2*a+b)//3 for a, b in zip(e0, e1)), tuple((a+2*b)//3 for a, b in zip(e0, e1))]
            for k in range(16):
                c = cp[(idx >> (2*k)) & 3]; a = ap[(ab >> (3*k)) & 7]
                px[(by + k // 4) * size + bx + k % 4] = (c[0], c[1], c[2], a)
    return px

# ---------------------------------------------------------------- exact-size zlib
def zlib_exact(raw, target):
    """zlib stream of exactly `target` bytes that inflates to `raw`.
    Body is deflated; the last n bytes go in a final stored block, and n is
    searched so the total matches."""
    adler = struct.pack('>I', zlib.adler32(raw) & 0xffffffff)
    full = zlib.compress(raw, 9)
    if len(full) > target:
        return None
    best = None
    for lvl in (9, 8, 7, 6, 5, 4, 3, 2, 1):
        lo, hi = 0, min(len(raw), 65535)
        def build(n):
            c = zlib.compressobj(lvl, zlib.DEFLATED, -15, 9)
            body = c.compress(raw[:len(raw) - n]) + c.flush(zlib.Z_SYNC_FLUSH)
            tail = raw[len(raw) - n:]
            return b'\x78\xda' + body + b'\x01' + struct.pack('<HH', n, n ^ 0xffff) + tail + adler
        # size grows ~1 byte per stored byte; walk n from estimate
        n = max(0, target - len(build(0)))
        for _ in range(4000):
            if n > hi: break
            s = build(n)
            if len(s) == target: return s
            if len(s) < target: n += max(1, (target - len(s)) // 2)
            else: n -= 1 if n > 0 else 0; best = s; break
        # fine scan around
        for m in range(max(0, n - 40), min(hi, n + 40) + 1):
            s = build(m)
            if len(s) == target: return s
    return None

def stream_info(d, off):
    z = zlib.decompressobj()
    raw = z.decompress(d[off:off + 4_000_000])
    return raw, 4_000_000 - len(z.unused_data) if z.eof else None

# ---------------------------------------------------------------- main
def main():
    if len(sys.argv) != 4:
        print(__doc__); sys.exit(1)
    src, folder, dst = sys.argv[1:]
    d = bytearray(open(src, 'rb').read())
    assert d[:8] == b'BGFA1.05', 'not a Madden AST pack'
    files = {}
    for fn in os.listdir(folder):
        b, e = os.path.splitext(fn)
        if e.lower() != '.png': continue
        if b.upper().endswith('_WHITE'): continue
        code = ALIASES.get(b.upper(), b.upper())
        if code in TEAMS: files[code] = os.path.join(folder, fn)
        else: print('skip (unknown team code):', fn)
    if not files:
        print('no team PNGs found in', folder); sys.exit(1)
    bad = 0
    for code, path in sorted(files.items()):
        t = TEAMS.index(code)
        w, h, px = load_png(path)
        print(f'{code}: {os.path.basename(path)} {w}x{h}')
        wpath = next((os.path.join(folder, f) for f in os.listdir(folder)
                      if os.path.splitext(f)[0].upper() in (code + '_WHITE', os.path.splitext(os.path.basename(path))[0].upper() + '_WHITE')), None)
        wimg = load_png(wpath) if wpath else None
        for size, white, offs in SLOTS:
            off = int(offs.split()[t], 16)
            raw, csize = stream_info(d, off)
            assert csize and raw[:4] == b'DDS ' and raw[84:88] == b'DXT5' and len(raw) == 128 + size * size, \
                f'unexpected data at {off:#x} (wrong pack version?)'
            if white and wimg:
                img = fit_square(*wimg, size)
            else:
                img = fit_square(w, h, px, size)
                if white:
                    img = [(255, 255, 255, p[3]) for p in img]
            z = None
            for nc in (None, 24, 16, 10, 6, 4):
                im2 = img if nc is None else simplify(img, nc)
                dds = raw[:128] + encode_dxt5(im2, size)
                z = zlib_exact(dds, csize)
                if z is not None:
                    break
            if z is not None and nc:
                print(f'   ({nc} colors to fit)', end='')
            if z is None:
                print(f'   {size} {"white" if white else "color"}: too detailed to fit ({len(zlib.compress(dds, 9))} > {csize} bytes) - kept original')
                bad += 1
                continue
            assert zlib.decompress(z) == dds and len(z) == csize
            d[off:off + csize] = z
            print(f'   {size} {"white" if white else "color"}: ok')
    open(dst, 'wb').write(d)
    print('wrote', dst, '' if not bad else f'({bad} images kept original)')

if __name__ == '__main__':
    main()
