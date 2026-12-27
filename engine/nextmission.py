# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Story fix "Protective Custody won't hand off to The End of the Road" ('nextMission'), shown by storyfixes.py in
the Completion tab. Experimental, and narrow: one traced path only.

WHERE THIS COMES FROM
  Ported from Vice-Custom's engine/nextmission.py (NexusRisen), itself based on an upstream Save Garage pull request
  (#837, @Dimos11) that was never merged here. The first outcome of Protective Custody (bil_preci) was traced on one
  PC save: these are the flow, completion, content-tag and discovery records that one path's save left behind, not a
  full account of every way the mission can end. Any other outcome, a save stopped partway through the hand-off, or a
  layout that doesn't match what was traced, must fail closed (read_fix returns None, and apply refuses rather than
  guess).

WHAT IT WRITES
  Moves the mission's flow Id from the finished list to the active list (ScriptFlow 0xd9851844, the same
  FlowCommandSaveData/FlowNodeSaveData storyfixes.py's own Raul-call fix edits), adds The End of the Road's own
  starting flow commands, records Protective Custody as a finished completion record (ScriptGameCompletion), adds a
  social-feed tag for it (ContentTags), opens its Discovery entry while closing the one before it, and raises the two
  story-progress stats the same way the game's own completion write would. Every section is read back and checked
  before anything is written: a mismatch anywhere (a different save shape, an interrupted hand-off, a save already
  past this point) raises 'layout_changed' instead, the same way moseslist.py does.

  This module doesn't import storyfixes.py, to keep this fork's dispatcher wiring (storyfixes.py importing this
  module, the way it already imports moseslist.py and wymancars.py) one-directional: the handful of ScriptFlow
  constants and helpers storyfixes.py's own Raul-call fix also needs (SEC, SCRIPT, INNER, K_FLOW, K_STATE, K_CMDS,
  K_NODES, K_ID, K_ACT, K_TRIG, _s32, _lists, _sorted_unique) are the same values, defined again here the way
  moseslist.py and wymancars.py each define their own ScriptAmbientObjective constants rather than share storyfixes'
  copy. tasks.SEC_DISCOVERY and missions.py's own bil_preci/bil_pent record hashes already match the CURRENT/NEXT
  constants below, confirming this fork's modules already agree with what was traced.
"""
import json

import featurelib as fl
import missions
import socialposts
import tasks

KEY = 'nextMission'
NAME = 'Protective Custody \u2192 The End of the Road (traced path)'
CURRENT, NEXT = 0x7acf21d1, 0x9fd04b65         # bil_preci's record, one of bil_pent's (missions.py: both already named)
TARGET, OTHER = 0x79791cd0, 0x35697ad2
DISCOVERY = tasks.SEC_DISCOVERY                 # 0x940e954d
TOKEN = 0x8de80995
# Active flow commands the traced hand-off consumes or cancels.
REMOVE = {0x94173328, 0x941a87d1, 0xf729f426, 0xff246b55, 0x0ddad7c9,
          0x1051abd4, 0x3e94b96d, 0x502c68d8, 0x700d37dd}
START = {0xe912df0b, TARGET}
# Cancelled commands do not all enter the finished list.
FINISH = {0x94173328, 0x941a87d1, 0x9479376b, 0xbc9acc39, 0xc4dfede8,
          0xce4f16d7, 0xff246b55, 0x04fdbe3a, 0x05c24190, 0x0ddad7c9,
          0x3b39e32c, 0x502c68d8, 0x58a1f518, 0x59e7b22c, 0x700d37dd, 0x74db7856}

# ScriptFlow (storyfixes.py's own Raul-call fix edits the same section; its values, defined again here, see above).
SEC = 0xd9851844
SCRIPT, INNER = '$0x24d043f2', '$0x45a134ec'
K_FLOW = '$0xb1c573d9'
K_STATE = '$0x34a340f1'
K_CMDS = '$0xaabfe8db'
K_NODES = '$0xe528edb8'
K_ID = '$0xe30a73b2'
K_ACT = '$0xfd24cf9c'
K_TRIG = '$0x7c27f103'
CMD_KEYS = (K_ID, K_ACT, K_TRIG)


def _s32(x):
    x &= fl.M32
    return x - (1 << 32) if x & 0x80000000 else x


def _sorted_unique(ids):
    return all(a < b for a, b in zip(ids, ids[1:]))


def _int(t, vs, ve):
    tok = t[vs:ve]
    if not tok or not tok.lstrip(b'-').isdigit():
        raise fl.FeatureError('layout_changed')
    return int(tok)


def _spans(t):
    inner_s, _ = fl.walk(t, SCRIPT, fl.key(SEC), INNER)
    flow_s, _ = fl.member(t, inner_s, K_FLOW)
    cmds_s, _ = fl.member(t, flow_s, K_CMDS)
    nodes_s, _ = fl.member(t, flow_s, K_NODES)
    return cmds_s, nodes_s, flow_s


def _commands(t, cmds_s):
    out = []
    for s, e in fl.elements(t, cmds_s):
        m = fl.members(t, s)
        keys = [k for k, _, _ in m]
        if sorted(keys) != sorted(CMD_KEYS):
            raise fl.FeatureError('layout_changed')
        v = {k: _int(t, vs, ve) for k, vs, ve in m}
        out.append((v[K_ID], v[K_ACT], v[K_TRIG], (s, e), keys))
    return out


def _nodes(t, nodes_s):
    out = []
    for s, e in fl.elements(t, nodes_s):
        m = fl.members(t, s)
        if [k for k, _, _ in m] != [K_ID]:
            raise fl.FeatureError('layout_changed')
        out.append((_int(t, m[0][1], m[0][2]), (s, e)))
    return out


def _lists(t):
    cmds_s, nodes_s, _ = _spans(t)
    return cmds_s, nodes_s, _commands(t, cmds_s), _nodes(t, nodes_s)


def _encode(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False).encode()


def _ref(value):
    return {'$data': '0x%08x' % value}


def _plan(s):
    """The edited section texts for the traced hand-off, or raises fl.FeatureError('layout_changed') the moment
    anything doesn't match what was traced. Only sections that round-trip byte for byte through json.dumps are
    trusted (a game-written section whose own formatting differs is left alone, not guessed at)."""
    blocks = {}
    for sec in (SEC, tasks.SEC_COMPLETION, socialposts.SEC_TAGS, DISCOVERY):
        raw = s.text(sec)
        blocks[sec] = json.loads(raw)
        if _encode(blocks[sec]) != raw:
            raise fl.FeatureError('layout_changed')
    f = blocks[SEC][SCRIPT][fl.key(SEC)][INNER][K_FLOW]
    header = f[K_STATE]
    if not (header.get('$0x53149a19') == 4099 and header.get(K_ID) == 0x5b5eeffe):
        raise fl.FeatureError('layout_changed')
    if socialposts.chapter(s) != (5, 4):
        raise fl.FeatureError('layout_changed')
    if missions.read(s.orig).get('upNext') != 'bil_preci':
        raise fl.FeatureError('layout_changed')
    _, _, cmds, nodes = _lists(s.text(SEC))
    if not _sorted_unique([c[0] for c in cmds]) or not _sorted_unique([n[0] for n in nodes]):
        raise fl.FeatureError('layout_changed')
    active = {i & fl.M32: (count, mask) for i, count, mask, *_ in cmds}
    finished = {i & fl.M32 for i, _ in nodes}
    if not all(active.get(i) == (1, 0) for i in REMOVE):
        raise fl.FeatureError('layout_changed')
    if (START | FINISH | {OTHER}).intersection(active.keys() - REMOVE):
        raise fl.FeatureError('layout_changed')
    if (START | FINISH | REMOVE | {OTHER}).intersection(finished):
        raise fl.FeatureError('layout_changed')
    if finished.intersection(active):
        raise fl.FeatureError('layout_changed')
    f[K_CMDS] = [c for c in f[K_CMDS] if c[K_ID] & fl.M32 not in REMOVE]
    f[K_CMDS].extend({K_ID: _s32(i), K_ACT: 1, K_TRIG: 0} for i in START)
    f[K_NODES].extend({K_ID: _s32(i)} for i in FINISH)
    for k in (K_CMDS, K_NODES):
        f[k].sort(key=lambda row: row[K_ID])

    records = tasks.records(s)
    if not _sorted_unique([_s32(i) for i, _ in records]):
        raise fl.FeatureError('layout_changed')
    if any(missions.RECORDS.get(i) in ('bil_preci', 'bil_pent') for i, _ in records):
        raise fl.FeatureError('layout_changed')
    rows = blocks[tasks.SEC_COMPLETION][SCRIPT][fl.key(tasks.SEC_COMPLETION)][INNER][tasks.K_RECORDS]
    rows.append({tasks.K_ID: _ref(CURRENT), tasks.K_TYPE: 1})
    rows.sort(key=lambda row: _s32(int(row[tasks.K_ID]['$data'], 16)))

    tags = blocks[socialposts.SEC_TAGS][fl.CODE][fl.key(socialposts.SEC_TAGS)]['$0x87fcfc4b']

    def _token(row):
        return int(row['$0x964561c1']['$data'], 16)

    if any(_token(row) == TOKEN for row in tags):
        raise fl.FeatureError('layout_changed')
    tags.append({'$0x964561c1': _ref(TOKEN), '$0xc4a17a2d': 0, '$0x75ccd129': 0})
    tags.sort(key=lambda row: _token(row) & 511)

    disc = blocks[DISCOVERY][fl.CODE][fl.key(DISCOVERY)]
    entries, order = disc['$0xe7c7e525'], disc['$0x84a65919']
    current = [r for r in entries if r['$0xacec22be'] == _ref(CURRENT)]
    if len(current) != 1 or current[0]['$0x56df0684'] != 0x100:
        raise fl.FeatureError('layout_changed')
    if order.count(_ref(CURRENT)) != 1 or _ref(NEXT) in order:
        raise fl.FeatureError('layout_changed')
    if any(r['$0xacec22be'] == _ref(NEXT) for r in entries):
        raise fl.FeatureError('layout_changed')
    current[0]['$0x56df0684'] |= 0x80
    entries.append({'$0xacec22be': _ref(NEXT), '$0x56df0684': 0x140})
    order.remove(_ref(CURRENT))
    order.append(_ref(NEXT))

    stats = fl.Stats(s.text(fl.STATS))
    if stats.value(0x88b7a27f, owner=CURRENT) != 0:
        raise fl.FeatureError('layout_changed')
    if not stats.set(0x88b7a27f, 0, 1, NAME, owner=CURRENT) or not stats.set(0x702d5a0c, 0, CURRENT, NAME):
        raise fl.FeatureError('layout_changed')
    story = stats.value(0xd3526971, 0xae6e9c22)
    total = stats.value(0xd3526971)
    count = sum(kind in (1, 3) for _, kind in records)
    if story is None or total is None or abs(story - tasks.percent_for(count)) >= 0.001:
        raise fl.FeatureError('layout_changed')
    new = tasks.percent_for(count + 1)
    if not (0 <= total <= 100) or new <= story:
        raise fl.FeatureError('layout_changed')
    stats.set(0xd3526971, 0xae6e9c22, new, NAME)
    stats.set(0xd3526971, 0, min(100, total + (new - story) / 2), NAME)
    edits = {sec: _encode(value) for sec, value in blocks.items()}
    edits[fl.STATS] = stats.apply()[0]
    return edits


def _checked_plan(s):
    try:
        if not any(i == _s32(0xf729f426) for i, *_ in _lists(s.text(SEC))[2]):
            return None
        return _plan(s)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, fl.FeatureError, fl.money.SaveError):
        return None


def read_fix(s):
    """This fix's entry of storyfixes.read(), or None when the save doesn't look like the traced path at all (so it
    never shows as a save-specific risk, only as nothing to offer)."""
    if _checked_plan(s) is None:
        return None
    return {'key': KEY, 'name': NAME, 'state': 'stuck', 'canFix': True, 'status': 'experimental'}


def apply(b):
    """-> (new bytes, log). 'fix_not_applicable' when the save no longer looks like the traced path (read_fix would
    now return None), 'layout_changed' when a section fails the round-trip or shape check, 'verify_failed' when the
    read-back after writing finds anything but exactly the traced changes."""
    s = fl.Save(b)
    edits = _checked_plan(s)
    if edits is None:
        raise fl.FeatureError('fix_not_applicable', detail='not_reached')
    for sec, text in edits.items():
        s.set_text(sec, text)
    out = s.build()
    after = fl.Save(out)
    _, _, cmds, nodes = _lists(after.text(SEC))
    active = {i & fl.M32 for i, *_ in cmds}
    finished = {i & fl.M32 for i, _ in nodes}
    # after.secs must equal s.secs (set_text already mutated s in place), and the section order must be unchanged:
    # the rebuild round-tripped cleanly, with exactly the five edited sections and nothing else disturbed.
    if (after.secs != s.secs or [e[0] for e in after.ents] != [e[0] for e in s.ents]
            or not START <= active or active & REMOVE or not FINISH <= finished or TARGET in finished
            or (CURRENT, 1) not in tasks.records(after) or missions.read(out).get('upNext') != 'bil_pent'):
        raise fl.FeatureError('verify_failed')
    return out, [{'kind': 'storyFix', 'fix': KEY, 'label': NAME, 'name': NAME}]
