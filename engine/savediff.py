# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Compare two saves (two slots, or the same slot before and after your edits) section by section and value by
value, generic over whatever the save holds: nothing here names a vehicle, a garment or a stat, it only walks the
JSON every save is built from (money._load, jsonedit) the same way savebrowse's Browse view does, and borrows its
labels (savebrowse.label, savebrowse._means) so a changed key reads as 'Cash on hand' instead of '$0x...' wherever
Save Garage already knows that name. New or unrecognised keys still show, under their raw name.

This never writes anything: compare() only reads both saves and reports where their JSON differs. It's a read-only
sibling to the Browse tab, meant to answer "what did that change?" after an edit, a restore, or two downloads of the
same slot, without needing to know in advance what could differ.

Caps (MAX_CHANGES, MAX_DEPTH, MAX_MEMBERS) keep one compare() call bounded the way every other size-sensitive reader
in the engine is (MAX_UPLOAD in platforms.py, MAX_JSAV in xboxsave.py, the 200-item page of savebrowse.node): a save
section can hold many thousands of small records (Items, stats), and a naive full recursive diff of two of them
would be slower than the editor's other reads and could in principle be made slower still by a save crafted to do
so. Once a cap is hit the affected branch is reported as 'truncated' rather than silently dropped."""
import jsonedit as je
import money
import savebrowse
import savekeys

MAX_CHANGES = 4000       # a compare stops collecting after this many changed leaves (still reports what it found)
MAX_DEPTH = 24           # object/array nesting followed before a branch is reported as 'truncated' instead
MAX_MEMBERS = 20000      # members looked at in one object/array before the rest of it is reported as 'truncated'


class DiffError(Exception):
    pass


def _label_path(sec_hash, path):
    return [savebrowse.label(p) if isinstance(p, str) else p for p in path]


def _short(raw):
    """A value's text, trimmed the way savebrowse.node trims 'raw' for display."""
    return raw.decode('utf-8', 'replace')[:200]


def _leaf(sec_hash, path, kind, before, after):
    item = {'path': _label_path(sec_hash, path), 'kind': kind}
    if before is not None:
        item['before'] = _short(before)
        m = savebrowse._means(kind, before)
        if m:
            item['beforeMeans'] = m
    if after is not None:
        item['after'] = _short(after)
        m = savebrowse._means(kind, after)
        if m:
            item['afterMeans'] = m
    return item


def _members_or_none(txt, path):
    try:
        return je.members(txt, path)
    except je.PathError:
        return None


def _walk(sec_hash, txt_a, txt_b, path, out, budget, depth):
    """Adds every difference under path to out (stopping once budget[0] reaches 0), diffing object/array members
    recursively and leaves (numbers, strings, true/false/null) by their raw bytes."""
    if budget[0] <= 0:
        return
    if depth > MAX_DEPTH:
        out.append({'path': _label_path(sec_hash, path), 'kind': 'truncated', 'why': 'too_deep'})
        budget[0] -= 1
        return
    ma, mb = _members_or_none(txt_a, path), _members_or_none(txt_b, path)
    if ma is None or mb is None:
        # not a container at this path on at least one side: compare the two spans whole, as a leaf
        try:
            ra = je.get(txt_a, path)
        except je.PathError:
            ra = None
        try:
            rb = je.get(txt_b, path)
        except je.PathError:
            rb = None
        if ra != rb:
            kind = savebrowse._kind(ra if ra is not None else rb)
            out.append(_leaf(sec_hash, path, kind, ra, rb))
            budget[0] -= 1
        return
    if len(ma) > MAX_MEMBERS or len(mb) > MAX_MEMBERS:
        out.append({'path': _label_path(sec_hash, path), 'kind': 'truncated', 'why': 'too_many'})
        budget[0] -= 1
        return
    da, db = dict(ma), dict(mb)
    for key in da:
        if budget[0] <= 0:
            return
        if key not in db:
            out.append(_leaf(sec_hash, list(path) + [key], savebrowse._kind(da[key]), da[key], None))
            budget[0] -= 1
            continue
        if da[key] == db[key]:
            continue
        kind_a, kind_b = savebrowse._kind(da[key]), savebrowse._kind(db[key])
        if kind_a in ('object', 'array') and kind_a == kind_b:
            _walk(sec_hash, txt_a, txt_b, list(path) + [key], out, budget, depth + 1)
        else:
            out.append(_leaf(sec_hash, list(path) + [key], kind_a if kind_a == kind_b else 'mixed', da[key], db[key]))
            budget[0] -= 1
    for key in db:
        if budget[0] <= 0:
            return
        if key not in da:
            out.append(_leaf(sec_hash, list(path) + [key], savebrowse._kind(db[key]), None, db[key]))
            budget[0] -= 1


def compare(a, b):
    """{'sections': [...]}: one entry per section hash present in either save, each {'section', 'name', 'readOnly',
    'risky', 'onlyIn' ('a'/'b', when a whole section exists in only one save), 'changes': [...], 'truncated': bool}.
    Sections whose bytes are identical, or that neither save has, are left out. Raises DiffError for anything that
    isn't two JSAV saves (money.SaveError, a save too damaged to section)."""
    try:
        ents_a, secs_a, _, _, _ = money._load(a)
        ents_b, secs_b, _, _, _ = money._load(b)
    except money.SaveError as e:
        raise DiffError(str(e))
    by_a = {e[0]: secs_a[i] for i, e in enumerate(ents_a)}
    by_b = {e[0]: secs_b[i] for i, e in enumerate(ents_b)}
    out = []
    for h in sorted(set(by_a) | set(by_b)):
        txt_a, txt_b = by_a.get(h), by_b.get(h)
        entry = {'section': '%08x' % h, 'name': savekeys.SECTION_NAMES.get(h), 'readOnly': savebrowse.READ_ONLY.get(h),
                  'risky': h in savebrowse.RISKY}
        if txt_a is None or txt_b is None:
            entry.update(onlyIn='b' if txt_a is None else 'a', changes=[])
            out.append(entry)
            continue
        if txt_a == txt_b:
            continue
        budget = [MAX_CHANGES - sum(len(e['changes']) for e in out)]
        changes = []
        _walk(h, txt_a, txt_b, [], changes, budget, 0)
        entry['changes'] = changes
        entry['truncated'] = budget[0] <= 0
        out.append(entry)
        if budget[0] <= 0:
            break
    return {'sections': out, 'truncated': any(e.get('truncated') for e in out)}


def summary(result):
    """One line per section with a change, for a compact list before the detail: [{'section', 'name', 'count'}]."""
    return [{'section': e['section'], 'name': e.get('name'), 'onlyIn': e.get('onlyIn'),
             'count': len(e.get('changes') or [])} for e in result['sections']]
