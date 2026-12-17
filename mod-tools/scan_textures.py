"""Index every DDS texture inside Madden 17 AST packs (finds the jerseys).

usage: python scan_textures.py <out folder> <pack.ast> [pack.ast ...]

Writes <out>/index.csv  (pack, offset, csize, w, h, fourcc, mips)
and    <out>/thumbs.bin (a small mip, ~32px, of every texture >= 256 px wide,
                         so they can be previewed without the full pack).
Read-only: the packs are never modified.
"""
import sys, os, mmap, zlib, struct, time

def main():
    out = sys.argv[1]; packs = sys.argv[2:]
    os.makedirs(out, exist_ok=True)
    idx = open(os.path.join(out, 'index.csv'), 'w')
    idx.write('pack,offset,csize,w,h,fourcc,mips,thumb_w,thumb_h,thumb_off,thumb_len\n')
    tb = open(os.path.join(out, 'thumbs.bin'), 'wb')
    for pack in packs:
        name = os.path.basename(pack)
        f = open(pack, 'rb'); mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        n = len(mm); pos = 0; found = 0; t0 = time.time(); last = 0
        print(f'{name}: {n/1e9:.2f} GB')
        while True:
            o = mm.find(b'\x78\xda', pos)
            if o < 0: break
            z = zlib.decompressobj()
            try:
                head = z.decompress(mm[o:o + 4096], 148)
            except zlib.error:
                pos = o + 1; continue
            if len(head) < 128 or head[:4] != b'DDS ':
                # not a texture: skip it if it is a real stream
                pos = skip_stream(mm, o) or o + 1
                continue
            h, w = struct.unpack_from('<II', head, 12)
            mips = max(1, struct.unpack_from('<I', head, 28)[0])
            fcc = head[84:88]
            fourcc = fcc.decode('latin1').strip('\0') if fcc[:1].isalnum() else 'RAW'
            # full decompress (needed for csize, and for the thumbnail)
            z = zlib.decompressobj(); data = bytearray(); p = o
            try:
                while not z.eof and p < n:
                    data += z.decompress(mm[p:p + (1 << 20)]); p += 1 << 20
            except zlib.error:
                pos = o + 1; continue
            csize = (p - o) - len(z.unused_data) if p <= n else n - o
            tw = th = toff = tlen = 0
            bpb = {'DXT1': 8, 'ATI1': 8, 'BC4U': 8}.get(fourcc, 16)
            if w >= 256 and fourcc in ('DXT1', 'DXT3', 'DXT5', 'ATI2', 'BC5U', 'DX10'):
                hdr = 148 if fourcc == 'DX10' else 128
                if fourcc == 'DX10':
                    dxgi = struct.unpack_from('<I', data, 128)[0]
                    bpb = 8 if dxgi in (71, 72, 80, 81) else 16
                    fourcc = f'DX10_{dxgi}'
                cur = hdr; mw, mh = w, h
                for lv in range(mips):
                    sz = max(1, (mw + 3) // 4) * max(1, (mh + 3) // 4) * bpb
                    if mw <= 32 or lv == mips - 1:
                        toff = tb.tell(); tb.write(data[cur:cur + sz])
                        tw, th, tlen = mw, mh, sz; break
                    cur += sz; mw = max(1, mw // 2); mh = max(1, mh // 2)
            idx.write(f'{name},{o},{csize},{w},{h},{fourcc},{mips},{tw},{th},{toff},{tlen}\n')
            found += 1
            pos = o + max(2, csize)
            if time.time() - last > 5:
                last = time.time()
                print(f'  {pos/n*100:5.1f}%  {found} textures  ({time.time()-t0:.0f}s)', flush=True)
        print(f'  done: {found} textures')
        mm.close(); f.close()
    idx.close(); tb.close()
    print('wrote', out)

def skip_stream(mm, o):
    z = zlib.decompressobj(); p = o; n = len(mm)
    try:
        while not z.eof and p < n:
            z.decompress(mm[p:p + (1 << 20)], 0); p += 1 << 20
            if p - o > (256 << 20): return None
    except zlib.error:
        return None
    return p - len(z.unused_data) if z.eof else None

if __name__ == '__main__':
    main()
