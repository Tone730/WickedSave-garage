# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""nextmission (Story fixes, experimental): the traced Protective Custody -> The End of the Road hand-off. A save
shaped exactly like the one it was traced on offers it ('stuck'/canFix); any other shape (a record already posted,
the wrong chapter, a mismatched flow list, or an already-applied save) is refused, never guessed at."""
import json
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import unittest

import synth
import featurelib as fl
import missions
import nextmission as NM
import socialposts
import storyfixes as F

FLOW_CH = {n: h for h, n in socialposts.CHAPTER_TAGS.items()}
FLOW_DONE = {n: h for h, n in socialposts.CHAPTER_DONE_TAGS.items()}


def s32(x):
    x &= fl.M32
    return x - (1 << 32) if x & 0x80000000 else x


def flow_section(cmds, nodes, flow_version=4099, state_id=0x5b5eeffe):
    cmds = sorted(((s32(i), a, r) for i, a, r in cmds))
    nodes = sorted(s32(i) for i in nodes)
    c = ','.join('{"$0xe30a73b2":%d,"$0xfd24cf9c":%d,"$0x7c27f103":%d}' % x for x in cmds)
    n = ','.join('{"$0xe30a73b2":%d}' % i for i in nodes)
    state = ('{"$0x53149a19":%d,"$0xe30a73b2":%d,"$0xacec22be":0,"$0x8ef931f5":true,"$0x35500787":false,'
             '"$0x0b7eba0f":0}' % (flow_version, state_id))
    rest = ('"$0xab5cbcd4":[{"$0xa809de4f":0,"$0x0ecd6383":0,"$0x0ca56c64":0}],'
            '"$0x7abacb52":[{"$0xa809de4f":0,"$0x0ecd6383":0,"$0x58b8514d":0,"$0x4c968e5e":false}],'
            '"$0x93206268":[{"$0x7ba4461c":{"$data":"e9c8ff73-bac1-4ab1-9112-9bf353d531ab"}}]')
    inner = '{"$0xb1c573d9":{"$0x34a340f1":%s,"$0xaabfe8db":[%s],"$0xe528edb8":[%s],%s},"$0xd0b8cea6":[]}' % (state, c, n, rest)
    return ('{"$0x24d043f2":{"$0xd9851844":{"$0x45a134ec":%s}}}' % inner).encode()


def tags_section(cur, done, extra=()):
    tags = ([FLOW_CH[cur]] if cur else []) + [FLOW_DONE[n] for n in range(1, done + 1)] + list(extra)
    rows = ','.join('{"$0x964561c1":{"$data":"0x%08x"},"$0xc4a17a2d":0,"$0x75ccd129":0}' % t for t in tags)
    return ('{"$0x7a47cb05":{"$0x8496351d":{"$0x87fcfc4b":[%s]}}}' % rows).encode()


def completion_section(ids):
    rows = ','.join('{"$0xea0ddfb4":{"$data":"0x%08x"},"$0x56a4ee91":1}' % i for i in sorted(ids, key=s32))
    return ('{"$0x24d043f2":{"$0x5299e475":{"$0x45a134ec":{"$0x7ed0c5af":[%s]}}}}' % rows).encode()


def discovery_section(current_id, flags=0x100, extra_order=()):
    entries = ('{"$0xacec22be":{"$data":"0x%08x"},"$0x56df0684":%d}' % (current_id & fl.M32, flags))
    order = ','.join('{"$data":"0x%08x"}' % (i & fl.M32) for i in (current_id,) + tuple(extra_order))
    return ('{"$0x7a47cb05":{"$0x940e954d":{"$0xe7c7e525":[%s],"$0x84a65919":[%s]}}}' % (entries, order)).encode()


def _story_done_records():
    """One representative record for every non-optional chapter 5 mission before bil_preci: with the content tags
    fixing the save at chapter 5 (see tags_section), missions.read()'s own 'upNext' only looks at chapter >= 5
    missions, so chapters 1-4 don't need records here for it to compute bil_preci."""
    out = []
    for m in missions.MISSIONS:
        if m['optional'] or m['chapter'] < 5:
            continue
        if m['id'] == 'bil_preci':
            break
        for p in m['parts']:
            if p['records']:
                out.append(p['records'][0])
    return out


def save(remove=NM.REMOVE, nodes=(), extra_cmds=()):
    done = _story_done_records()
    count = len(done)
    story = NM.tasks.percent_for(count)
    total = story
    cmds = [(i, 1, 0) for i in remove] + list(extra_cmds)
    secs = [(fl.STATS, synth.stats_section([
                ('int32', 0x88b7a27f, 0, NM.CURRENT, 0),
                ('int32', 0x702d5a0c, 0, 'story000', 0),
                ('float', 0xd3526971, 0xae6e9c22, 'story000', story),
                ('float', 0xd3526971, 0, 'story000', total)])),
            (socialposts.SEC_TAGS, tags_section(5, 4)),
            (F.SEC, flow_section(cmds, nodes)),
            (socialposts.SEC_COMPLETION, completion_section(done)),
            (NM.DISCOVERY, discovery_section(NM.CURRENT))]
    return synth.container(secs)


class Read(unittest.TestCase):
    def test_stuck_offered(self):
        f = NM.read_fix(fl.Save(save()))
        self.assertEqual(f, {'key': 'nextMission', 'name': NM.NAME, 'state': 'stuck', 'canFix': True, 'status': 'experimental'})

    def test_in_storyfixes_read(self):
        got = F.read(save())
        self.assertIn('nextMission', [f['key'] for f in got['fixes']])

    def test_missing_gate_command_not_offered(self):
        remove = set(NM.REMOVE) - {0xf729f426}
        self.assertIsNone(NM.read_fix(fl.Save(save(remove=remove))))

    def test_already_recorded_not_offered(self):
        # bil_preci's own record already posted: the hand-off has already happened (or started differently)
        b = save()
        s = fl.Save(b)
        t = json.loads(s.text(socialposts.SEC_COMPLETION))
        rows = t['$0x24d043f2']['$0x5299e475']['$0x45a134ec']['$0x7ed0c5af']
        rows.append({'$0xea0ddfb4': {'$data': '0x%08x' % NM.CURRENT}, '$0x56a4ee91': 1})
        s.set_text(socialposts.SEC_COMPLETION, json.dumps(t, separators=(',', ':')).encode())
        self.assertIsNone(NM.read_fix(s))

    def test_wrong_chapter_not_offered(self):
        secs_b = save()
        s = fl.Save(secs_b)
        s.set_text(socialposts.SEC_TAGS, tags_section(4, 3))
        self.assertIsNone(NM.read_fix(s))

    def test_finish_id_already_finished_not_offered(self):
        b = save(nodes=(0x94173328,))    # one FINISH id already in the node list: refuse rather than double up
        self.assertIsNone(NM.read_fix(fl.Save(b)))


class Apply(unittest.TestCase):
    def test_applies_and_verifies(self):
        b = save()
        out, log = NM.apply(b)
        self.assertEqual(log, [{'kind': 'storyFix', 'fix': 'nextMission', 'label': NM.NAME, 'name': NM.NAME}])
        after = fl.Save(out)
        _, _, cmds, nodes = NM._lists(after.text(NM.SEC))
        active = {i & fl.M32 for i, *_ in cmds}
        finished = {i & fl.M32 for i, _ in nodes}
        self.assertTrue(NM.START <= active)
        self.assertFalse(active & NM.REMOVE)
        self.assertTrue(NM.FINISH <= finished)
        self.assertNotIn(NM.TARGET, finished)
        records = NM.tasks.records(after)
        self.assertIn((NM.CURRENT, 1), records)
        self.assertEqual(missions.read(out)['upNext'], 'bil_pent')
        stats = fl.Stats(after.text(fl.STATS))
        self.assertEqual(stats.value(0x88b7a27f, owner=NM.CURRENT), 1)
        self.assertEqual(stats.value(0x702d5a0c, owner='story000'), NM.CURRENT)

    def test_idempotent_second_apply_refuses(self):
        b, _ = NM.apply(save())
        with self.assertRaises(fl.FeatureError) as cm:
            NM.apply(b)
        self.assertEqual(str(cm.exception), 'fix_not_applicable')

    def test_not_stuck_refuses(self):
        remove = set(NM.REMOVE) - {0xf729f426}
        with self.assertRaises(fl.FeatureError) as cm:
            NM.apply(save(remove=remove))
        self.assertEqual(str(cm.exception), 'fix_not_applicable')

    def test_via_storyfixes_dispatcher(self):
        b, log = F.apply(save(), {'nextMission': True})
        self.assertTrue(log and log[0]['fix'] == 'nextMission')
        after = fl.Save(b)
        self.assertEqual(missions.read(b)['upNext'], 'bil_pent')

    def test_prior_story_records_kept(self):
        # every story record the save already had stays recorded; the fix only adds bil_preci's own
        before = fl.Save(save())
        prior = {i for i, kind in NM.tasks.records(before) if kind in (1, 3)}
        out, _ = NM.apply(save())
        after_ids = {i for i, kind in NM.tasks.records(fl.Save(out)) if kind in (1, 3)}
        self.assertTrue(prior <= after_ids)
        self.assertEqual(after_ids - prior, {NM.CURRENT})


if __name__ == '__main__':
    unittest.main()
