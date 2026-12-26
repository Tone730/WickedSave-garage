"""REPORTED (1.63.1, reportedonce): a single, not-yet-corroborated report of a look (charlooks.REPORTED, {who,
platform, result: 'working' | 'not_shown', note, source}), read() and generated() carry it as 'reported', outranked
by PLAYER_CONFIRMED and PROVEN (a stronger, already-corroborated claim beats one report). The page's NPC swap shows it
as its own tier ("Reported working (unconfirmed)" or "Reported not to show (unconfirmed)"), between "Confirmed by
players" and "Not tested yet". On test_charlooks_157's small synthetic save (nothing here comes from a real save)."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest
from unittest import mock

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_charlooks_157 as CL

# andrea: a hand-authored ("src": "game") Lucia look, like PLAYER_CONFIRMED's real entries. ali: a generated Lucia
# look (src: "gen"), to exercise generated()'s gate (it only covers 'gen' presets; andrea never shows up there).
FIXTURE = {'andrea': {'who': 'lucia', 'platform': 'PS5', 'result': 'not_shown', 'note': 'Came back as plain Lucia', 'source': 'a fixture'},
           'ali': {'who': 'lucia', 'platform': 'Xbox', 'result': 'working', 'note': '', 'source': 'a fixture'}}


class Engine(unittest.TestCase):
    def test_the_table(self):
        """REPORTED is {look id: {who, platform, result, note, source}} of real looks."""
        self.assertIsInstance(L.REPORTED, dict)
        ids = {pid for _, pid in L.PRESETS}
        for pid, e in L.REPORTED.items():
            self.assertIn(pid, ids, pid)
            self.assertIn(e.get('result'), ('working', 'not_shown'), pid)
            self.assertTrue(e.get('platform'), pid)
            for k in ('note', 'source'):
                self.assertIsInstance(e.get(k, ''), str, (pid, k))

    def test_real_jada_watts_entry(self):
        """The real entry (jada_watts, not_shown) shows as 'reported' and nowhere claims to be confirmed."""
        r = L.read(CL.save())
        p = next(p for p in r['presets']['lucia'] if p['id'] == 'jada_watts')
        self.assertEqual(p['reported']['result'], 'not_shown')
        self.assertNotIn('playerConfirmed', p)
        self.assertFalse(L.proven(p))

    def test_without_reports_nothing_says_it(self):
        with mock.patch.dict(L.REPORTED, clear=True), mock.patch.dict(L.PLAYER_CONFIRMED, clear=True):
            full = L.read(CL.save())
            self.assertFalse(any('reported' in p or 'playerConfirmed' in p for w in L.WHO for p in full['presets'][w]))
            g = L.generated()
            self.assertEqual(g, {w: L._GEN[w] + L._GEN_LIB[w] for w in L.WHO})

    def test_fixture_entry_is_read(self):
        """andrea is hand-authored ("src": "game"), so read() carries it whether or not lazy is set; ali is generated
        ("src": "gen"), so lazy leaves it out of read() (it comes from generated() instead, GET /api/charlooks/presets)."""
        with mock.patch.dict(L.REPORTED, FIXTURE, clear=True), mock.patch.dict(L.PLAYER_CONFIRMED, clear=True):
            andrea = {'platform': 'PS5', 'result': 'not_shown', 'note': 'Came back as plain Lucia', 'source': 'a fixture'}
            ali = {'platform': 'Xbox', 'result': 'working', 'note': '', 'source': 'a fixture'}
            for lazy in (False, True):
                r = L.read(CL.save(), lazy=lazy)
                got = {(w, p['id']): p['reported'] for w in L.WHO for p in r['presets'][w] if 'reported' in p}
                want = {('lucia', 'andrea'): andrea}
                if not lazy:                         # ali is generated: lazy leaves generated looks out of read()
                    want[('lucia', 'ali')] = ali
                self.assertEqual(got, want, lazy)
            # ali is the generated one, so it (and only it) shows up via generated() (GET /api/charlooks/presets)
            gen = {(w, p['id']): p['reported'] for w, g in L.generated().items() for p in g if p.get('reported')}
            self.assertEqual(gen, {('lucia', 'ali'): ali})

    def test_player_confirmed_and_proven_outrank_a_report(self):
        """A look already PLAYER_CONFIRMED or PROVEN never also shows 'reported': the stronger claim wins, not both."""
        with mock.patch.dict(L.REPORTED, {'andrea': {'who': 'lucia', 'platform': 'PS5', 'result': 'working', 'note': '', 'source': 'x'}}, clear=True), \
             mock.patch.dict(L.PLAYER_CONFIRMED, {'andrea': {'who': 'lucia', 'platform': 'PS5', 'note': '', 'source': 'y'}}, clear=True):
            r = L.read(CL.save())
            p = next(p for p in r['presets']['lucia'] if p['id'] == 'andrea')
            self.assertIn('playerConfirmed', p)
            self.assertNotIn('reported', p)
        with mock.patch.dict(L.REPORTED, {'mandy': {'who': 'lucia', 'platform': 'PS5', 'result': 'working', 'note': '', 'source': 'x'}}, clear=True):
            r = L.read(CL.save())
            p = next(p for p in r['presets']['lucia'] if p['id'] == 'mandy')
            self.assertIs(p['tested'], True)                       # PROVEN, read()'s own 'tested' flag
            self.assertNotIn('reported', p)

    def test_who_mismatch_is_ignored(self):
        """A report for 'who' doesn't show on the other character (same guard as PLAYER_CONFIRMED)."""
        with mock.patch.dict(L.REPORTED, {'cal': {'who': 'lucia', 'platform': 'PS5', 'result': 'working', 'note': '', 'source': 'x'}}, clear=True):
            r = L.read(CL.save())
            p = next(p for p in r['presets']['jason'] if p['id'] == 'cal')
            self.assertNotIn('reported', p)


if __name__ == '__main__':
    unittest.main()
