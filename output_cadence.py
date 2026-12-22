"""Independent output sampling with exact frame-count/time preservation."""

FPS=frozenset((24,25,30,50,60))
NTSC_RATES={'24000/1001':(24000,1001),'30000/1001':(30000,1001),'60000/1001':(60000,1001)}
VIDEO_FORMATS=frozenset(('mp4','hevc','prores422','prores4444Alpha'))
BAD_RATE='지원하지 않는 내보내기 프레임 속도예요.'
BAD_FORMAT='선택한 내보내기 형식에는 별도 프레임 속도를 설정할 수 없어요.'
BAD_LENGTH='선택한 프레임 속도에서 정확한 길이를 표현할 수 없어요. 내보낼 범위 또는 프레임 속도를 바꾸세요.'


def frame_count(value,project_fps,ticks):
    # Never round the selected edit extent; the audio track retains its sample clock.
    num,den=NTSC_RATES[value] if type(value) is str else (value,1)
    count,remainder=divmod(ticks*num,project_fps*den)
    if remainder or count<=0:raise ValueError(BAD_LENGTH)
    return count


def choice(value,fmt,project_fps,ticks):
    if value is None:return None
    rational=type(value) is str and value in NTSC_RATES
    if not rational and (type(value) is not int or value not in FPS):raise ValueError(BAD_RATE)
    if fmt not in VIDEO_FORMATS or rational and fmt!='mp4':raise ValueError(BAD_FORMAT)
    frame_count(value,project_fps,ticks)
    return value if value!=project_fps else None


def video_filters(output_fps,project_fps,ticks):
    if output_fps is None:return ''
    count=frame_count(output_fps,project_fps,ticks)
    # One bounded clone supplies the intended extent at EOF before truncation.
    # Up-rounding never promotes a future project frame to an earlier time.
    return f'tpad=stop_mode=clone:stop=1,fps={output_fps}:start_time=0:round=up,trim=end_frame={count},'


def container_args(output_fps):
    if type(output_fps) is not str or output_fps not in NTSC_RATES:return ()
    # The MP4 movie clock drives edit lists, including the AAC priming trim.
    # A 1 kHz clock can shorten the declared AAC duration by partial milliseconds.
    # 240 kHz is a multiple of all three NTSC video clocks and 48 kHz audio.
    return ('-movie_timescale','240000')
