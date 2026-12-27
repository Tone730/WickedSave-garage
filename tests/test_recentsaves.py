# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Recent saves (engine/recentsaves.py): a dated history of edited saves kept in data/recent-saves, ported from
Vice Custom (NexusRisen/Vice-Custom, GPL-3.0; CREDITS.md). Covers: archiving a 'saved_edit' work-in-progress
checkpoint and replacing it on the next save of the same session+slot, archiving a permanent 'saved_copy'/'sent_ps5'
entry and dropping any WIP checkpoint of the same bytes, the Downloads mirror, listing newest-first, pruning past
MAX_ENTRIES, get_entry and delete_entry refusing a path outside recent-saves, and invalid input. Nothing here touches
a real save or goes to the network."""
import json
import pathlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'engine'))

import recentsaves as R  # noqa: E402
import synth  # noqa: E402

SARC1 = 'SARC0001'
AUTOSAVE = 'memory.dat'


class RecordAndList(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'
        self.dl = Path(self.tmp.name) / 'downloads'

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_and_list_one_entry(self):
        meta = R.record(self.data, b'hello world', SARC1, action='saved_copy', platform='local',
                         mission='Test Mission', changes=['Money: 500000'], downloads_dir=self.dl)
        self.assertEqual(meta['innerName'], SARC1)
        self.assertEqual(meta['action'], 'saved_copy')
        self.assertEqual(meta['actionLabel'], 'Saved copy')
        self.assertEqual(meta['platformLabel'], 'PC')
        self.assertEqual(meta['mission'], 'Test Mission')
        self.assertEqual(meta['changes'], ['Money: 500000'])
        self.assertEqual(meta['size'], len(b'hello world'))
        self.assertIsNotNone(meta['downloadsPath'])
        self.assertTrue(Path(meta['downloadsPath']).is_file())
        self.assertNotIn('sessionKey', meta)       # never leaked to the caller

        entries = R.list_entries(self.data)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['id'], meta['id'])

    def test_autosave_slot_label(self):
        meta = R.record(self.data, b'x' * 32, AUTOSAVE, action='saved_edit', session_key='s1')
        self.assertEqual(meta['slotLabel'], 'Autosave')

    def test_manual_slot_label(self):
        meta = R.record(self.data, b'x' * 32, 'SARC0003', action='saved_edit', session_key='s1')
        self.assertEqual(meta['slotLabel'], 'Manual save 4')     # SARC0003 -> 0-based 3 -> "Manual save 4"

    def test_wip_checkpoint_replaced_on_resave(self):
        """Saving the same open session+slot again replaces the earlier work-in-progress checkpoint (one entry, not two)."""
        first = R.record(self.data, b'version one', SARC1, action='saved_edit', session_key='sess-A',
                          mirror_downloads=False)
        second = R.record(self.data, b'version two, longer', SARC1, action='saved_edit', session_key='sess-A',
                           mirror_downloads=False)
        self.assertEqual(first['id'], second['id'])              # same checkpoint id, reused
        entries = R.list_entries(self.data)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['size'], len(b'version two, longer'))

    def test_different_sessions_get_separate_checkpoints(self):
        R.record(self.data, b'a' * 10, SARC1, action='saved_edit', session_key='sess-A', mirror_downloads=False)
        R.record(self.data, b'b' * 10, SARC1, action='saved_edit', session_key='sess-B', mirror_downloads=False)
        self.assertEqual(len(R.list_entries(self.data)), 2)

    def test_permanent_snapshot_drops_matching_wip_checkpoint(self):
        """A permanent save (saved_copy/sent_ps5/sent_xbox) of the exact same bytes replaces a WIP checkpoint of them,
        so the player never sees a duplicate card for the same save moment."""
        raw = b'same bytes, now permanent'
        R.record(self.data, raw, SARC1, action='saved_edit', session_key='sess-A', mirror_downloads=False)
        self.assertEqual(len(R.list_entries(self.data)), 1)
        R.record(self.data, raw, SARC1, action='saved_copy', mirror_downloads=False)
        entries = R.list_entries(self.data)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['action'], 'saved_copy')      # the WIP one is gone, the permanent one stays

    def test_original_backup_is_recorded_once(self):
        """A second original_backup of identical bytes for the same slot returns the existing entry, not a new one."""
        raw = b'the save as the console first wrote it'
        first = R.record(self.data, raw, SARC1, action='original_backup', mirror_downloads=False)
        second = R.record(self.data, raw, SARC1, action='original_backup', mirror_downloads=False)
        self.assertEqual(first['id'], second['id'])
        self.assertEqual(len(R.list_entries(self.data)), 1)

    def test_list_newest_first(self):
        import time
        R.record(self.data, b'one', SARC1, action='saved_copy', mirror_downloads=False)
        time.sleep(1.01)
        R.record(self.data, b'two', 'SARC0002', action='saved_copy', mirror_downloads=False)
        entries = R.list_entries(self.data)
        self.assertEqual(len(entries), 2)
        self.assertGreaterEqual(entries[0]['timestamp'], entries[1]['timestamp'])

    def test_jsav_container_is_repadded(self):
        """A JSAV container is run through money.repad before archiving (the ported module's own convention)."""
        import money
        raw = synth.container([(0x12345678, b'{"a":1}')])
        meta = R.record(self.data, raw, SARC1, action='saved_copy', mirror_downloads=False)
        _, fp = R.get_entry(self.data, meta['id'])
        self.assertEqual(fp.read_bytes(), money.repad(raw))

    def test_non_jsav_bytes_kept_as_is(self):
        """Bytes that don't start with JSAV (or a JSAV repad can't parse) are archived unchanged, never refused."""
        raw = b'JSAV' + b'garbage, not a real container'
        meta = R.record(self.data, raw, SARC1, action='saved_copy', mirror_downloads=False)
        _, fp = R.get_entry(self.data, meta['id'])
        self.assertEqual(fp.read_bytes(), raw)


class GetAndDelete(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'

    def tearDown(self):
        self.tmp.cleanup()

    def test_get_entry_roundtrip(self):
        meta = R.record(self.data, b'content here', SARC1, action='saved_copy', mirror_downloads=False)
        got_meta, fp = R.get_entry(self.data, meta['id'])
        self.assertEqual(got_meta['id'], meta['id'])
        self.assertEqual(fp.read_bytes(), b'content here')

    def test_get_entry_rejects_bad_id(self):
        self.assertEqual(R.get_entry(self.data, '../../etc/passwd'), (None, None))
        self.assertEqual(R.get_entry(self.data, 'not-an-id'), (None, None))
        self.assertEqual(R.get_entry(self.data, 'missing-00000000-000000-aaaaaa'), (None, None))

    def test_delete_entry(self):
        meta = R.record(self.data, b'content', SARC1, action='saved_copy', mirror_downloads=False)
        self.assertTrue(R.delete_entry(self.data, meta['id']))
        self.assertEqual(R.list_entries(self.data), [])
        self.assertFalse(R.delete_entry(self.data, meta['id']))     # already gone

    def test_delete_entry_rejects_bad_id(self):
        self.assertFalse(R.delete_entry(self.data, '../outside'))
        self.assertFalse(R.delete_entry(self.data, 'not-an-id'))


class Pruning(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'

    def tearDown(self):
        self.tmp.cleanup()

    def test_prune_keeps_at_most_max_entries(self):
        import time
        for i in range(R.MAX_ENTRIES + 5):
            R.record(self.data, ('entry %d' % i).encode(), SARC1, action='saved_copy', mirror_downloads=False)
            time.sleep(0.01)
        entries = R.list_entries(self.data)
        self.assertLessEqual(len(entries), R.MAX_ENTRIES)


class Invalid(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'

    def tearDown(self):
        self.tmp.cleanup()

    def test_bad_inner_name_refused(self):
        with self.assertRaises(ValueError):
            R.record(self.data, b'x', '../../etc/passwd', action='saved_copy')

    def test_empty_bytes_refused(self):
        with self.assertRaises(ValueError):
            R.record(self.data, b'', SARC1, action='saved_copy')

    def test_list_entries_on_missing_folder(self):
        self.assertEqual(R.list_entries(self.data), [])

    def test_list_entries_skips_corrupt_meta(self):
        root = self.data / R.DIR_NAME / '20260101-000000-aaaaaa'
        root.mkdir(parents=True)
        (root / 'meta.json').write_text('not json', encoding='utf-8')
        self.assertEqual(R.list_entries(self.data), [])


if __name__ == '__main__':
    unittest.main()
