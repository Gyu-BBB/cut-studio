"""Independent output sampling with exact frame-count/time preservation."""

FPS=frozenset((24,25,30,50,60))
VIDEO_FORMATS=frozenset(('mp4','hevc','prores422','prores4444Alpha'))
BAD_RATE='지원하지 않는 내보내기 프레임 속도예요.'
BAD_FORMAT='선택한 내보내기 형식에는 별도 프레임 속도를 설정할 수 없어요.'
BAD_LENGTH='선택한 프레임 속도에서 정확한 길이를 표현할 수 없어요. 내보낼 범위 또는 프레임 속도를 바꾸세요.'


def choice(value,fmt,project_fps,ticks):
    if value is None:return None
    if type(value) is not int or value not in FPS:raise ValueError(BAD_RATE)
    if fmt not in VIDEO_FORMATS:raise ValueError(BAD_FORMAT)
    count, remainder=divmod(ticks*value,project_fps)
    if remainder or not count:raise ValueError(BAD_LENGTH)
    return value if value!=project_fps else None


def video_filters(output_fps,project_fps,ticks):
    if output_fps is None:return ''
    count=ticks*output_fps//project_fps
    # One bounded clone supplies the intended extent at EOF before truncation.
    # Up-rounding never promotes a future project frame to an earlier time.
    return f'tpad=stop_mode=clone:stop=1,fps={output_fps}:start_time=0:round=up,trim=end_frame={count},'
