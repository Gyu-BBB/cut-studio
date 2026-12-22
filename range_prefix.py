"""Rebase safe, plain-cut export regions without changing stored timelines."""
from dataclasses import dataclass

# Known normalized render fields only. A future renderer feature fails closed
# until its timestamp behavior is deliberately reviewed.
_BASE = frozenset('id trackId kind assetId start duration sourceIn x y scale opacity rotation volume brightness '
                  'contrast saturation cropLeft cropRight cropTop cropBottom maskShape maskX maskY maskWidth '
                  'maskHeight maskFeather maskInvert fadeIn fadeOut audioFadeIn audioFadeOut endX endY'.split())


@dataclass(frozen=True)
class PrefixPlan:
    clips: tuple
    region: tuple
    offset_frames: int


def plan(project, region, export_format):
    if not region or export_format not in {'mp4', 'prores422', 'hevc'} or project.get('trackAdjustment'):
        return None
    fps = project['fps']
    first, last = region
    # Amix is non-normalizing, and the default output limiter's short release
    # fits comfortably inside a full second of unchanged input history.
    guard = first - fps
    future = last + fps
    if guard < fps:
        return None
    muted = {t['id'] for t in project['tracks'] if t.get('muted')}
    assets = {a['id']: a for a in project['assets']}
    kept, video, audio = [], [], []
    for c in project['clips']:
        # Check all clips before discarding anything: matte/graph dependencies
        # can refer to clips that lie entirely outside the requested interval.
        if (c['kind'] not in {'video', 'audio'} or c.keys() - _BASE
            or c.get('maskShape', 'none') != 'none' or c.get('maskFeather') or c.get('maskInvert')
            or any(c.get(k) for k in ('fadeIn', 'fadeOut', 'audioFadeIn', 'audioFadeOut'))
            or c.get('endX') is not None or c.get('endY') is not None):
            return None
        if c['trackId'] in muted:
            continue
        start = round(c['start'] * fps)
        end = start + round(c['duration'] * fps)
        asset = assets[c['assetId']]
        if c['kind'] == 'video':
            # Importer metadata is the existing conservative H.264/MP4
            # integer-rate check, not a claim about all camera/VFR footage.
            if (asset.get('reverseSource') or {}).get('fps') not in {24, 25, 30, 50, 60}:
                return None
            video.append((start, end))
        if asset.get('hasAudio') and c['volume'] > 0:
            audio.append((start, end))
        if end > guard and start < future:
            # Fractional placement can make FFmpeg framesync select a different
            # timestamp after rebasing (notably mixed source/timeline rates).
            if start % fps or end % fps:
                return None
            kept.append((c, start))
    def overlapping(spans):
        spans = sorted(spans)
        return any(a[1] > b[0] for a, b in zip(spans, spans[1:]))
    if not kept or overlapping(video) or overlapping(audio):
        return None
    # Integer seconds preserve fractional frame timestamps and sample/millisecond
    # adelay phase. Keep the original source trim and entire retained clip.
    offset = min(guard, min(start for _, start in kept)) // fps * fps
    if offset < fps:
        return None
    return PrefixPlan(tuple(dict(c, start=(start-offset)/fps) for c, start in kept),
                      (first-offset, last-offset), offset)
