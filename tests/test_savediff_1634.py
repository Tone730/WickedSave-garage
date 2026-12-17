"""1.63.4 (savediff): Save data gets a "Compare with another save" tool at the top of its home screen - read-only,
nothing is written. Built on engine/savediff.py (compare two saves section by section, already written and tested
this session) plus savebrowse's own labels, the same ones the rest of Save data already shows. Inspired by forks'
own "what changed" / comparison features (ViceHex's "verifies the rebuilt round trip", "focused appearance
comparison"), reimplemented here as a plain read-only diff over the save's own sections.

Covers the pure-rendering functions (sdDiffRow, sdDiffResult) in a Node harness, and static source/i18n checks; no
browser, no real save data needed (these functions take whatever shape engine/savediff.py's compare()/summary()
already produce, tested on their own in test_savediff.py and test_savediff_api.py)."""
import json
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'vi', 'zh-CN', 'zh-TW')

NEW = ['Compare with another save', 'See every value that differs between this save and another one you have open. Nothing is changed.',
       'Compare with', 'Comparing…', 'One of these saves isn’t open any more. Pick another.', 'That save is too damaged to compare.',
       'No differences found between the two saves.', 'There were too many differences to show them all. Showing what fits.',
       'There were too many differences in this section to show them all.', 'Too much to show here in full.', 'This save:',
       'Not there', 'Only in this save', 'Only in Autosave', 'Only in Manual save {0}', 'Manual save {0}:']

START = '  // 1.63.4 (savediff): what differs between this save'
END = '  function panelData(s) {'


class Source(unittest.TestCase):
    def test_functions_and_wiring_present(self):
        self.assertIn('const sdDiffRow = (c, otherName) =>', APP)
        self.assertIn('function sdDiffResult(diff, otherName)', APP)
        self.assertIn('async function sdDiffGo(file)', APP)
        self.assertIn('data-act="sd-diff-go"', APP)
        self.assertIn("if (a === 'sd-diff-go') { sdDiffGo(S.slot); return; }", APP)
        self.assertIn("if (a === 'sd-diff-clear')", APP)
        self.assertIn("e.target.matches?.('[data-sd-diff-with]')", APP)
        self.assertIn("'/api/savediff?fileA='", APP)

    def test_find_a_feature_entry(self):
        self.assertIn("['Compare with another save', [W_EDIT, 'Save data'],", APP)

    def test_never_fetches_on_selection_alone(self):
        # changing the <select> only updates sd.diffWith; the fetch is sdDiffGo, fired by the Compare button alone
        line = next(x for x in APP.splitlines() if 'data-sd-diff-with' in x and 'addEventListener' in x)
        self.assertNotIn('api(', line)
        self.assertNotIn('sdDiffGo', line)

    def test_every_new_text_in_every_language(self):
        for text in NEW:
            for code in LANGS:
                d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
                self.assertIn(text, d, f'{code}: {text}')
                self.assertTrue(d[text], f'{code}: {text}')
                self.assertNotEqual(d[text], text, f'{code}: {text}')
                self.assertNotIn('—', d[text], f'{code}: {text}')


PAGE_JS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const js = fs.readFileSync(process.argv[1], 'utf8');
const start = js.indexOf("  // 1.63.4 (savediff): what differs between this save");
const end = js.indexOf('  function panelData(s) {');
const src = js.slice(start, end);
const means = [];
const ctx = {
  esc: v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c])),
  ic: n => `<i:${n}>`, nf: new Intl.NumberFormat('en-US'),
  meansTag: m => { means.push(m); return `<means ${m.kind}:${m.text}>`; },
  pp3Problem: (what, fix) => `<problem>${what}</problem>`,
  ERR: {internal: 'Something went wrong. Open the details below.'},
  sortedSlots: () => [], pendingDec: () => false, label: () => '', S: {sd: {}, state: {}}, api: async () => ({}), renderMain() {},
  JSON, Object, Array, Number, String, console, Math,
};
vm.runInNewContext(src + '\nthis.exported = {sdDiffRow, sdDiffResult};', ctx);
const A = ctx.exported, out = {};
out.noDiffs = A.sdDiffResult({result: {sections: [], truncated: false}}, 'Autosave');
out.failedNoSlot = A.sdDiffResult({failed: 'no_slot'}, 'Autosave');
out.failedBadRequest = A.sdDiffResult({failed: 'bad_request'}, 'Autosave');
out.failedOther = A.sdDiffResult({failed: 'internal'}, 'Autosave');
out.truncatedTop = A.sdDiffResult({result: {truncated: true, sections: [
  {section: 'deadbeef', name: 'Cash', changes: [{path: ['Cash on hand'], kind: 'int', before: '100', after: '500'}]}
]}}, 'Autosave');
out.onlyInA = A.sdDiffResult({result: {sections: [{section: '00000001', name: null, onlyIn: 'a', changes: []}]}}, 'Manual save 2');
out.onlyInB = A.sdDiffResult({result: {sections: [{section: '00000001', name: null, onlyIn: 'b', changes: []}]}}, 'Manual save 2');
out.sectionTruncated = A.sdDiffResult({result: {sections: [{section: 'cafef00d', name: 'Items', truncated: true,
  changes: [{path: ['Items', 'a'], kind: 'truncated', why: 'too_many'}]}]}}, 'Autosave');
out.withMeans = A.sdDiffResult({result: {sections: [{section: '11111111', name: 'Stats', changes: [
  {path: ['owner'], kind: 'int', before: '7', after: '9', beforeMeans: {kind: 'who', text: 'Lucia'}, afterMeans: {kind: 'who', text: 'Jason'}}
]}]}}, 'Autosave');
out.addedRemoved = A.sdDiffResult({result: {sections: [{section: '22222222', name: 'Flags', changes: [
  {path: ['newFlag'], kind: 'bool', before: null, after: 'true'},
  {path: ['oldFlag'], kind: 'bool', before: 'true', after: null}
]}]}}, 'Autosave');
console.log(JSON.stringify({out, means}));
"""


@unittest.skipUnless(shutil.which('node'), 'Node.js is not installed')
class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proc = subprocess.run(['node', '-e', PAGE_JS, str(ROOT / 'ui' / 'app.js')], capture_output=True, text=True, timeout=60)
        if proc.returncode:
            raise AssertionError(proc.stderr)
        payload = json.loads(proc.stdout)
        cls.out, cls.means = payload['out'], payload['means']

    def test_no_differences(self):
        self.assertIn('No differences found between the two saves.', self.out['noDiffs'])

    def test_failed_no_slot(self):
        self.assertIn('One of these saves isn’t open any more. Pick another.', self.out['failedNoSlot'])

    def test_failed_bad_request(self):
        self.assertIn('That save is too damaged to compare.', self.out['failedBadRequest'])

    def test_failed_other_falls_back_to_generic_internal_error(self):
        self.assertIn('Something went wrong. Open the details below.', self.out['failedOther'])

    def test_truncated_result_shows_a_note_and_still_shows_the_section(self):
        self.assertIn('There were too many differences to show them all. Showing what fits.', self.out['truncatedTop'])
        self.assertIn('Cash on hand', self.out['truncatedTop'])
        self.assertIn('This save:', self.out['truncatedTop'])

    def test_only_in_this_save(self):
        self.assertIn('Only in this save', self.out['onlyInA'])

    def test_only_in_the_other_save(self):
        self.assertIn('Only in Manual save 2', self.out['onlyInB'])

    def test_section_truncated_entry(self):
        self.assertIn('Too much to show here in full.', self.out['sectionTruncated'])

    def test_means_shown_for_both_sides_when_present(self):
        self.assertIn({'kind': 'who', 'text': 'Lucia'}, self.means)
        self.assertIn({'kind': 'who', 'text': 'Jason'}, self.means)

    def test_added_and_removed_show_not_there(self):
        self.assertEqual(self.out['addedRemoved'].count('Not there'), 2)


if __name__ == '__main__':
    unittest.main()
