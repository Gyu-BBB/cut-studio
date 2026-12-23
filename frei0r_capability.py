"""Read only: fixed Invert0r video preflight, not proof of worker execution."""
import os

import frei0r_local
import frei0r_seatbelt
import frei0r_video
from native_tone import ToneError


def report():
    try:
        os.lstat(frei0r_local.INSTALL)
    except FileNotFoundError:
        registration = 'missing'
    except OSError:
        registration = 'rejected'
    else:
        try:
            # Reads bounded pinned receipt and binary bytes, never loads or executes either.
            frei0r_local.checked()
        except ToneError:
            registration = 'rejected'
        else:
            registration = 'verified'
    try:
        isolation = 'legacy-required' if frei0r_seatbelt.required() else 'process-only'
    except ToneError:
        isolation = 'invalid'
    prerequisites = frei0r_seatbelt.available()
    ready = registration == 'verified' and (
        isolation == 'process-only' or isolation == 'legacy-required' and prerequisites
    )
    return {
        'effectId': 'frei0r-invert0r', 'providerVersion': '2.3.3',
        'registration': registration, 'isolationPolicy': isolation,
        'legacySandboxPrerequisitesPresent': prerequisites, 'preflightReady': ready,
        'inputFormats': ['mp4', 'm4v'], 'inputCodec': 'h264',
        'videoColor': 'bt709-limited-sdr', 'pixelFormat': 'yuv420p',
        'scanMode': 'progressive', 'sampleAspectRatio': '1:1',
        'cadence': 'contiguous-integer-cfr', 'frameRates': list(frei0r_video.RATES),
        'maxInputBytes': frei0r_video.MAX_FILE, 'maxRawRgbaBytes': frei0r_video.MAX_RAW,
        'maxDurationSeconds': 2, 'minFrames': 2, 'minDimension': 8, 'maxDimension': 512, 'dimensionMultiple': 8,
        'audioPolicy': 'none-or-aligned-aac-lc-48khz-stereo',
        'workerExecuted': False, 'sandboxEnforcementVerified': False, 'mediaInspected': False,
    }
