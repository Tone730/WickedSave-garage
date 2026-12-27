# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Re-Region & Account Transfer (engine/savetransfer.py, engine/app.py's transfer_prepare/job_transfer_apply), ported
from Vice Custom (NexusRisen/Vice-Custom, GPL-3.0; CREDITS.md) and adapted to this fork's own encsave.py and
xboxsave.py (no hexview.py here, so summarize_jsav checks a source save with money._load instead). Covers:
read_sfo_info/flip_account_id on a synthetic param.sfo, extract_jsav's format detection (raw JSAV, an encrypted PS5
image, an unsupported file, too big, empty), summarize_jsav's integrity check, and the actual write of a transplanted
JSAV into a target slot, for both a local-file session (edited/) and a download session (mod/, encrypt_and_import
mocked out, same way test_autosave_which_save.py keeps real crypto out of its own job tests). Nothing here touches a
real save or goes to the network."""
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'tests')]
import app  # noqa: E402
import money  # noqa: E402
import synth  # noqa: E402
import savetransfer  # noqa: E402

SOURCE = synth.container([(money.SEC_INV, b'{}'), (money.SEC_STAT, b'{}')])
TARGET_SLOT = 'sdimg_SAVEDATASARC0001'


def build_sfo(entries):
    """entries: [(key, fmt, data_bytes)] -> raw param.sfo bytes, as encsave._sfo_entries reads them."""
    key_table, key_offsets = b'', []
    for key, _fmt, _data in entries:
        key_offsets.append(len(key_table))
        key_table += key.encode('ascii') + b'\0'
    data_table, data_offsets = b'', []
    for _key, _fmt, data in entries:
        data_offsets.append(len(data_table))
        data_table += data
    kt = 20 + 16 * len(entries)
    dt = kt + len(key_table)
    out = struct.pack('<4sIIII', b'\x00PSF', 0x0101, kt, dt, len(entries))
    for i, (_key, fmt, data) in enumerate(entries):
        out += struct.pack('<HHIII', key_offsets[i], fmt, len(data), len(data), data_offsets[i])
    return out + key_table + data_table


def run_job(fn):
    app.start_job('patch', fn)
    deadline = time.time() + 10
    while app.JOB['status'] == 'running' and time.time() < deadline:
        time.sleep(0.01)
    return dict(app.JOB)


class ReadSfoAndExtract(unittest.TestCase):
    def test_read_sfo_info_and_flip_account_id(self):
        sfo = build_sfo([
            ('ACCOUNT_ID', 0x0404, bytes.fromhex('0123456789abcdef')),
            ('TITLE_ID', 0x0204, b'PPSA01547\0'),
            ('SUBTITLE', 0x0204, b'Story\0'),
        ])
        info = savetransfer.read_sfo_info(sfo)
        self.assertEqual(info['accountId'], '0123456789abcdef')
        self.assertEqual(info['accountIdFlipped'], 'efcdab8967452301')
        self.assertEqual(info['titleId'], 'PPSA01547')
        self.assertEqual(info['subtitle'], 'Story')
        self.assertEqual(savetransfer.flip_account_id(info['accountIdFlipped']), info['accountId'])

    def test_read_sfo_info_bad_magic(self):
        with self.assertRaises(savetransfer.TransferError):
            savetransfer.read_sfo_info(b'not an sfo file, but 20+ bytes long')

    def test_extract_jsav_raw_jsav_passthrough(self):
        ext = savetransfer.extract_jsav('memory.dat', SOURCE)
        self.assertEqual(ext['kind'], 'jsav')
        self.assertEqual(ext['jsav'], SOURCE)
        self.assertEqual(ext['sourceFormat'], 'Decrypted PS5 / JSAV')

    def test_extract_jsav_empty(self):
        with self.assertRaises(savetransfer.TransferError) as cm:
            savetransfer.extract_jsav('save', b'')
        self.assertEqual(cm.exception.code, 'empty_file')

    def test_extract_jsav_too_big(self):
        with self.assertRaises(savetransfer.TransferError) as cm:
            savetransfer.extract_jsav('save', b'J' * (savetransfer.MAX_TRANSFER_BYTES + 1))
        self.assertEqual(cm.exception.code, 'too_big')

    def test_extract_jsav_unsupported(self):
        with self.assertRaises(savetransfer.TransferError) as cm:
            savetransfer.extract_jsav('save.txt', b'hello world, not a save')
        self.assertEqual(cm.exception.code, 'unsupported_save')

    def test_extract_jsav_encrypted_ps5_image(self):
        image = b'\0' * 8 + money.struct.pack('<I', 20130315) + b'\0' * (0x10000 - 12)
        ext = savetransfer.extract_jsav('sdimg_SAVEDATASARC0002', image)
        self.assertEqual(ext['kind'], 'encrypted_ps5')
        self.assertEqual(ext['imageName'], 'sdimg_SAVEDATASARC0002')

    def test_summarize_jsav_ok(self):
        summary = savetransfer.summarize_jsav(SOURCE, source_format='Decrypted PS5 / JSAV', name='memory.dat')
        self.assertTrue(summary['ok'])
        self.assertEqual(summary['sections'], 2)

    def test_summarize_jsav_missing_section(self):
        bad = synth.container([(money.SEC_INV, b'{}')])    # no stats section
        with self.assertRaises(savetransfer.TransferError) as cm:
            savetransfer.summarize_jsav(bad)
        self.assertEqual(cm.exception.code, 'invalid_jsav')


class ApplyTransfer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        sess = Path(self.tmp.name) / 'sess'
        inner = app.inner_name(TARGET_SLOT)
        folder = sess / 'dec' / TARGET_SLOT
        folder.mkdir(parents=True)
        (folder / inner).write_bytes(b'JSAV' + b'\0' * 60)   # the target's own (different) original content
        self.slot = {'file': TARGET_SLOT, 'inner': inner, 'dir': str(folder), 'subtitle': 'Chapter 3', 'modified': False,
                     'changes': [], 'applied': {'money': [{'inv': 0}]}}
        self.state = {'session': str(sess), 'slots': [self.slot], 'localEdit': False, 'readyToUpload': False, 'platform': None}
        self.ext = {'kind': 'jsav', 'jsav': SOURCE, 'sourceFormat': 'Decrypted PS5 / JSAV', 'inner': 'SARC0000'}

    def tearDown(self):
        self.tmp.cleanup()

    def patched(self, local_edit):
        state = dict(self.state, localEdit=local_edit)
        return [patch.dict(app.STATE, state), patch.dict(app.JOB), patch.object(app, 'kill_proc'),
                patch.object(app, 'encrypt_and_import')]

    def run_with(self, local_edit):
        ctx = self.patched(local_edit)
        for c in ctx:
            c.__enter__()
        try:
            job = run_job(lambda: app.job_transfer_apply(TARGET_SLOT, self.ext, 'GarlicTide, Ch.3'))
            return job
        finally:
            for c in reversed(ctx):
                c.__exit__(None, None, None)

    def test_local_edit_writes_edited_file_and_marks_changes(self):
        job = self.run_with(local_edit=True)
        self.assertEqual(job['status'], 'done')
        written = (Path(self.tmp.name) / 'sess' / 'edited' / self.slot['inner']).read_bytes()
        self.assertEqual(written, money.repad(SOURCE))
        self.assertTrue(self.slot['modified'])
        self.assertEqual(self.slot['applied'], {})       # a transfer replaces the whole save: no incremental edits left
        kinds = [c['kind'] for c in self.slot['changes']]
        self.assertIn('transfer', kinds)
        line = next(c for c in self.slot['changes'] if c['kind'] == 'transfer')
        self.assertEqual(line['from'], 'Chapter 3')
        self.assertIn('GarlicTide, Ch.3', line['to'])

    def test_download_session_stages_into_mod_and_reaches_ready_to_upload(self):
        job = self.run_with(local_edit=False)
        self.assertEqual((job['status'], job['stage']), ('done', 'ready_to_upload'))
        mod_dir = Path(self.tmp.name) / 'sess' / 'mod' / Path(self.slot['dir']).name
        self.assertTrue((mod_dir / self.slot['inner']).is_file())
        self.assertTrue(self.slot['modified'])

    def test_bad_source_format_fails_the_job_cleanly(self):
        ctx = self.patched(local_edit=True)
        for c in ctx:
            c.__enter__()
        try:
            bad_ext = {'kind': 'jsav', 'jsav': synth.container([(money.SEC_INV, b'{}')]), 'sourceFormat': 'ZIP', 'inner': 'x'}
            job = run_job(lambda: app.job_transfer_apply(TARGET_SLOT, bad_ext, 'bad'))
            self.assertEqual(job['error']['code'], 'invalid_jsav')
            self.assertFalse(self.slot['modified'])
        finally:
            for c in reversed(ctx):
                c.__exit__(None, None, None)


if __name__ == '__main__':
    unittest.main()
