"""Native 4K portrait whole-project geometry/cadence only; no media or encoder."""
import output_size
import output_cadence

SIZE='2160x3840'
FORMATS=output_size.VIDEO_FORMATS
RATES=(30,60)
MAX_TICKS=36000


def plan(width,height,project_fps,ticks,fmt,output_fps):
    if (any(type(v) is not int for v in (width,height,project_fps,ticks,output_fps))
            or (width,height) not in output_size.SIZES.values() or project_fps not in output_cadence.FPS
            or not 1<=ticks<=MAX_TICKS or type(fmt) is not str or fmt not in FORMATS or output_fps not in RATES):
        raise ValueError('Invalid portrait profile metadata.')
    # These are the exact same choices and fit calculation as the native renderer.
    dims=output_size.choice(SIZE,fmt,(width,height))
    if dims is None:sw,sh,x,y=width,height,0,0
    else:sw,sh,x,y=output_size.fit_geometry(dims,(width,height))
    result={'kind':'portrait_output_profile','format':fmt,'size':SIZE,'outputWidth':2160,'outputHeight':3840,
            'projectWidth':width,'projectHeight':height,'projectFps':project_fps,'projectFrames':ticks,
            'outputFps':output_fps,'scaledWidth':sw,'scaledHeight':sh,'padLeft':x,'padTop':y,
            'padding':'transparent' if fmt=='prores4444Alpha' else 'black',
            'mediaInspected':False,'encoderChecked':False,'rendered':False}
    try:
        output_cadence.choice(output_fps,fmt,project_fps,ticks)
        count=output_cadence.frame_count(output_fps,project_fps,ticks)
    except ValueError:
        return {**result,'status':'inexact_duration','outputFrames':None}
    return {**result,'status':'geometry_cadence_compatible','outputFrames':count}
