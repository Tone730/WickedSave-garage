# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Recent saves (1.70.0, engine/recentsaves.py) wired into Save edits: a work-in-progress checkpoint of every save,
local file or PS5 download alike, archived in data/recent-saves through _record_recent_save. Covers: a checkpoint
made on a local-file Save, a checkpoint made on a PS5-download Save (patch_prepare + patch_finish), the checkpoint
being replaced (not duplicated) on a second save of the same open save, that a recentsaves failure never costs the
real save, and the three new /api/recent-saves endpoints. Nothing here goes to the network or a PS5."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app  # noqa: E402
import recentsaves  # noqa: E402
import synth  # noqa: E402

SLOT_FILE = 'sdimg_SAVEDATASARC0001'
INNER = 'SARC0001'


def request(method, path, body=None):
    """A request to the app's local-only handler, without a server, from this computer: (HTTP status, answer, raw
    body). The same pattern tests/test_api_guards.py uses for /api endpoints that run outside do_GET/do_POST's main
    dispatch."""
    data = json.dumps(body or {}).encode() if method == 'POST' else b''
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, method, 'HTTP/1.1'
    h.requestline = '%s %s HTTP/1.1' % (method, path)
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    if method == 'POST':
        h.headers['Content-Type'], h.headers['Content-Length'] = 'application/json', str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    (h.do_POST if method == 'POST' else h.do_GET)()
    head, _, raw = h.wfile.getvalue().partition(b'\r\n\r\n')
    ctype = next((ln for ln in head.split(b'\r\n') if ln.lower().startswith(b'content-type:')), b'')
    if b'application/json' in ctype:
        return int(head.split()[1]), json.loads(raw), head
    return int(head.split()[1]), raw, head


class LocalEditSave(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        self.data.mkdir()
        self.sess = Path(self.tmp.name) / 'sess'
        (self.sess / 'dec' / SLOT_FILE).mkdir(parents=True)
        (self.sess / 'dec' / SLOT_FILE / INNER).write_bytes(b'ORIGINAL')
        self.slot = {'file': SLOT_FILE, 'dir': str(self.sess / 'dec' / SLOT_FILE), 'inner': INNER, 'subtitle': 'Chapter 1'}
        self.ps = [patch.object(app, 'DATA', self.data), patch.dict(app.STATE, {'session': str(self.sess), 'localEdit': True}),
                   patch.object(app, 'slot_by_file', return_value=self.slot)]
        for p in self.ps:
            p.start()

    def tearDown(self):
        for p in reversed(self.ps):
            p.stop()
        self.tmp.cleanup()

    def test_save_archives_a_checkpoint(self):
        raw = synth.container([(0x11111111, b'{"a":1}')])
        plog = [{'what': 'raw', 'label': 'Money set', 'to': ''}]
        with patch.object(app.savedit, 'apply', return_value=(raw, plog)), \
                patch.object(app, 'enc_refresh'):
            ready = app.patch_prepare(SLOT_FILE, {'money': {}})
        self.assertIsNone(ready)                                 # kept on this computer; patch_finish is never called
        entries = recentsaves.list_entries(self.data)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['action'], 'saved_edit')
        self.assertEqual(entries[0]['platformLabel'], 'PC')
        self.assertEqual(entries[0]['innerName'], INNER)
        self.assertEqual(entries[0]['mission'], 'Chapter 1')
        self.assertEqual(entries[0]['changes'], ['Money set'])
        _, fp = recentsaves.get_entry(self.data, entries[0]['id'])
        self.assertEqual(fp.read_bytes(), app.money.repad(raw))  # the localEdit branch repads before writing/recording

    def test_second_save_of_the_same_open_file_replaces_the_checkpoint(self):
        first = synth.container([(0x11111111, b'{"a":1}')])
        with patch.object(app.savedit, 'apply', return_value=(first, [{'what': 'raw', 'label': 'x', 'to': ''}])), \
                patch.object(app, 'enc_refresh'):
            app.patch_prepare(SLOT_FILE, {'money': {}})
        first_id = recentsaves.list_entries(self.data)[0]['id']
        second = synth.container([(0x22222222, b'{"b":2}')])
        with patch.object(app.savedit, 'apply', return_value=(second, [{'what': 'raw', 'label': 'y', 'to': ''}])), \
                patch.object(app, 'enc_refresh'):
            app.patch_prepare(SLOT_FILE, {'money': {}})
        entries = recentsaves.list_entries(self.data)
        self.assertEqual(len(entries), 1)                        # replaced, not a second card
        self.assertEqual(entries[0]['id'], first_id)
        _, fp = recentsaves.get_entry(self.data, entries[0]['id'])
        self.assertEqual(fp.read_bytes(), app.money.repad(second))

    def test_a_recentsaves_failure_never_costs_the_real_save(self):
        """record() raising (a full drive, say) must not touch patch_prepare's own return value or the edited file."""
        raw = synth.container([(0x11111111, b'{"a":1}')])
        with patch.object(app.savedit, 'apply', return_value=(raw, [{'what': 'raw', 'label': 'x', 'to': ''}])), \
                patch.object(app, 'enc_refresh'), patch.object(recentsaves, 'record', side_effect=OSError('full')):
            ready = app.patch_prepare(SLOT_FILE, {'money': {}})
        self.assertIsNone(ready)
        self.assertEqual((self.sess / 'edited' / INNER).read_bytes(), app.money.repad(raw))
        self.assertEqual(recentsaves.list_entries(self.data), [])     # nothing archived, but nothing crashed either


class Ps5DownloadSave(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'SaveGarage'
        self.data.mkdir()
        self.sess = Path(self.tmp.name) / 'sess'
        dec = self.sess / 'dec' / SLOT_FILE
        dec.mkdir(parents=True)
        (dec / INNER).write_bytes(b'ORIGINAL')
        (self.sess / 'mod' / SLOT_FILE).mkdir(parents=True)
        self.slot = {'file': SLOT_FILE, 'dir': str(dec), 'inner': INNER, 'subtitle': ''}
        self.ps = [patch.object(app, 'DATA', self.data),
                   patch.dict(app.STATE, {'session': str(self.sess), 'localEdit': False, 'platform': None}),
                   patch.object(app, 'slot_by_file', return_value=self.slot),
                   patch.object(app, 'prepare_encrypt'), patch.object(app, 'date_edited', return_value=None),
                   patch.object(app, 'fresh_revision', return_value=None)]
        for p in self.ps:
            p.start()

    def tearDown(self):
        for p in reversed(self.ps):
            p.stop()
        self.tmp.cleanup()

    def test_save_archives_a_checkpoint_tagged_ps5(self):
        raw = b'PS5 EDIT'  # this branch never repads; written to the staged copy exactly as savedit.apply returns it
        with patch.object(app.savedit, 'apply', return_value=(raw, [{'what': 'raw', 'label': 'Outfit changed', 'to': ''}])):
            ready = app.patch_prepare(SLOT_FILE, {'outfits': {}})
            app.patch_finish(ready)
        entries = recentsaves.list_entries(self.data)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['action'], 'saved_edit')
        self.assertEqual(entries[0]['platformLabel'], 'PS5')
        self.assertEqual(entries[0]['changes'], ['Outfit changed'])
        _, fp = recentsaves.get_entry(self.data, entries[0]['id'])
        self.assertEqual(fp.read_bytes(), raw)


class ApiEndpoints(unittest.TestCase):
    """The three real /api/recent-saves* routes (engine/app.py), through the actual request handler (do_GET/do_POST),
    the way tests/test_api_guards.py exercises other local-only endpoints: no real HTTP socket, no mocked routing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        self.p = patch.object(app, 'DATA', self.data)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.tmp.cleanup()

    def test_list_is_empty_with_nothing_archived(self):
        status, body, _ = request('GET', '/api/recent-saves')
        self.assertEqual(status, 200)
        self.assertEqual(body, {'entries': []})

    def test_list_download_and_delete(self):
        meta = recentsaves.record(self.data, b'file bytes', INNER, action='saved_copy', mirror_downloads=False)

        status, body, _ = request('GET', '/api/recent-saves')
        self.assertEqual(status, 200)
        self.assertEqual(len(body['entries']), 1)
        self.assertEqual(body['entries'][0]['id'], meta['id'])

        status, raw, head = request('GET', '/api/recent-saves/download?id=%s' % meta['id'])
        self.assertEqual(status, 200)
        self.assertEqual(raw, b'file bytes')
        self.assertIn(b'attachment', head)
        self.assertIn(INNER.encode(), head)

        status, body, _ = request('POST', '/api/recent-saves/delete', {'id': meta['id']})
        self.assertEqual(status, 200)
        self.assertEqual(body, {'entries': []})
        self.assertEqual(recentsaves.list_entries(self.data), [])

    def test_download_of_a_missing_id_is_refused(self):
        status, body, _ = request('GET', '/api/recent-saves/download?id=not-a-real-id')
        self.assertEqual(status, 409)
        self.assertEqual(body['error'], 'bad_slot')

    def test_delete_of_a_missing_id_is_refused(self):
        status, body, _ = request('POST', '/api/recent-saves/delete', {'id': 'not-a-real-id'})
        self.assertEqual(status, 409)
        self.assertEqual(body['error'], 'bad_slot')


if __name__ == '__main__':
    unittest.main()
