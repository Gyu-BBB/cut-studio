"""Offline manifest recognition only; not a plug-in discovery or hosting API."""
import json
import os
from pathlib import Path
import plistlib
import stat
import sys
from xml.parsers.expat import ExpatError

MANIFEST = Path("/System/Library/Components/CoreAudio.component/Contents/Info.plist")
BUNDLE = "com.apple.audio.units.Components"
MAX_BYTES = 1024 * 1024
MAX_COMPONENTS = 256
# Public AUComponent.h identifiers. Exclude devices, instruments, network
# effects and all vendor/extension discovery. No wildcard lookup or factory.
UNITS = {
    "nbeq": ("Apple: AUNBandEQ", "kAudioUnitSubType_NBandEQ"),
    "hpas": ("Apple: AUHipass", "kAudioUnitSubType_HighPassFilter"),
    "dcmp": ("Apple: AUDynamicsProcessor", "kAudioUnitSubType_DynamicsProcessor"),
    "lmtr": ("Apple: AUPeakLimiter", "kAudioUnitSubType_PeakLimiter"),
    "dely": ("Apple: AUDelay", "kAudioUnitSubType_Delay"),
    "rvb2": ("Apple: AUReverb2", "kAudioUnitSubType_Reverb2"),
}


def _read_system_manifest():
    # This constant is the only supported filesystem input. There is no
    # search path, untrusted author input, bundle API, or registry interaction.
    fd = os.open(MANIFEST, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_BYTES:
            raise ValueError("Unsupported CoreAudio manifest file")
        return stream.read(MAX_BYTES + 1)


def _describe(raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Unsupported CoreAudio manifest size")
    data = plistlib.loads(raw)
    if not isinstance(data, dict) or data.get("CFBundleIdentifier") != BUNDLE:
        raise ValueError("Unexpected CoreAudio bundle identifier")
    records = data.get("AudioComponents")
    if not isinstance(records, list) or len(records) > MAX_COMPONENTS:
        raise ValueError("Unsupported AudioComponents table")
    result = []
    for code, (name, constant) in UNITS.items():
        rows = [r for r in records if isinstance(r, dict) and
                (r.get("type"), r.get("subtype"), r.get("manufacturer")) == ("aufx", code, "appl")]
        if len(rows) > 1:
            raise ValueError("Ambiguous Apple effect manifest record")
        row = rows[0] if rows else {}
        version = row.get("version")
        exact = row.get("name") == name and type(version) is int and 0 < version <= 0xFFFFFFFF
        result.append({
            "type": "aufx", "subtype": code, "manufacturer": "appl", "sdkConstant": constant,
            "expectedName": name, "manifestVersion": version if exact else None,
            "status": "declared" if exact else ("unexpected" if rows else "not-listed"),
        })
    return result


def inspect():
    base = {"schema": "cut-studio.apple-au-manifest.v1", "mode": "static-system-metadata",
            "runtimeAvailability": "not-tested", "hosting": "unsupported", "units": []}
    if sys.platform != "darwin":
        return {**base, "status": "macos-required"}
    try:
        result = _describe(_read_system_manifest())
    except (OSError, ValueError, OverflowError, TypeError, RecursionError, plistlib.InvalidFileException, ExpatError):
        return {**base, "status": "manifest-unavailable"}
    return {**base, "status": "inspected", "units": result}


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("Usage: python3 -I apple_au_preflight.py (no arguments)")
    print(json.dumps(inspect(), indent=2))
