"""1.63.5 (profilebuild): "Share a whole build" - a UI for the already-wired-but-unused engine/profileshare.py
backend. Bundles ready-made Saved outfits and shareable parked vehicles the user picks into one .sgprofile.json
via /api/profile/export, and on import hands the outfits to Import a shared outfit (Wardrobe) and the vehicles
to Import a shared car (Garage), reusing those two systems' own state machines rather than duplicating their
check/apply logic. Static checks on ui/app.js and ui/i18n; no browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = [
    'Share a whole build',
    'One file for an outfit pick and a car pick together, so sharing \u201cmy build\u201d is one download and one '
    'import instead of two files side by side. Exporting bundles the ready-made Saved outfits and shareable parked '
    'vehicles you pick here; nothing from either list is placed until you choose where, exactly as Import a shared '
    'outfit and Import a shared car already do on their own.',
    'This save has no saved outfit or shareable vehicle yet.',
    'Name (optional)',
    'My build',
    'Download profile',
    'Profile file',
    'Paste a profile file\u2019s contents, or open one below',
    'Read it',
    'Open profile file',
    '1 outfit',
    '1 vehicle',
    'Open outfits in Wardrobe',
    'Open vehicles in Import a shared car',
    'Checking\u2026',
    'Pick at least one outfit or vehicle, or paste a code, or open a profile file.',
    'That file isn\u2019t a valid Save Garage profile file, so it wasn\u2019t read.',
    'That file is too big for a profile file.',
    'This file was made by a newer version of Save Garage. Update Save Garage, then try again.',
    'Profile file saved to your downloads.',
    'Import a profile',
]


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class Source(unittest.TestCase):
    def test_pf_state_and_helpers_exist(self):
        self.assertIn("const PF = {file: '', outPick: {}, vehPick: {}, label: '', exporting: false,", JS)
        self.assertIn('function pfReset(file)', JS)
        self.assertIn('function pfOutfits(file)', JS)
        self.assertIn('const pfVehicles = file =>', JS)
        self.assertIn('function pfDownload(text, ext, base)', JS)
        self.assertIn('async function pfExport(file)', JS)
        self.assertIn('async function pfRead(file, text)', JS)
        self.assertIn('function pfOpenOutfits(file)', JS)
        self.assertIn('async function pfOpenVehicles(file)', JS)
        self.assertIn('function pfPanel(s)', JS)
        self.assertIn('async function onPf(a, b)', JS)
        self.assertIn('async function onPfChange(el)', JS)

    def test_export_posts_to_profile_export_with_prebuild_shapes(self):
        body = between('async function pfExport(file) {', 'async function pfRead(')
        self.assertIn("await api('/api/garage/share', {file, keys: vehKeys})", body)
        self.assertIn("vehicles = r.cars.map(c => ({...c.car, label: c.label}))", body)
        self.assertIn("await api('/api/profile/export',", body)
        # omitted entirely when empty, matching engine/profileshare.py's not-truthy validation
        self.assertIn('...(outfits.length ? {outfits} : {})', body)
        self.assertIn('...(vehicles?.length ? {vehicles} : {})', body)

    def test_import_posts_to_profile_import_and_keeps_raw_result(self):
        body = between('async function pfRead(file, text) {', 'function pfOpenOutfits(')
        self.assertIn("await api('/api/profile/import', {file: text})", body)
        self.assertIn('PF.result = r;', body)

    def test_open_outfits_seeds_osh_directly_without_a_second_round_trip(self):
        body = between('function pfOpenOutfits(file) {', 'async function pfOpenVehicles(')
        self.assertIn('Object.assign(OSH, {file, open: true,', body)
        self.assertIn("list: outfits,", body)
        self.assertIn("S.wd.who = outfits[0].character; S.wd.sub = 'editor'; S.tab = 'wardrobe';", body)

    def test_open_vehicles_enriches_each_entry_via_garage_import_then_hands_to_vsh(self):
        body = between('async function pfOpenVehicles(file) {', 'function pfPanel(s) {')
        self.assertIn("await api('/api/garage/import', {file, car})", body)
        self.assertIn('Object.assign(VSH, {file,', body)
        self.assertIn('vshChoose(file, 0);', body)
        self.assertIn("S.ga.sub = 'share';", body)

    def test_panel_reuses_osh_list_and_osh_opt_not_an_invented_wrapper(self):
        panel = between('function pfPanel(s) {', 'async function onPf(a, b) {')
        self.assertIn('<label class="osh-opt"><input type="checkbox" data-pf-out=', panel)
        self.assertIn('<label class="osh-opt"><input type="checkbox" data-pf-veh=', panel)
        self.assertIn('<fieldset class="osh-list"><legend>', panel)
        # no invented unstyled list wrapper
        self.assertNotIn('pf-pick', panel)
        self.assertNotIn('<ul', panel)
        self.assertNotIn('<li>', panel)

    def test_dispatchers_are_wired(self):
        self.assertIn("if (a.startsWith('pf-')) { onPf(a, b); return; }", JS)
        self.assertIn("if (a.startsWith('vsh-')) { onVsh(a, b); return; }", JS)
        self.assertLess(JS.index("if (a.startsWith('vsh-')) { onVsh(a, b); return; }"),
                         JS.index("if (a.startsWith('pf-')) { onPf(a, b); return; }"))
        self.assertIn('if (el.dataset.pfOut !== undefined || el.dataset.pfVeh !== undefined || '
                       'el.dataset.pf !== undefined) onPfChange(el);', JS)
        self.assertIn("if (el.dataset.pf === 'code') PF.text = el.value;", JS)

    def test_onpf_handles_every_action(self):
        body = between('async function onPf(a, b) {', 'async function onPfChange(el) {')
        for act in ['pf-export', 'pf-read', 'pf-clear', 'pf-open-outfits', 'pf-open-vehicles']:
            self.assertIn(f"a === '{act}'", body)

    def test_onpfchange_handles_checkboxes_label_code_and_file(self):
        body = between('async function onPfChange(el) {', '\n  // ---- Trunk Editor')
        self.assertIn('el.dataset.pfOut !== undefined', body)
        self.assertIn('el.dataset.pfVeh !== undefined', body)
        self.assertIn("k === 'label'", body)
        self.assertIn("k === 'code'", body)
        self.assertIn("k === 'file'", body)
        self.assertIn('f.size > 1024 * 1024', body)

    def test_panel_is_appended_to_the_share_sub_tab(self):
        self.assertIn('${pfPanel(s)}', JS)

    def test_find_a_feature_registry_entry(self):
        self.assertIn(
            "['Share a whole build', [W_EDIT, W_GA, 'Share & import'], "
            "'profile sgprofile bundle outfit outfits vehicles together whole build export download', "
            "{tab: 'garage', ga: 'share', find: 'Share a whole build'}],", JS)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text}')
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), f'{code}: {text}')


if __name__ == '__main__':
    unittest.main()
