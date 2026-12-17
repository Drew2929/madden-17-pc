"""Copy chosen uniform streams out of the packs (read-only).
usage: python extract_full.py <pick.txt> <game folder> <out folder>"""
import sys, os
pick, game, out = sys.argv[1:]
os.makedirs(out, exist_ok=True)
for line in open(pick):
    i, pack, off, cs = line.strip().split(',')
    with open(os.path.join(game, pack), 'rb') as f:
        f.seek(int(off)); data = f.read(int(cs))
    open(os.path.join(out, f'{i}_{pack}_{off}_{cs}.z'), 'wb').write(data)
    print('got', i)
print('DONE')
