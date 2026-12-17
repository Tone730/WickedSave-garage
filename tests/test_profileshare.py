"""profileshare.py: one file combining an outfitshare file and a vehicleshare file. Invents nothing of its own: a
round trip through build_file/parse_file must give back exactly what outfitshare.parse_file / vehicleshare.parse_file
would give for the same outfits/vehicles on their own. Fixtures borrowed from test_outfit_share.py and
test_vehicle_share.py; nothing here is from a real save."""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # synth.py, when run on its own

import synth  # noqa: F401  (puts engine/ on the path)
import featurelib as fl
import outfitshare as os_
import profileshare as ps
import vehicleshare as vs
from test_vehicle_share import a_car

GENERIC, BASE = 'cbe62f7c', '44e21c90'


def an_outfit(**k):
    o = {'character': 'lucia', 'label': GENERIC, 'flag': 0, 'kits': [['5d61ba5b', BASE]], 'name': 'x'}
    o.update(k)
    return o


class ProfileFile(unittest.TestCase):
    def test_needs_at_least_one_of_outfits_or_vehicles(self):
        with self.assertRaises(fl.FeatureError) as c:
            ps.build_file()
        self.assertEqual(str(c.exception), 'share_empty')

    def test_outfits_only(self):
        text = ps.build_file(outfits=[an_outfit()])
        out = ps.parse_file(text)
        self.assertEqual(out['outfits'], os_.parse_file(os_.build_file([an_outfit()])))
        self.assertNotIn('vehicles', out)

    def test_vehicles_only(self):
        car = a_car()
        text = ps.build_file(vehicles=[car])
        out = ps.parse_file(text)
        self.assertEqual(out['vehicles'], vs.parse_file(vs.build_file([car])))
        self.assertNotIn('outfits', out)

    def test_both_together_round_trip(self):
        outfit, car = an_outfit(), a_car()
        text = ps.build_file(outfits=[outfit], vehicles=[car], label='My build')
        out = ps.parse_file(text)
        self.assertEqual(out['label'], 'My build')
        self.assertEqual(out['outfits'], os_.parse_file(os_.build_file([outfit])))
        self.assertEqual(out['vehicles'], vs.parse_file(vs.build_file([car])))

    def test_file_is_readable_json_with_both_sections(self):
        text = ps.build_file(outfits=[an_outfit()], vehicles=[a_car()])
        obj = json.loads(text)
        self.assertEqual(obj['format'], ps.FILE_FORMAT)
        self.assertEqual(obj['version'], ps.FILE_VERSION)
        self.assertEqual(len(obj['outfits']), 1)
        self.assertEqual(len(obj['vehicles']), 1)

    def test_wrong_format_name_refused(self):
        bad = json.dumps({'format': 'save-garage-outfits', 'version': 1, 'outfits': [an_outfit()]})
        with self.assertRaises(fl.FeatureError) as c:
            ps.parse_file(bad)
        self.assertEqual(str(c.exception), 'share_bad_file')

    def test_newer_version_is_share_version(self):
        text = ps.build_file(outfits=[an_outfit()])
        obj = json.loads(text)
        obj['version'] = ps.FILE_VERSION + 1
        with self.assertRaises(fl.FeatureError) as c:
            ps.parse_file(json.dumps(obj))
        self.assertEqual(str(c.exception), 'share_version')

    def test_a_bad_outfit_inside_is_still_caught_by_outfitshare(self):
        bad_outfit = an_outfit(label='not-hex')
        text = ps.build_file(vehicles=[a_car()])
        obj = json.loads(text)
        obj['outfits'] = [bad_outfit]
        with self.assertRaises(fl.FeatureError) as c:
            ps.parse_file(json.dumps(obj))
        self.assertEqual(str(c.exception), 'share_bad_file')

    def test_too_big_is_refused(self):
        with self.assertRaises(fl.FeatureError) as c:
            ps.parse_file('x' * (ps.MAX_FILE + 1))
        self.assertEqual(str(c.exception), 'share_too_big')

    def test_read_from_post_body(self):
        text = ps.build_file(outfits=[an_outfit()])
        out = ps.read({'file': text})
        self.assertIn('outfits', out)
        with self.assertRaises(fl.FeatureError):
            ps.read({})


if __name__ == '__main__':
    unittest.main()
