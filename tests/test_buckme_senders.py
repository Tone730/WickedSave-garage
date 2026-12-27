# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""BuckMe pending deposit senders (engine/money.py: PENDING_SENDERS and the BuckMe pending account's 'from'/'sender'
support), ported from Vice Custom (NexusRisen/Vice-Custom, GPL-3.0; CREDITS.md). Covers: all 13 senders (anonymous
plus 12 GTA VI contacts) being defined with unique, nonzero hashes, and a queued deposit's sender persisting across a
reload (patch -> scan) and surviving a later edit that omits 'from', plus relabeling an already-queued amount to a
different sender (and back to anonymous) without changing its value."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, test_money_pending.py, when run on their own

import synth  # noqa: F401  (adds engine/ to sys.path as a side effect, same as test_money_pending.py)
import money
import test_money_pending as tmp_mod

EXPECTED_SENDERS = [
    'anonymous', 'moses', 'dunk', 'brian', 'cal', 'randy', 'pete',
    'yasmani', 'kenton', 'billy', 'andy', 'bret', 'tyrone',
]


class BuckMeSenderTests(unittest.TestCase):
    def test_all_13_senders_defined_and_unique(self):
        self.assertEqual(list(money.PENDING_SENDERS.keys()), EXPECTED_SENDERS)
        non_zero = [v[0] for k, v in money.PENDING_SENDERS.items() if k != 'anonymous']
        self.assertEqual(len(non_zero), 12)
        self.assertEqual(len(set(non_zero)), 12)
        self.assertTrue(all(h != 0 for h in non_zero))

    def test_sender_persists_across_reload_and_relabel(self):
        raw = tmp_mod.make_save(tier=4, pending_qty=0)
        info = money.scan(raw)
        pend = next(x for x in info['items'] if x['kind'] == 'pending')
        self.assertEqual(pend['sender'], 'anonymous')
        self.assertEqual(pend['senders'], EXPECTED_SENDERS)

        # 1. Queue $500,000 from Moses Watkins
        patched, _ = money.patch(raw, [{
            'inv': pend['inv'], 'idx': pend['idx'],
            'value': 0, 'newValue': 500000, 'from': 'moses',
        }])
        p2 = next(x for x in money.scan(patched)['items'] if x['kind'] == 'pending')
        self.assertEqual(p2['value'], 500000)
        self.assertEqual(p2['sender'], 'moses')
        self.assertEqual(p2['anonymous'], 0)

        # 2. Raise to $1,000,000 WITHOUT passing 'from' -> must preserve Moses Watkins
        patched2, _ = money.patch(patched, [{
            'inv': p2['inv'], 'idx': p2['idx'],
            'value': 500000, 'newValue': 1000000,
        }])
        p3 = next(x for x in money.scan(patched2)['items'] if x['kind'] == 'pending')
        self.assertEqual(p3['value'], 1000000)
        self.assertEqual(p3['sender'], 'moses')
        self.assertEqual(p3['anonymous'], 0)

        # 3. Relabel in place at the SAME amount ($1,000,000) -> Tyrone
        patched3, log3 = money.patch(patched2, [{
            'inv': p3['inv'], 'idx': p3['idx'],
            'value': 1000000, 'newValue': 1000000, 'from': 'tyrone',
        }])
        p4 = next(x for x in money.scan(patched3)['items'] if x['kind'] == 'pending')
        self.assertEqual(p4['value'], 1000000)
        self.assertEqual(p4['sender'], 'tyrone')
        self.assertTrue(any(e.get('what') == 'pending_sender' and e.get('from') == 'tyrone' for e in log3))

        # 4. Relabel back to Anonymous at the same amount
        patched4, _ = money.patch(patched3, [{
            'inv': p4['inv'], 'idx': p4['idx'],
            'value': 1000000, 'newValue': 1000000, 'from': 'anonymous',
        }])
        p5 = next(x for x in money.scan(patched4)['items'] if x['kind'] == 'pending')
        self.assertEqual(p5['sender'], 'anonymous')
        self.assertEqual(p5['anonymousTotal'], 1000000)

    def test_bad_sender_rejected(self):
        raw = tmp_mod.make_save(tier=4, pending_qty=0)
        pend = next(x for x in money.scan(raw)['items'] if x['kind'] == 'pending')
        with self.assertRaises(money.SaveError):
            money.patch(raw, [{'inv': pend['inv'], 'idx': pend['idx'], 'value': 0, 'newValue': 500000, 'from': 'nobody'}])


if __name__ == '__main__':
    unittest.main()
