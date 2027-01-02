"""NPC swap's "now" line gets a third, honest signal (1.63.2, cacheintact), on top of 1.60.0's npcnow and 1.63.1's
REPORTED tier. A look's evidence tag (Proven on PS5/Xbox, Confirmed by players, or Reported once) now shows next to its
name in "Lucia now: X", the same tag the character's card already carries. And when the look that's "now" is an
untested, generated one (the engine's 'gen': charlooks.PRESETS[...]['gen']), whose drawing-data cache this save still
carries (c.cacheMissing === False), and the save shown is the download exactly as it came off the console (no Save
edits this session: clNowOf's !s.modified, not the read-back of our own write) — the row adds a quiet, plainly-worded
note: the look's data survived a real console round trip. That's not proof it renders right on screen, only that the
game didn't discard or reset it; it never claims more, and it never shows once a stronger tag (proven/players/reported)
already does. On test_charlooks_157's small synthetic save (nothing here is from a real save); 'ali' stands in for an
untested generated preset the way Kodak (tal_kb) did in a player's real PS5 download."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import shutil
import tempfile
import unittest

import synth  # noqa: F401  (puts engine on sys.path)
import charlooks as L
import test_charlooks_157 as CL
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
INTACT = 'Its drawing data is intact in this save, from a real console (not yet confirmed how it looks in game)'
WARN = 'Written without the game’s drawing data'
LOOK = ['face', 'hair', 'body']


def ali():
    """The synthetic save with Ali's look written on Lucia: a real 'gen' (generated, never tested) preset."""
    out, _ = CL.go(CL.save(), 'lucia', preset='ali', parts=LOOK)
    return out


def mandy():
    """A PROVEN preset written on Lucia, for the tag-next-to-the-name check."""
    out, _ = CL.go(CL.save(), 'lucia', preset='mandy', parts=LOOK)
    return out


class Engine(unittest.TestCase):
    def test_ali_is_generated_and_its_cache_is_intact(self):
        """'ali' ('gen': True, never tested) writes clean: the engine's own records say so, cache included."""
        self.assertTrue(L.PRESETS[('lucia', 'ali')]['gen'])
        self.assertNotIn(('lucia', 'ali'), L.PROVEN)
        self.assertNotIn('ali', L.PLAYER_CONFIRMED)
        self.assertNotIn('ali', L.REPORTED)
        c = L.read(ali())['characters']['lucia']
        self.assertEqual(c['now'], 'ali')
        self.assertFalse(c['cacheMissing'])

    def test_mandy_is_proven_not_generated(self):
        """Mandy (PROVEN) isn't a 'gen' preset: the intact note is for untested looks only, never a proven one."""
        self.assertNotIn('gen', L.PRESETS[('lucia', 'mandy')])
        self.assertIn(('lucia', 'mandy'), L.PROVEN)


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const R = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
// 1.71.0 upstream sync: nsCard now also calls bbStreakLook (Vicki's hair-streak note), defined earlier in the file
// (outside the EXPCODES slice below), so it's pulled in on its own and prepended.
const streakSrc = js.slice(js.indexOf('  function bbStreakLook(file, who) {'), js.indexOf('  function bbStreakHtml(file, who) {'));
const src = streakSrc + js.slice(js.indexOf("  // ---- EXPCODES' FORK: CHARACTER GLITCHES"), js.indexOf('  // ---- salon safety'));
const calls = [];
const ctx = {
  S: {items: {f: {charLooks: R}}, wd: {who: 'lucia', exp: true}, slot: 'f', tab: 'npcswap', keep: {}}, esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, T: s => s, nf: new Intl.NumberFormat('en-US'), riskTag: r => `<risk:${r}>`, isAuto: () => false, testedBadge: k => `<tested:${k}>`, expMark: () => '<exp>', sign: k => `<sign:${k}>`,
  wd3Fold: (k, s, b) => `<fold ${s}>${b}</fold>`, wd3Problem: x => `<problem ${x.title}>`, ERR: {}, D: {}, draftOf: f => ctx.D,
  mdFreeSlot: () => '9dc7a0b3', ofLeft: () => 3, slotOf: () => 'f', toast: m => { ctx.last = m; },
  wdRender() { calls.push('wdRender'); }, renderPending() {}, renderCounts() {}, $: () => null, $$: () => [], CSS: {escape: s => s},
  localStorage: {getItem: () => null, setItem: () => {}}, loading: t => `<loading ${t}>`,
  whoName: w => (w === 'jason' ? 'Jason' : 'Lucia'), findGo: g => calls.push('findGo:' + JSON.stringify(g)),
  api: async u => { calls.push('api:' + u); return {}; }, setTimeout: () => {},
  document: {addEventListener() {}, activeElement: null, body: {}}, main: {querySelector: () => null}, mmJoaat: t => t,
  JSON, Object, Array, Number, String, console, Promise, Set, Map, Math, Date,
};
vm.runInNewContext(src + '\nthis.exported = {panelNpcSwap, MC};', ctx);
const A = ctx.exported, out = {};
A.MC.data.f = {characters: {lucia: {kits: []}, jason: {kits: []}}, models: [], model: 'd058819f', modelName: 'Lucia'};
const row = (s) => { ctx.SLOT = s; A.MC.ref.f = s.applied;
  const h = A.panelNpcSwap(s), i = h.indexOf('class="ns-who-card is-lucia');
  return h.slice(i, h.indexOf('</button>', i)); };
out.freshIntact = row({file: 'f', applied: null, modified: false});                 // fresh download, cache intact
out.freshNoNote = row({file: 'f', applied: null, modified: false});                // (duplicate call, cheap: same state)
out.afterSave = row({file: 'f', applied: {charLooks: {}}, modified: true});         // our own Save edits this session
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Page(unittest.TestCase):
    def render(self, b, cache_missing):
        r = L.read(b, lazy=False)   # 'ali' is a 'gen' preset: only in the list once presets aren't lazy (GitHub #312-style)
        r['characters']['lucia']['cacheMissing'] = cache_missing
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, 'read.json')
            with open(a, 'w') as fh:
                json.dump(r, fh)
            proc = nodescript.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js'), a], capture_output=True, text=True, timeout=180)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        return json.loads(proc.stdout)

    def test_intact_note_on_a_fresh_download_with_its_cache(self):
        """An untested (generated) look, its cache present, the download exactly as it came off the console: the
        intact note shows, and the render-cache warning does not (they can't both be true at once)."""
        o = self.render(ali(), cache_missing=False)
        self.assertIn(INTACT, o['freshIntact'])
        self.assertNotIn(WARN, o['freshIntact'])

    def test_no_note_when_the_cache_is_missing(self):
        """Same look, but the save says its drawing data is missing: the old warning shows, the new note does not."""
        o = self.render(ali(), cache_missing=True)
        self.assertNotIn(INTACT, o['freshIntact'])
        self.assertIn(WARN, o['freshIntact'])

    def test_no_note_once_this_session_wrote_it(self):
        """The same look, cache intact, but Save edits were pressed this session: writing it ourselves proves
        nothing, so the note is withheld even though cacheMissing is False."""
        o = self.render(ali(), cache_missing=False)
        self.assertNotIn(INTACT, o['afterSave'])

    def test_no_note_for_a_proven_look(self):
        """Mandy is PROVEN already: the stronger tag applies, and the intact note never piles on top of it."""
        o = self.render(mandy(), cache_missing=False)
        self.assertNotIn(INTACT, o['freshIntact'])
        self.assertIn('Proven on PS5/Xbox', o['freshIntact'])

    def test_source(self):
        """The intact note is gated on the look being generated, the cache present, and the download unmodified
        this session; it only fires once no evidence tag already covers the look."""
        self.assertIn('const intact = !tag && named.gen && !s.modified && c.cacheMissing === false;', APP)
        self.assertIn('ns-who-intact', APP)

    def test_i18n(self):
        """The new note, without an em or en dash, in all 14 languages."""
        self.assertNotIn('\u2014', INTACT)
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(INTACT)
            self.assertTrue(v, code)
            self.assertNotEqual(v, INTACT, code)
            self.assertNotIn('\u2014', v, code)
            self.assertNotIn('\u2013', v, code)


if __name__ == '__main__':
    unittest.main()
