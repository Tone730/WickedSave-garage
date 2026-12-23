# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Freeze view (GitHub #299): ui/freeze3d.js keeps one remembered on/off pick (sg-3d-freeze) in localStorage, off by
default, the same storage pattern as ui/quality3d.js."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
NODE = shutil.which('node')
F3 = UI / 'freeze3d.js'

STORE = r"""
const mem = {};
const store = {getItem: k => (k in mem ? mem[k] : null), setItem: (k, v) => { mem[k] = String(v); }, removeItem: k => { delete mem[k]; }};
"""


def node(script):
    r = subprocess.run([NODE, '-e', script], capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


@unittest.skipUnless(NODE, 'Node.js is not installed')
class FreezePreference(unittest.TestCase):
    def run_js(self, body):
        return node(f"const F = require({json.dumps(str(F3))});\n{STORE}\n{body}")

    def test_off_by_default_and_remembered_once_chosen(self):
        out = self.run_js(r"""
const o = {};
o.before = F.picked(store);
o.onNow = F.choose(true, store);
o.afterOn = F.picked(store);
o.offNow = F.choose(false, store);
o.afterOff = F.picked(store);
console.log(JSON.stringify(o));
""")
        self.assertEqual(out, {'before': False, 'onNow': True, 'afterOn': True, 'offNow': False, 'afterOff': False})

    def test_storage_off_does_not_throw(self):
        out = self.run_js(r"""
const bad = null;
const o = {picked: F.picked(bad), chosen: F.choose(true, bad)};
console.log(JSON.stringify(o));
""")
        self.assertEqual(out, {'picked': False, 'chosen': True})

    def test_key_name(self):
        self.assertEqual(self.run_js('console.log(JSON.stringify(F.KEY));'), 'sg-3d-freeze')


if __name__ == '__main__':
    unittest.main()
