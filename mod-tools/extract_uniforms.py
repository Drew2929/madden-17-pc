"""Pull 256px previews of every uniform texture (2048x4096) out of the packs.
usage: python extract_uniforms.py <scan folder> <game folder>
Reads <scan>/index.csv, writes <scan>/uni_index.csv + uni_prev.bin. Read-only."""
import sys, os, csv, zlib, struct

scan, game = sys.argv[1], sys.argv[2]
rows = [r for r in csv.DictReader(open(os.path.join(scan, 'index.csv')))
        if r['w'] == '2048' and r['h'] in ('4096', '2048') and r['fourcc'] in ('DXT1', 'DXT5')]
out = open(os.path.join(scan, 'uni_prev.bin'), 'wb')
idx = open(os.path.join(scan, 'uni_index.csv'), 'w')
idx.write('pack,offset,csize,w,h,fourcc,mips,pw,ph,off,len\n')
fh = {}
for i, r in enumerate(rows):
    f = fh.get(r['pack']) or fh.setdefault(r['pack'], open(os.path.join(game, r['pack']), 'rb'))
    f.seek(int(r['offset'])); data = zlib.decompress(f.read(int(r['csize'])))
    bpb = 8 if r['fourcc'] == 'DXT1' else 16
    w, h = int(r['w']), int(r['h']); cur = 128
    while w > 256:
        cur += (w // 4) * (h // 4) * bpb; w //= 2; h //= 2
    sz = (w // 4) * (h // 4) * bpb
    if cur + sz > len(data):  # no mips: skip
        continue
    o = out.tell(); out.write(data[cur:cur + sz])
    idx.write(','.join([r['pack'], r['offset'], r['csize'], r['w'], r['h'], r['fourcc'], r['mips'], str(w), str(h), str(o), str(sz)]) + '\n')
    if i % 50 == 0: print(f'{i}/{len(rows)}', flush=True)
print('done', len(rows))
