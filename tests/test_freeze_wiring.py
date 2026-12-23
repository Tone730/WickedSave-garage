# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Freeze view (GitHub #299) is wired into all three car-view surfaces of the showroom, and kept there.

Showroom.freeze() itself is covered by tests/test_viewer3d_freeze.py (behaviour) and the preference module by
tests/test_freeze3d.py. This test guards the app.js glue that the other two can't reach: that each surface actually
renders a Freeze button, routes its click to Showroom.freeze(), persists the pick through SGFreeze3D (F3), and
re-applies the remembered freeze when a car loads. Source-level assertions, the same way test_uilag_160.py and other
app.js-wiring tests read the bundle as text."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UI = ROOT / 'ui'
APP = (UI / 'app.js').read_text('utf-8')
FREEZE3D = (UI / 'freeze3d.js').read_text('utf-8')


class FreezePreferenceModule(unittest.TestCase):
    def test_module_exists_and_exposes_the_api(self):
        # the remembered on/off pick lives in its own tiny module, exposed as window.SGFreeze3D
        self.assertIn('SGFreeze3D', FREEZE3D)
        self.assertIn("'sg-3d-freeze'", FREEZE3D)      # the localStorage key
        self.assertIn('function picked', FREEZE3D)
        self.assertIn('function choose', FREEZE3D)

    def test_bundle_is_loaded_and_aliased(self):
        self.assertIn('<script defer src="freeze3d.js"></script>', (UI / 'index.html').read_text('utf-8'))
        self.assertIn('const F3 = window.SGFreeze3D || null;', APP)   # app.js alias used by every surface


class FreezeWiredIntoEverySurface(unittest.TestCase):
    """Each of the three Showroom surfaces: a button, a click handler that toggles + persists, and a load-time reapply."""

    def test_view_in_3d_dialog_m3d(self):
        # the standalone "View in 3D" vehicle dialog (openM3d)
        self.assertIn('data-m3d="freeze"', APP)                     # the button
        self.assertIn("b.dataset.m3d === 'freeze'", APP)            # click -> toggle
        self.assertIn("frozen && e.target.closest('.m3d-stage')", APP)  # click the picture to resume
        self.assertIn('const frz = ', APP)                          # the toggle helper

    def test_police_and_emergency_showroom_gp(self):
        self.assertIn('data-act="ga-pol-freeze"', APP)              # the button
        self.assertIn("a === 'ga-pol-freeze'", APP)                 # the handler
        self.assertIn('F3?.choose(v.freeze(!v.frozen))', APP)       # toggle + persist
        self.assertIn('if (F3?.picked()) GP.viewer.freeze(true)', APP)   # reapply on load

    def test_mod_shop_merge_and_studio_ge(self):
        # GE drives the classic/merge editor (.ge-cams) and the two high-quality Studio bars (.st-cams)
        self.assertEqual(APP.count('data-act="ge-freeze"'), 3, 'a Freeze button in each of the three GE control bars')
        self.assertIn("a === 'ge-freeze'", APP)                     # the handler
        self.assertIn('F3?.choose(v.freeze(!v.frozen))', APP)       # toggle + persist (shared idiom with GP)
        self.assertIn('if (F3?.picked()) GE.viewer.freeze(true)', APP)   # reapply on load

    def test_toggle_handlers_route_through_the_tested_freeze_method(self):
        # every surface's toggle ends up calling Showroom.freeze(...) (the method test_viewer3d_freeze.py covers),
        # not some ad-hoc re-implementation: m3d via its frz() helper, GP and GE via the shared v.freeze toggle
        self.assertIn('viewer?.freeze(', APP)                          # m3d frz() helper
        self.assertGreaterEqual(APP.count('v.freeze(!v.frozen)'), 2)    # GP + GE share this exact toggle
        self.assertIn('GP.viewer.freeze(true)', APP)
        self.assertIn('GE.viewer.freeze(true)', APP)


if __name__ == '__main__':
    sys.exit(unittest.main())
