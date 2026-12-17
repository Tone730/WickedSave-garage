# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""One file for a whole look: outfits (outfitshare.py) and parked vehicles (vehicleshare.py) together, so sharing
"my build" is one download and one import instead of juggling an .sgoutfit.json and an .sgvehicle.json side by side.

This invents no new encoding: a profile file is the two existing file formats side by side in one JSON document, and
every outfit or vehicle in it is built and read back by outfitshare.build_file/parse_file and
vehicleshare.build_file/parse_file exactly as those modules already do it (their own checks, their own limits, their
own FeatureError codes), so a profile file is no more and no less trustworthy than the two files it stands in for. A
profile needs at least one of the two; either can be left out (an outfits-only or a vehicles-only profile is still a
valid profile file, just a one-section one).

This module doesn't touch a save: it only builds and reads the file's text, the same as outfitshare/vehicleshare do.
Nothing here encodes or decodes a short share code (SG2-/SGV2-): a profile is a file only, since a combined short code
would be its own format design, with its own table sets and size budget (sharecode2.py's docstring), not a wrapper
around two others."""
import json

import featurelib as fl
import outfitshare
import vehicleshare

FILE_FORMAT, FILE_VERSION, FILE_EXT = 'save-garage-profile', 1, '.sgprofile.json'
MAX_FILE = outfitshare.MAX_FILE + vehicleshare.MAX_FILE
MAX_NAME = 100
CTRL = outfitshare.CTRL


def _err(code, detail=None):
    e = fl.FeatureError(code)
    if detail:
        e.detail = detail
    return e


def _name(v, what):
    if v is None:
        return None
    if not isinstance(v, str) or len(v) > MAX_NAME or CTRL.search(v):
        raise _err('share_bad_file', what)
    return v


def build_file(outfits=None, vehicles=None, label=None):
    """outfits: input for outfitshare.build_file, or None/empty to leave outfits out. vehicles: input for
    vehicleshare.build_file, or None/empty to leave vehicles out. label: an optional display name for the whole
    profile (just carried along; nothing here reads it). At least one of outfits/vehicles is required. -> the
    profile file's text."""
    if not outfits and not vehicles:
        raise _err('share_empty')
    doc = {'format': FILE_FORMAT, 'version': FILE_VERSION}
    name = _name(label, 'label')
    if name:
        doc['label'] = name
    if outfits:
        doc['outfits'] = json.loads(outfitshare.build_file(outfits))['outfits']
    if vehicles:
        doc['vehicles'] = json.loads(vehicleshare.build_file(vehicles))['vehicles']
    text = json.dumps(doc, indent=2, ensure_ascii=False)
    parse_file(text)                                      # never a file this module wouldn't read back
    return text


def parse_file(text):
    """A profile file's text (str or bytes) -> {'label'?, 'outfits'?, 'vehicles'?}, each sub-list exactly as
    outfitshare.parse_file / vehicleshare.parse_file would read it on its own. Raises FeatureError: share_too_big,
    share_bad_file, share_version (a newer FILE_VERSION, or a newer outfit/vehicle file version inside), or whatever
    outfitshare.parse_file/vehicleshare.parse_file itself raises for a bad outfits/vehicles section."""
    if isinstance(text, (bytes, bytearray)):
        if len(text) > MAX_FILE:
            raise _err('share_too_big')
        try:
            text = bytes(text).decode('utf-8-sig')
        except UnicodeDecodeError as e:
            raise _err('share_bad_file', 'not UTF-8') from e
    if not isinstance(text, str):
        raise _err('share_bad_file')
    if len(text.encode('utf-8')) > MAX_FILE:
        raise _err('share_too_big')
    text = text.lstrip('\ufeff')
    try:
        obj = json.loads(text, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
    except (ValueError, RecursionError) as e:
        raise _err('share_bad_file', 'not JSON') from e
    if not isinstance(obj, dict) or obj.get('format') != FILE_FORMAT:
        raise _err('share_bad_file', 'format')
    if obj.get('version') != FILE_VERSION:
        raise _err('share_version', str(obj.get('version')))
    if set(obj) - {'format', 'version', 'label', 'outfits', 'vehicles'}:
        raise _err('share_bad_file', 'fields')
    outfits, vehicles = obj.get('outfits'), obj.get('vehicles')
    if outfits is None and vehicles is None:
        raise _err('share_bad_file', 'empty')
    out = {}
    label = _name(obj.get('label'), 'label')
    if label:
        out['label'] = label
    if outfits is not None:
        out['outfits'] = outfitshare.parse_file(json.dumps(
            {'format': outfitshare.FILE_FORMAT, 'version': outfitshare.FILE_VERSION, 'outfits': outfits}))
    if vehicles is not None:
        out['vehicles'] = vehicleshare.parse_file(json.dumps(
            {'format': vehicleshare.FILE_FORMAT, 'version': vehicleshare.FILE_VERSION, 'vehicles': vehicles}))
    return out


def read(body):
    """POST .../api/profile/import's {'file': text} -> parse_file(text)."""
    if not isinstance(body, dict) or not isinstance(body.get('file'), str):
        raise _err('share_empty')
    return parse_file(body['file'])
