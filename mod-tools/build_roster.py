"""Build a 2026 roster for Madden 17 (PS4) from EA's current Madden ratings (madden27_ratings.csv).
usage: python build_roster.py <ROSTER DATA in> <ratings.csv> <DATA out>"""
import sys
from collections import defaultdict
from tdb import DB

src, csv_path, out = sys.argv[1:4]
db = DB(src)
P, T, D = db.tables['PLAY'], db.tables['TEAM'], db.tables['DCHT']

rows = [l.rstrip('\n').split('|') for l in open(csv_path, encoding='utf-8')]
H = rows[0]
R = [dict(zip(H, r)) for r in rows[1:]]

# ---- teams ---------------------------------------------------------------------------
NICK = {T.get(r, 'TDNA'): T.get(r, 'TGID') for r in range(T.count)}
NICK['Commanders'] = NICK.get('Redskins', 26)
FA = 1009
def team_of(label):
    nick = label.split()[-1]
    return NICK.get(nick)

RENAME = {   # TGID: (city, nickname, abbreviation)
    23: ('Las Vegas', 'Raiders', 'LV'),
    8: ('Los Angeles', 'Chargers', 'LAC'),
    26: ('Washington', 'Commanders', 'WAS'),
    24: ('Los Angeles', 'Rams', 'LAR'),
}
for r in range(T.count):
    g = T.get(r, 'TGID')
    if g in RENAME:
        city, nick, ab = RENAME[g]
        T.set(r, 'TLNA', city)
        T.set(r, 'TDNA', nick)
        T.set(r, 'TMNC', nick)
        T.set(r, 'TSNA', ab)

# ---- positions -------------------------------------------------------------------------
POS = {'QB': 0, 'HB': 1, 'FB': 2, 'WR': 3, 'TE': 4, 'LT': 5, 'LG': 6, 'C': 7, 'RG': 8, 'RT': 9,
       'DT': 12, 'MIKE': 14, 'WILL': 13, 'SAM': 15, 'CB': 16, 'FS': 17, 'SS': 18, 'K': 19, 'P': 20, 'LS': 7}
def m17_pos(x):
    p, arch = x['pos'], x['archetype']
    if p == 'LEDG':
        return 13 if arch.startswith('OLB') else 10
    if p == 'REDG':
        return 15 if arch.startswith('OLB') else 11
    return POS[p]

# ---- ratings ---------------------------------------------------------------------------
def i(x, k):
    try:
        return int(x[k])
    except (ValueError, KeyError):
        return 0
def avg(x, *ks):
    return round(sum(i(x, k) for k in ks) / len(ks))
RAT = {
    'POVR': lambda x: i(x, 'overall'), 'PSPD': lambda x: i(x, 'speed'), 'PACC': lambda x: i(x, 'acceleration'),
    'PAGI': lambda x: i(x, 'agility'), 'PSTR': lambda x: i(x, 'strength'), 'PAWR': lambda x: i(x, 'awareness'),
    'PCTH': lambda x: i(x, 'catching'), 'PCAR': lambda x: i(x, 'carrying'), 'PTHP': lambda x: i(x, 'throwPower'),
    'PTAS': lambda x: i(x, 'throwAccuracyShort'), 'PTAM': lambda x: i(x, 'throwAccuracyMid'),
    'PTAD': lambda x: i(x, 'throwAccuracyDeep'),
    'PTHA': lambda x: avg(x, 'throwAccuracyShort', 'throwAccuracyMid', 'throwAccuracyDeep'),
    'PPBK': lambda x: i(x, 'passBlock'), 'PRBK': lambda x: i(x, 'runBlock'), 'PLIB': lambda x: i(x, 'impactBlocking'),
    'PPBS': lambda x: i(x, 'passBlockPower'), 'PPBF': lambda x: i(x, 'passBlockFinesse'),
    'PRBS': lambda x: i(x, 'runBlockPower'), 'PRBF': lambda x: i(x, 'runBlockFinesse'),
    'PTAK': lambda x: i(x, 'tackle'), 'PLMC': lambda x: i(x, 'manCoverage'), 'PLZC': lambda x: i(x, 'zoneCoverage'),
    'PLPE': lambda x: i(x, 'press'), 'PKPR': lambda x: i(x, 'kickPower'), 'PKAC': lambda x: i(x, 'kickAccuracy'),
    'PKRT': lambda x: i(x, 'kickReturn'), 'PSTA': lambda x: i(x, 'stamina'), 'PINJ': lambda x: i(x, 'injury'),
    'PTGH': lambda x: i(x, 'toughness'), 'PJMP': lambda x: i(x, 'jumping'), 'PLTR': lambda x: i(x, 'trucking'),
    'PELU': lambda x: avg(x, 'jukeMove', 'changeOfDirection', 'breakTackle'), 'PBCV': lambda x: i(x, 'bCVision'),
    'PLSA': lambda x: i(x, 'stiffArm'), 'PLSM': lambda x: i(x, 'spinMove'), 'PLJM': lambda x: i(x, 'jukeMove'),
    'PLSC': lambda x: i(x, 'spectacularCatch'), 'PLCI': lambda x: i(x, 'catchInTraffic'),
    'PLRR': lambda x: avg(x, 'shortRouteRunning', 'mediumRouteRunning', 'deepRouteRunning'),
    'PLRL': lambda x: i(x, 'release'), 'PLHT': lambda x: i(x, 'hitPower'), 'PLPU': lambda x: i(x, 'pursuit'),
    'PLPR': lambda x: i(x, 'playRecognition'), 'PBSG': lambda x: i(x, 'blockShedding'),
    'PLPm': lambda x: i(x, 'powerMoves'), 'PFMS': lambda x: i(x, 'finesseMoves'),
    'PPLA': lambda x: i(x, 'playAction'), 'PTOR': lambda x: i(x, 'throwOnTheRun'),
}
def put(r, f, v):
    if f not in P.fields:
        return
    t, off, ln = P.fields[f]
    if t != 0:
        v = max(0, min(int(v), (1 << ln) - 1))
    P.set(r, f, v)

# ---- allocate records ------------------------------------------------------------------
by_name = {}
for r in range(P.count):
    by_name.setdefault((P.get(r, 'PFNA').lower(), P.get(r, 'PLNA').lower()), r)
team_slots = defaultdict(list)
for r in range(P.count):
    team_slots[P.get(r, 'TGID')].append(r)

used = set()
plan = []                    # (record, player, reused_identity)
pending = []
for x in R:
    g = team_of(x['team']) if x['team'] else None
    if g is None:
        continue
    r = by_name.get((x['first'].lower(), x['last'].lower()))
    if r is not None and r not in used:
        used.add(r)
        plan.append((r, x, g, True))
    else:
        pending.append((x, g))
free_by_team = {g: [r for r in rs if r not in used] for g, rs in team_slots.items()}
spare = [r for r in free_by_team.get(FA, [])]
for x, g in pending:
    lst = free_by_team.get(g) or []
    while lst and lst[0] in used:
        lst.pop(0)
    if lst:
        r = lst.pop(0)
    else:
        while spare and spare[0] in used:
            spare.pop(0)
        if not spare:
            print('no free record for', x['first'], x['last'])
            continue
        r = spare.pop(0)
    used.add(r)
    plan.append((r, x, g, False))

# ---- write players ---------------------------------------------------------------------
for r, x, g, reused in plan:
    put(r, 'PFNA', x['first'])
    put(r, 'PLNA', x['last'])
    put(r, 'TGID', g)
    put(r, 'PPOS', m17_pos(x))
    put(r, 'PJEN', i(x, 'jersey'))
    put(r, 'PAGE', i(x, 'age'))
    put(r, 'PHGT', i(x, 'height'))
    put(r, 'PWGT', i(x, 'weight') - 160)
    put(r, 'PYRP', i(x, 'yearsPro'))
    put(r, 'PHAN', 1 if x['hand'] == '0' else 0)
    for f, fn in RAT.items():
        put(r, f, fn(x))
    if not reused:
        put(r, 'PEPS', '')      # no face scan: the generic head of this record is used
        put(r, 'PHTN', '')
# leftover records -> free agents
for r in range(P.count):
    if r not in used and P.get(r, 'TGID') != FA:
        put(r, 'TGID', FA)

# ---- depth charts ----------------------------------------------------------------------
DEPTH = {0: 3, 1: 4, 2: 2, 3: 6, 4: 3, 5: 2, 6: 2, 7: 2, 8: 2, 9: 2, 10: 3, 11: 3, 12: 4, 13: 3, 14: 4,
         15: 3, 16: 5, 17: 3, 18: 3, 19: 1, 20: 1}
team_players = defaultdict(list)
for r in range(P.count):
    g = P.get(r, 'TGID')
    if g != FA:
        team_players[g].append(r)
entries = []
for g, rs in sorted(team_players.items()):
    ovr = lambda r: P.get(r, 'POVR')
    for pos, n in DEPTH.items():
        cand = sorted([r for r in rs if P.get(r, 'PPOS') == pos], key=ovr, reverse=True)[:n]
        for d, r in enumerate(cand):
            entries.append((P.get(r, 'PGID'), g, pos, d))
    def best(key, positions, n):
        c = sorted([r for r in rs if P.get(r, 'PPOS') in positions], key=lambda r: P.get(r, key), reverse=True)[:n]
        return c
    for d, r in enumerate(best('PKRT', (1, 3, 16, 17, 18), 2)):
        entries.append((P.get(r, 'PGID'), g, 21, d))      # kick returner
    for d, r in enumerate(best('PKRT', (3, 16, 1), 2)):
        entries.append((P.get(r, 'PGID'), g, 22, d))      # punt returner
    for d, r in enumerate(best('PKPR', (19,), 1)):
        entries.append((P.get(r, 'PGID'), g, 23, d))      # kickoff
    for d, r in enumerate(best('POVR', (7,), 3)[-1:]):
        entries.append((P.get(r, 'PGID'), g, 24, d))      # long snapper
    for d, r in enumerate(best('PCTH', (1,), 1)):
        entries.append((P.get(r, 'PGID'), g, 25, d))      # third-down back
if len(entries) > D.cap:
    entries = entries[:D.cap]
for k, (pgid, g, pos, d) in enumerate(entries):
    D.set(k, 'PGID', pgid)
    D.set(k, 'TGID', g)
    D.set(k, 'PPOS', pos)
    D.set(k, 'ddep', d)
for k in range(len(entries), D.count):
    for f in D.order:
        D.set(k, f, 0)
D.count = len(entries)

db.save(out)
reused = sum(1 for p in plan if p[3])
print(f'players written: {len(plan)} ({reused} kept their Madden 17 face), depth chart entries: {len(entries)}')
