"""Install (or undo) recolored uniforms in place.
usage: python apply_uniforms.py install|restore <uniforms folder> <game folder>
Each file is named <id>_<pack>_<offset>_<size>.z ; originals live in <uniforms>/orig."""
import sys, os
mode, ufold, game = sys.argv[1:]
src = os.path.join(ufold, 'new' if mode == 'install' else 'orig')
new = sorted(os.listdir(os.path.join(ufold, 'new')))
n = 0
for name in new:
    i, rest = name.split('_', 1)
    pack, off, cs = rest[:-2].rsplit('_', 2)
    off, cs = int(off), int(cs)
    data = open(os.path.join(src, name), 'rb').read()
    orig = open(os.path.join(ufold, 'orig', name), 'rb').read()
    newd = open(os.path.join(ufold, 'new', name), 'rb').read()
    assert len(data) == cs == len(orig) == len(newd), name
    with open(os.path.join(game, pack), 'r+b') as f:
        f.seek(off); cur = f.read(cs)
        if cur not in (orig, newd):
            print('SKIP (game file not as expected):', name); continue
        f.seek(off); f.write(data)
    n += 1; print(('installed ' if mode == 'install' else 'restored ') + name.split('_')[0])
print(f'DONE ({n} uniforms)')
