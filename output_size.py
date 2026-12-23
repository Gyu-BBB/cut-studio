"""Bounded final-raster sizing without changing timeline geometry."""

VIDEO_FORMATS=frozenset(('mp4','hevc','prores422','prores4444Alpha'))
SIZES={f'{w}x{h}':(w,h) for w,h in (
    (1280,720),(720,1280),(720,720),(2560,1440),(1920,1080),(1080,1920),(1080,1080),(3840,2160),(2160,3840)
)}
BAD_SIZE='지원하지 않는 출력 해상도예요.'
BAD_FORMAT='선택한 내보내기 형식에는 별도 해상도를 설정할 수 없어요.'


def choice(value,fmt,project_size):
    if value is None:return None
    if type(value) is not str or value not in SIZES:raise ValueError(BAD_SIZE)
    if fmt not in VIDEO_FORMATS:raise ValueError(BAD_FORMAT)
    size=SIZES[value]
    return size if size!=project_size else None


def fit_geometry(output_size,project_size):
    if output_size is None:return (*project_size,0,0)
    ow,oh=output_size
    pw,ph=project_size
    # Keep even pad offsets even for 4:2:0 chroma; truncate by at most 3 pixels.
    if ow*ph<=oh*pw:
        sw,sh=ow,ow*ph//(4*pw)*4
    else:
        sw,sh=oh*pw//(4*ph)*4,oh
    return sw,sh,(ow-sw)//2,(oh-sh)//2


def video_filters(output_size,project_size,transparent):
    if output_size is None:return ''
    ow,oh=output_size
    sw,sh,left,top=fit_geometry(output_size,project_size)
    edge='black@0.0' if transparent else 'black'
    alpha='format=rgba,' if transparent else ''
    return f'{alpha}scale={sw}:{sh}:flags=bicubic,pad={ow}:{oh}:{left}:{top}:color={edge},setsar=1,'
