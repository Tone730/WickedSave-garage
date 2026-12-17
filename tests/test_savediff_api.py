"""/api/savediff: the HTTP side of savediff.compare (tests/test_savediff.py checks compare() itself). Follows the
request() harness and slot setup of test_api_guards.py's SaveDataOffset."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))  # synth.py, when run on its own
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
import app
import synth
from test_api_guards import CONSOLE, request

SEC = 0x11111111


class SaveDiffApi(unittest.TestCase):
    def _open(self, folder, slots):
        return patch.dict(app.STATE, {'console': CONSOLE, 'session': folder, 'slots': slots, 'localEdit': False})

    def test_no_session_is_no_slot(self):
        with patch.dict(app.STATE, {'session': None, 'slots': []}):
            self.assertEqual(request('GET', '/api/savediff?fileA=a&fileB=b'), (404, {'error': 'no_slot'}))

    def test_unknown_file_is_no_slot(self):
        with self._open('/nowhere', [{'file': 'a', 'inner': 'SARC0001', 'dir': '/nowhere', 'modified': False}]):
            self.assertEqual(request('GET', '/api/savediff?fileA=a&fileB=nope'), (404, {'error': 'no_slot'}))

    def test_compares_two_open_saves(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'SARC0001').write_bytes(synth.container([(SEC, b'{"$0x1":1}')]))
            (Path(folder) / 'SARC0002').write_bytes(synth.container([(SEC, b'{"$0x1":2}')]))
            slots = [{'file': 'a', 'inner': 'SARC0001', 'dir': folder, 'modified': False},
                     {'file': 'b', 'inner': 'SARC0002', 'dir': folder, 'modified': False}]
            with self._open(folder, slots):
                status, answer = request('GET', '/api/savediff?fileA=a&fileB=b')
            self.assertEqual(status, 200)
            self.assertEqual(len(answer['sections']), 1)
            self.assertEqual(answer['sections'][0]['changes'][0]['before'], '1')
            self.assertEqual(answer['sections'][0]['changes'][0]['after'], '2')
            self.assertEqual(answer['summary'], [{'section': '%08x' % SEC, 'name': None, 'onlyIn': None, 'count': 1}])

    def test_identical_saves_report_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            data = synth.container([(SEC, b'{"$0x1":1}')])
            (Path(folder) / 'SARC0001').write_bytes(data)
            (Path(folder) / 'SARC0002').write_bytes(data)
            slots = [{'file': 'a', 'inner': 'SARC0001', 'dir': folder, 'modified': False},
                     {'file': 'b', 'inner': 'SARC0002', 'dir': folder, 'modified': False}]
            with self._open(folder, slots):
                status, answer = request('GET', '/api/savediff?fileA=a&fileB=b')
            self.assertEqual((status, answer['sections']), (200, []))

    def test_not_a_save_is_a_bad_request(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'SARC0001').write_bytes(b'not a save')
            (Path(folder) / 'SARC0002').write_bytes(synth.container([(SEC, b'{"$0x1":1}')]))
            slots = [{'file': 'a', 'inner': 'SARC0001', 'dir': folder, 'modified': False},
                     {'file': 'b', 'inner': 'SARC0002', 'dir': folder, 'modified': False}]
            with self._open(folder, slots):
                status, answer = request('GET', '/api/savediff?fileA=a&fileB=b')
            self.assertEqual((status, answer['error']), (400, 'bad_request'))


if __name__ == '__main__':
    unittest.main()
