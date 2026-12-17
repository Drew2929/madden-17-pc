"""Grab the collar-logo area (raw texture blocks) of every uniform, to identify teams.
usage: python collar_crops.py <scan folder> <game folder>   (read-only)"""
import sys, os, csv, zlib, struct
scan, game = sys.argv[1:]
rows = [r for r in csv.DictReader(open(os.path.join(scan, 'uni_index.csv'))) if r['h'] == '4096']
out = open(os.path.join(scan, 'collars.bin'), 'wb'); fh = {}
for i, r in enumerate(rows):
    f = fh.get(r['pack']) or fh.setdefault(r['pack'], open(os.path.join(game, r['pack']), 'rb'))
    f.seek(int(r['offset'])); z = zlib.decompressobj()
    need = 128 + 820 * 512 * 16
    data = z.decompress(f.read(int(r['csize'])), need)
    bpb = 8 if r['fourcc'] == 'DXT1' else 16
    blob = bytearray()
    for br in range(770, 820):
        o = 128 + (br * 512 + 225) * bpb
        blob += data[o:o + 100 * bpb]
    out.write(struct.pack('<I', len(blob)) + blob)
    if i % 50 == 0: print(i, len(rows), flush=True)
print('DONE')
