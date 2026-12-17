"""/api/profile/export and /api/profile/import: the HTTP side of profileshare.py (tests/test_profileshare.py checks
build_file/parse_file themselves). Follows the request() harness of test_api_guards.py. Both routes never touch a
slot or a save: export only bundles outfit/vehicle entries the client already has, import only unwraps the file."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # synth.py, when run on its own
import synth  # noqa: F401  (puts engine/ on the path)
import unittest
from unittest.mock import patch

import app
import profileshare as ps
from test_api_guards import CONSOLE, request
from test_profileshare import an_outfit
from test_vehicle_share import a_car


class ProfileApi(unittest.TestCase):
    def test_export_needs_at_least_one_section(self):
        with patch.dict(app.STATE, {'localEdit': False, 'console': CONSOLE, 'session': '/nowhere', 'selectionId': 'a' * 24}):
            status, answer = request('POST', '/api/profile/export', {})
        self.assertEqual((status, answer['refused']), (200, 'share_empty'))

    def test_export_then_import_round_trips(self):
        with patch.dict(app.STATE, {'localEdit': False, 'console': CONSOLE, 'session': '/nowhere', 'selectionId': 'a' * 24}):
            status, out = request('POST', '/api/profile/export',
                                   {'outfits': [an_outfit()], 'vehicles': [a_car()], 'label': 'My build'})
            self.assertEqual(status, 200)
            self.assertEqual(out['fileExt'], ps.FILE_EXT)
            status, back = request('POST', '/api/profile/import', {'file': out['file']})
        self.assertEqual(status, 200)
        self.assertEqual(back['label'], 'My build')
        self.assertEqual(len(back['outfits']), 1)
        self.assertEqual(len(back['vehicles']), 1)

    def test_import_needs_a_file(self):
        with patch.dict(app.STATE, {'localEdit': False, 'console': CONSOLE, 'session': '/nowhere', 'selectionId': 'a' * 24}):
            status, answer = request('POST', '/api/profile/import', {})
        self.assertEqual((status, answer['refused']), (200, 'share_empty'))

    def test_import_of_a_foreign_file_is_refused_not_crashed(self):
        with patch.dict(app.STATE, {'localEdit': False, 'console': CONSOLE, 'session': '/nowhere', 'selectionId': 'a' * 24}):
            status, answer = request('POST', '/api/profile/import', {'file': '{"format": "something-else"}'})
        self.assertEqual((status, answer['refused']), (200, 'share_bad_file'))


if __name__ == '__main__':
    unittest.main()
