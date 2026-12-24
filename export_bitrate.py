"""Validated, optional target bitrates. Default codec quality and muxing are unchanged."""

VIDEO_MIN=500
VIDEO_MAX=80000
AAC_VALUES=frozenset((96,128,192,256,320))
INVALID='내보내기 비트레이트가 지원되는 범위를 벗어났어요.'
UNSUPPORTED='선택한 내보내기 형식은 이 비트레이트 설정을 지원하지 않아요.'


def configuration(fmt,video,audio):
    if video is not None:
        if type(video) is not int or not VIDEO_MIN<=video<=VIDEO_MAX:
            raise ValueError(INVALID)
        if fmt!='mp4':
            raise ValueError(UNSUPPORTED)
    if audio is not None:
        if type(audio) is not int or audio not in AAC_VALUES:
            raise ValueError(INVALID)
        if fmt not in ('mp4','hevc'):
            raise ValueError(UNSUPPORTED)
    return (video,audio) if video is not None or audio is not None else None


def codec_args(default,rates):
    if rates is None:
        return default
    video,audio=rates
    settings=list(default)
    if video is not None:
        # The explicit hardware path already has a target bitrate, not CRF.
        if settings[settings.index('-c:v')+1]=='h264_videotoolbox':
            settings[settings.index('-b:v')+1]=f'{video}k'
        else:
            i=settings.index('-crf')
            settings[i:i+2]=['-b:v',f'{video}k']
    if audio is not None:
        settings[settings.index('-b:a')+1]=f'{audio}k'
    return tuple(settings)
