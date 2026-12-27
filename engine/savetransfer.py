# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Re-Region & Account Transfer: moving a validated GTA VI save (any supported format) into one of this session's open
save slots, so it loads under that slot's own account and region without a PS5 "Corrupted data" error.

The inner decrypted GTA VI save (JSAV: SARCxxxx / memory.dat) is region-free and account-free: nothing in it names a
PSN account or a console's region. What ties a save to an account and region is its outer container, which Save
Garage never touches here: a PS5 slot's own `param.sfo` (ACCOUNT_ID, TITLE_ID: PPSA01547 retail, PPSA29660 digital,
PPSA38500 demo/beta) and its 96-byte `sce_sys/keystone`, or an Xbox/PC save's own header. Writing only the source
save's inner JSAV bytes into the target slot's own folder (as `engine/app.py`'s `transfer_prepare` does, the same way
`patch_prepare` writes an ordinary edit) leaves the target's own account, region and keystone exactly as they were, so
the console accepts it as its own save with new contents.

Ported from Vice-Custom (NexusRisen/Vice-Custom, GPL-3.0; CREDITS.md), adapted to this fork's own `encsave.py` and
`xboxsave.py` (whose `decode()` needs the player's own Xbox/PC key file, `app.xbox_keys()`, and which unwraps a
GarlicSaves `chives.dat` SLAYER1 container in a separate step from decrypting the ASAV inside it) and without
`hexview.py`, a Vice-Custom module this fork does not have; `summarize_jsav` below checks a source save's integrity
with `money._load` and the sections `money.py` itself needs instead. Experimental, not yet tested on a PS5."""
import os
import struct
import zipfile
from io import BytesIO

import encsave
import money
import xboxsave

MAX_TRANSFER_BYTES = 64 * 1024 * 1024  # 64 MiB max single source upload


class TransferError(Exception):
    """code: what went wrong, for the page to translate; detail: more, in English (same shape as app.Fail,
    money.SaveError, xboxsave.XboxSaveError and encsave.EncSaveError)."""

    def __init__(self, code, detail=''):
        super().__init__('%s%s' % (code, ': ' + detail if detail else ''))
        self.code = code
        self.detail = detail or code


def flip_account_id(account_hex):
    """Swap byte order of a 16-hex-digit (8-byte) PSN Account ID between little-endian and big-endian."""
    acct = encsave.checked_account(account_hex)
    return bytes.fromhex(acct)[::-1].hex()


def read_sfo_info(data):
    """{'accountId', 'accountIdFlipped', 'titleId', 'subtitle'} from a raw param.sfo byte buffer, for the page to show
    what account and title a target slot belongs to before the transfer."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 20 or bytes(data[:4]) != b'\x00PSF':
        raise TransferError('bad_sfo', 'Not a valid PS5 param.sfo file.')
    raw = bytes(data)
    try:
        acct = encsave.account_of(raw)
        title_id, subtitle = '', ''
        for key, fmt, ln, at in encsave._sfo_entries(raw):
            if fmt == encsave.SFO_UTF8 and at + ln <= len(raw):
                val = raw[at:at + ln].split(b'\x00', 1)[0].decode('utf-8', 'replace').strip()
                if key == 'TITLE_ID':
                    title_id = val[:16]
                elif key == 'SUBTITLE':
                    subtitle = val[:128]
    except encsave.EncSaveError as e:
        raise TransferError(e.code, e.detail) from None
    return {'accountId': acct, 'accountIdFlipped': flip_account_id(acct), 'titleId': title_id, 'subtitle': subtitle}


def _jsav_from_asav_family(raw, keys):
    """raw starting with ASAV, or a GarlicSaves chives.dat (SLAYER1) wrapping one, decoded to its JSAV with keys (the
    player's own Xbox/PC key file, app.xbox_keys()): (jsav, sourceFormat), or raises TransferError."""
    if raw.startswith(b'SLAYER1\0'):
        asav = xboxsave.unwrap_slayer(raw)
        if asav is None:
            raise TransferError('bad_container', 'Could not find a save inside the SLAYER1 container.')
        label = 'GarlicSaves Archive (SLAYER1)'
    else:
        asav, label = raw, 'Xbox / PC (ASAV)'
    try:
        jsav, _h = xboxsave.decode(asav, keys)
    except xboxsave.XboxSaveError as e:
        raise TransferError(e.code, e.detail) from None
    if jsav[:4] != b'JSAV':
        raise TransferError('bad_jsav', 'Unwrapped save is not a valid GTA VI JSAV file.')
    return jsav, label


def extract_jsav(filename, data, keys=None):
    """Extract clean decrypted JSAV bytes from any supported GTA VI save format.

    Returns dict:
      - {'kind': 'jsav', 'jsav': bytes, 'sourceFormat': str, 'inner': str}
      - OR {'kind': 'encrypted_ps5', 'imageName': str, 'raw': bytes, 'sourceFormat': 'Encrypted PS5 Image'}
        when the source is an encrypted PS5 PFS image (sdimg_*) that needs PS5 worker decryption first.

    keys: the player's own Xbox/PC save key file (app.xbox_keys()), needed only for an ASAV or SLAYER1 source; a
    source that needs it without it raises TransferError('xbox_keys_missing', ...)."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise TransferError('empty_file', 'The selected file is empty.')
    if len(data) > MAX_TRANSFER_BYTES:
        raise TransferError('too_big', 'File exceeds the 64 MB transfer limit.')
    raw = bytes(data)
    base = os.path.basename(str(filename or 'save').replace('\\', '/'))

    # 1. Raw decrypted JSAV (SARCxxxx / memory.dat)
    if raw[:4] == b'JSAV':
        return {'kind': 'jsav', 'jsav': raw, 'sourceFormat': 'Decrypted PS5 / JSAV', 'inner': base}

    # 2. ASAV container (Xbox / PC), or a GarlicSaves chives.dat wrapping one (SLAYER1)
    if raw[:4] == b'ASAV' or raw.startswith(b'SLAYER1\0'):
        jsav, fmt = _jsav_from_asav_family(raw, keys)
        return {'kind': 'jsav', 'jsav': jsav, 'sourceFormat': fmt, 'inner': base}

    # 3. Encrypted PS5 PFS save image (sdimg_SAVEDATASARCxxxx / sdimg_sce_sdmemory)
    if encsave.is_image(raw):
        canon = encsave.canon_image(base) or 'sdimg_SAVEDATASARC0000'
        return {'kind': 'encrypted_ps5', 'imageName': canon, 'raw': raw, 'sourceFormat': 'Encrypted PS5 Image (PFS)'}

    # 4. ZIP archive (VIctory / Whiplash / Xbox profile / a Save Garage or GarlicSaves export)
    if raw[:2] == b'PK':
        try:
            best_asav, best_enc = None, None
            with zipfile.ZipFile(BytesIO(raw)) as zf:
                for info in zf.infolist():
                    if info.is_dir() or info.file_size <= 0 or info.file_size > MAX_TRANSFER_BYTES:
                        continue
                    ename = os.path.basename(info.filename.replace('\\', '/'))
                    if not ename or ename.startswith('.'):
                        continue
                    entry = zf.read(info)
                    if entry[:4] == b'JSAV':
                        return {'kind': 'jsav', 'jsav': entry, 'sourceFormat': 'ZIP (Decrypted JSAV)', 'inner': ename}
                    if best_asav is None and (entry[:4] == b'ASAV' or entry.startswith(b'SLAYER1\0')):
                        try:
                            jsav, fmt = _jsav_from_asav_family(entry, keys)
                            best_asav = {'kind': 'jsav', 'jsav': jsav, 'sourceFormat': 'ZIP (%s)' % fmt, 'inner': ename}
                        except TransferError:
                            pass
                    if best_enc is None and encsave.is_image(entry):
                        canon = encsave.canon_image(ename) or 'sdimg_SAVEDATASARC0000'
                        best_enc = {'kind': 'encrypted_ps5', 'imageName': canon, 'raw': entry,
                                    'sourceFormat': 'ZIP (Encrypted PS5 Image)'}
            if best_asav is not None:
                return best_asav
            if best_enc is not None:
                return best_enc
        except zipfile.BadZipFile as e:
            raise TransferError('bad_zip', 'Could not read ZIP archive: %s' % e) from None

    raise TransferError(
        'unsupported_save',
        'Unrecognized save format. Choose a decrypted GTA VI save (SARCxxxx / memory.dat), an encrypted PS5 image '
        '(sdimg_*), an Xbox / PC save, or a GarlicSaves chives.dat.',
    )


def summarize_jsav(jsav_bytes, source_format='Decrypted JSAV', name=''):
    """Validate JSAV integrity (money._load) and check it holds the sections a GTA VI save needs, for a clean preview
    before transplanting it. Raises TransferError for anything that fails."""
    try:
        ents, _secs, _gaps, _head, _tail = money._load(jsav_bytes)
    except money.SaveError as e:
        raise TransferError('invalid_jsav', 'Source save failed integrity check: %s' % e) from None
    except (struct.error, IndexError):
        raise TransferError('invalid_jsav', 'Source save failed integrity check: malformed section table.') from None
    have = {e[0] for e in ents}
    missing = [n for n, h in (('inventory', money.SEC_INV), ('stats', money.SEC_STAT)) if h not in have]
    if missing:
        raise TransferError('invalid_jsav', 'Source save is missing its %s section.' % ' and '.join(missing))
    return {'ok': True, 'name': name, 'sourceFormat': source_format, 'size': len(jsav_bytes),
            'sections': len(ents), 'format': 'JSAV'}


def decode_b64_payload(b64_str):
    import base64
    if not isinstance(b64_str, str) or not b64_str.strip():
        raise TransferError('empty_file', 'No file data received.')
    try:
        return base64.b64decode(b64_str, validate=False)
    except Exception:
        raise TransferError('bad_upload', 'Could not decode uploaded file.') from None
