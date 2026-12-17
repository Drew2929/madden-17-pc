"""Madden 17 (PS4) roster/franchise DB reader/writer (EA 'DB' tables)."""
import struct

class Table:
    def __init__(s, db, name, pos):
        s.db, s.name, s.pos = db, name, pos
        d = db.data
        (s.hash, s.u1, s.reclen, s.bits, s.u2, s.cap, s.count, s.u3, s.nfields,
         s.u4, s.crc) = struct.unpack_from('<IIIIIHHIIII', d, pos)
        s.fields = {}
        s.order = []
        for i in range(s.nfields):
            t, off, nm, ln = struct.unpack_from('<II4sI', d, pos + 40 + 16 * i)
            nm = nm.decode('latin1')
            s.fields[nm] = (t, off, ln)
            s.order.append(nm)
        s.rec0 = pos + 40 + 16 * s.nfields

    def _bits(s, r, off, ln, msb=True):
        base = s.rec0 + r * s.reclen
        rec = s.db.data[base:base + s.reclen]
        if msb:
            v = int.from_bytes(rec, 'big')
            return (v >> (s.reclen * 8 - off - ln)) & ((1 << ln) - 1)
        v = int.from_bytes(rec, 'little')
        return (v >> off) & ((1 << ln) - 1)

    def get(s, r, f, msb=True):
        t, off, ln = s.fields[f]
        base = s.rec0 + r * s.reclen
        if t == 0:   # string: byte aligned
            raw = bytes(s.db.data[base + off // 8: base + (off + ln) // 8])
            return raw.split(b'\0')[0].decode('latin1')
        return s._bits(r, off, ln, msb)

class DB:
    def __init__(s, path):
        s.path = path
        s.data = bytearray(open(path, 'rb').read())
        b = s.base = 16
        magic, ver, z, size, z2, cnt, crc = struct.unpack_from('<2sHIIIII', s.data, b)
        assert magic == b'DB'
        s.tables = {}
        tbase = b + 24 + 8 * cnt
        for i in range(cnt):
            nm = s.data[b + 24 + 8 * i:b + 28 + 8 * i].decode('latin1')
            off = struct.unpack_from('<I', s.data, b + 28 + 8 * i)[0]
            s.tables[nm] = Table(s, nm, tbase + off)

# ---- writing -------------------------------------------------------------------------
_T = []
for _i in range(256):
    _c = _i << 24
    for _ in range(8):
        _c = ((_c << 1) ^ 0x04C11DB7) & 0xffffffff if _c & 0x80000000 else (_c << 1) & 0xffffffff
    _T.append(_c)

def crc_be(data, init=0xffffffff):
    c = init
    for x in data:
        c = ((c << 8) & 0xffffffff) ^ _T[((c >> 24) ^ x) & 0xff]
    return c

def _set(s, r, f, value):
    t, off, ln = s.fields[f]
    base = s.rec0 + r * s.reclen
    d = s.db.data
    if t == 0:
        raw = str(value).encode('latin1')[:ln // 8 - 1]
        d[base + off // 8: base + (off + ln) // 8] = raw + b'\0' * (ln // 8 - len(raw))
        return
    value = int(value)
    assert 0 <= value < (1 << ln), (f, value, ln)
    rec = int.from_bytes(d[base:base + s.reclen], 'little')
    mask = ((1 << ln) - 1) << off
    rec = (rec & ~mask) | (value << off)
    d[base:base + s.reclen] = rec.to_bytes(s.reclen, 'little')
Table.set = _set

def _row(s, r):
    return {f: s.get(r, f, False) for f in s.order}
Table.row = _row
_orig_get = Table.get
def _get(s, r, f, msb=False):
    return _orig_get(s, r, f, msb)
Table.get = _get

def _save(s, path=None):
    d = s.data
    b = s.base
    size = struct.unpack_from('<I', d, b + 8)[0]
    names = list(s.tables)
    cnt = len(names)
    tbase = b + 24 + 8 * cnt
    prev = crc_be(bytes(d[b + 24:tbase]))
    for i, n in enumerate(names):
        t = s.tables[n]
        struct.pack_into('<HH', d, t.pos + 20, t.cap, t.count)
        struct.pack_into('<I', d, t.pos, prev)
        struct.pack_into('<I', d, t.pos + 36, crc_be(bytes(d[t.pos + 4:t.pos + 36])))
        end = s.tables[names[i + 1]].pos if i + 1 < cnt else b + size - 4
        prev = crc_be(bytes(d[t.pos + 40:end]))
    struct.pack_into('<I', d, b + size - 4, prev)
    struct.pack_into('<I', d, b + 20, crc_be(bytes(d[b:b + 20])))
    f = b + size
    tail = f
    if len(d) >= f + 104:   # EA save wrapper (MC02 block): three inverted CRCs
        struct.pack_into('<I', d, f + 92, crc_be(bytes(d[f + 16:f + 60])) ^ 0xffffffff)
        struct.pack_into('<I', d, f + 96, crc_be(bytes(d[b:f])) ^ 0xffffffff)
        struct.pack_into('<I', d, f + 100, crc_be(bytes(d[f + 76:f + 100])) ^ 0xffffffff)
    open(path or s.path, 'wb').write(bytes(d))
DB.save = _save
