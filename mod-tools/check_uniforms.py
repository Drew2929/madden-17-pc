import sys, os
ufold, game = sys.argv[1:]
out=[]
for name in sorted(os.listdir(os.path.join(ufold,'new'))):
    i, rest = name.split('_',1); pack, off, cs = rest[:-2].rsplit('_',2); off, cs = int(off), int(cs)
    with open(os.path.join(game,pack),'rb') as f: f.seek(off); cur=f.read(cs)
    st = 'NEW' if cur==open(os.path.join(ufold,'new',name),'rb').read() else ('ORIGINAL' if cur==open(os.path.join(ufold,'orig',name),'rb').read() else 'OTHER')
    out.append(f'{i}: {st}')
open(os.path.join(ufold,'check.txt'),'w').write('\n'.join(out)+'\n'); print('\n'.join(out))
