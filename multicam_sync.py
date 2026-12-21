"""Local, bounded, conservative shared-audio alignment for 2–4 camera sources."""
from array import array
from itertools import accumulate
import math
import re
import subprocess
import sys
import threading

AUDIO_HZ = 4000
FEATURE_HZ = 100
WINDOW = AUDIO_HZ // FEATURE_HZ
ANALYSIS_SECONDS = 45
SEARCH_SECONDS = 8
MIN_OVERLAP = 160
GATE = threading.BoundedSemaphore(1)
IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _envelope(samples):
    count = len(samples) // WINDOW
    rms = []
    for i in range(count):
        block = samples[i * WINDOW:(i + 1) * WINDOW]
        rms.append(math.sqrt(sum(x * x for x in block) / WINDOW))
    if len(rms) < MIN_OVERLAP or sorted(rms)[int(len(rms) * .94)] < 35:
        return None
    # Log compression and local centering dampen gain and ambient-noise differences.
    energy = [math.log1p(x / 45) for x in rms]
    prefix = [0, *accumulate(energy)]
    out = []
    for i, x in enumerate(energy):
        a, b = max(0, i - 13), min(len(energy), i + 14)
        out.append(x - (prefix[b] - prefix[a]) / (b - a))
    if len([x for x in out if abs(x) > .1]) < 16:
        return None
    return out


def _delay(reference, other):
    n, m = len(reference), len(other)
    minimum = max(MIN_OVERLAP, int(min(n, m) * .54))
    if min(n, m) < minimum:
        return None
    a1, a2 = [0, *accumulate(reference)], [0, *accumulate(x*x for x in reference)]
    b1, b2 = [0, *accumulate(other)], [0, *accumulate(x*x for x in other)]
    peaks = []
    max_lag = SEARCH_SECONDS * FEATURE_HZ
    for lag in range(max(-max_lag, minimum - n), min(max_lag, m - minimum) + 1):
        a, b = max(0, -lag), max(0, lag)
        k = min(n-a, m-b)
        mu_a, mu_b = a1[a+k]-a1[a], b1[b+k]-b1[b]
        den_a = a2[a+k]-a2[a]-mu_a*mu_a/k
        den_b = b2[b+k]-b2[b]-mu_b*mu_b/k
        if min(den_a, den_b) < .2:
            continue
        dot = sum(x*y for x,y in zip(reference[a:a+k],other[b:b+k]))
        score = (dot-mu_a*mu_b/k) / math.sqrt(den_a*den_b)
        peaks.append((score,lag))
    if not peaks:
        return None
    score, lag = max(peaks)
    runner_up = max((s for s,d in peaks if abs(d-lag) >= 14), default=-1)
    # A distant competitor (e.g. repeated music beats) or boundary peak is ambiguous.
    if score < .63 or runner_up > score-.105 or abs(lag) >= max_lag:
        return None
    return lag, round(min(1, score), 3)


def suggest(payload, read_asset, ffmpeg, file_input):
    """Return editable normalized source-ins, not a project mutation."""
    ids = payload.get('assetIds') if isinstance(payload, dict) else None
    if (not isinstance(ids, list) or not 2 <= len(ids) <= 4
            or not all(isinstance(x, str) and IDENTIFIER.fullmatch(x) for x in ids)
            or len(set(ids)) != len(ids)):
        return {'ok': False, 'reason': 'uncertain'}
    if not GATE.acquire(blocking=False):
        return {'ok': False, 'reason': 'busy'}
    try:
        assets = [read_asset(id_) for id_ in ids]
        if any(a.get('type') != 'video' or not a.get('hasAudio') for a, _ in assets):
            return {'ok': False, 'reason': 'noAudio'}
        features = []
        for _, path in assets:
            proc = subprocess.run(
                [ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-threads', '1',
                 *file_input(path.suffix.lower()), '-i', str(path), '-map', '0:a:0',
                 '-vn', '-sn', '-dn', '-t', str(ANALYSIS_SECONDS), '-ac', '1', '-ar',
                 str(AUDIO_HZ), '-af', f'highpass=f=80,lowpass=f=1600,aresample={AUDIO_HZ}:async=1:first_pts=0',
                 '-f', 's16le', 'pipe:1'],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10, check=True,
            )
            samples = array('h')
            samples.frombytes(proc.stdout[:ANALYSIS_SECONDS*AUDIO_HZ*2])
            if sys.byteorder != 'little':
                samples.byteswap()
            feature = _envelope(samples)
            if feature is None:
                return {'ok': False, 'reason': 'silence'}
            features.append(feature)
        lags, confidence = [0], []
        for angle in features[1:]:
            match = _delay(features[0], angle)
            if match is None:
                return {'ok': False, 'reason': 'uncertain'}
            lag, score = match
            lags.append(lag)
            confidence.append(score)
        origin = min(lags)
        if min(len(feature)-(lag-origin) for feature,lag in zip(features,lags)) < MIN_OVERLAP:
            return {'ok': False, 'reason': 'uncertain'}
        return {'ok': True, 'offsets': [(lag-origin)/FEATURE_HZ for lag in lags], 'confidence': confidence}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return {'ok': False, 'reason': 'uncertain'}
    finally:
        GATE.release()
