"""savediff.compare(): a generic, read-only JSON diff between two saves, used nowhere else so every shape it can meet
(an added key, a removed key, a changed leaf, a whole section only one side has, identical sections left out) is
checked directly against synthetic saves (synth.container): nothing here is a real save or real game data."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import savediff

SEC_A, SEC_B, SEC_ONLY_A = 0x11111111, 0x22222222, 0x33333333


def _save(sections):
    return synth.container(sections)


class Compare(unittest.TestCase):
    def test_identical_saves_report_nothing(self):
        s = _save([(SEC_A, b'{"$0x1":1,"$0x2":"x"}')])
        out = savediff.compare(s, s)
        self.assertEqual(out['sections'], [])
        self.assertFalse(out['truncated'])

    def test_changed_leaf(self):
        a = _save([(SEC_A, b'{"$0x1":1,"$0x2":"x"}')])
        b = _save([(SEC_A, b'{"$0x1":2,"$0x2":"x"}')])
        out = savediff.compare(a, b)
        self.assertEqual(len(out['sections']), 1)
        sec = out['sections'][0]
        self.assertEqual(sec['section'], '%08x' % SEC_A)
        self.assertEqual(len(sec['changes']), 1)
        ch = sec['changes'][0]
        self.assertEqual(ch['before'], '1')
        self.assertEqual(ch['after'], '2')
        self.assertEqual(ch['kind'], 'int')

    def test_added_and_removed_keys(self):
        a = _save([(SEC_A, b'{"$0x1":1}')])
        b = _save([(SEC_A, b'{"$0x1":1,"$0x2":"new"}')])
        out = savediff.compare(a, b)
        ch = out['sections'][0]['changes']
        self.assertEqual(len(ch), 1)
        self.assertIsNone(ch[0].get('before'))
        self.assertEqual(ch[0]['after'], '"new"')

    def test_section_only_in_one_save(self):
        a = _save([(SEC_A, b'{"$0x1":1}')])
        b = _save([(SEC_A, b'{"$0x1":1}'), (SEC_ONLY_A, b'{"$0x1":5}')])
        out = savediff.compare(a, b)
        only = [s for s in out['sections'] if s['section'] == '%08x' % SEC_ONLY_A][0]
        self.assertEqual(only['onlyIn'], 'b')
        self.assertEqual(only['changes'], [])

    def test_nested_object_recurses(self):
        a = _save([(SEC_A, b'{"$0x1":{"$0xa":1,"$0xb":2}}')])
        b = _save([(SEC_A, b'{"$0x1":{"$0xa":1,"$0xb":3}}')])
        out = savediff.compare(a, b)
        ch = out['sections'][0]['changes']
        self.assertEqual(len(ch), 1)
        self.assertEqual(ch[0]['before'], '2')
        self.assertEqual(ch[0]['after'], '3')

    def test_array_element_changed(self):
        a = _save([(SEC_A, b'{"$0x1":[1,2,3]}')])
        b = _save([(SEC_A, b'{"$0x1":[1,9,3]}')])
        out = savediff.compare(a, b)
        ch = out['sections'][0]['changes']
        self.assertEqual(len(ch), 1)
        self.assertEqual(ch[0]['before'], '2')
        self.assertEqual(ch[0]['after'], '9')

    def test_multiple_sections_both_diffed(self):
        a = _save([(SEC_A, b'{"$0x1":1}'), (SEC_B, b'{"$0x1":1}')])
        b = _save([(SEC_A, b'{"$0x1":2}'), (SEC_B, b'{"$0x1":2}')])
        out = savediff.compare(a, b)
        self.assertEqual({s['section'] for s in out['sections']}, {'%08x' % SEC_A, '%08x' % SEC_B})

    def test_summary_counts(self):
        a = _save([(SEC_A, b'{"$0x1":1,"$0x2":1}')])
        b = _save([(SEC_A, b'{"$0x1":2,"$0x2":2}')])
        out = savediff.compare(a, b)
        s = savediff.summary(out)
        self.assertEqual(s, [{'section': '%08x' % SEC_A, 'name': None, 'onlyIn': None, 'count': 2}])

    def test_not_a_save_raises_diff_error(self):
        with self.assertRaises(savediff.DiffError):
            savediff.compare(b'not a save', b'also not a save')


if __name__ == '__main__':
    unittest.main()
