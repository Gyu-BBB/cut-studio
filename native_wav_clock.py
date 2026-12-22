"""Eligible zero-origin PCM WAV trims on the 48 kHz project sample grid."""

PCM = {'pcm_s16le', 'pcm_s24le', 'pcm_s32le', 'pcm_f32le', 'pcm_u8'}


def sample_count(info, ext):
    if ext != '.wav':
        return None
    try:
        streams = info['streams']
        if info['format']['format_name'] != 'wav' or len(streams) != 1:
            return None
        a = streams[0]
        n = a['duration_ts']
        if (a['codec_type'] != 'audio' or a['codec_name'] not in PCM
                or a['sample_rate'] != '48000' or a['time_base'] != '1/48000'
                or a['channels'] not in (1, 2) or a.get('start_pts', 0) != 0
                or type(n) is not int or n <= 0):
            return None
        return n
    except (KeyError, TypeError):
        return None


def clip_samples(source_frame, frame_count, fps, sample_end):
    # Supported project rates divide 48 kHz exactly.
    step = 48000 // fps
    start = source_frame * step
    return start, min(frame_count * step, sample_end - start)
