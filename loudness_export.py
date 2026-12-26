"""Bounded two-pass EBU R128 filter for the rendered program mix."""
import json
import math
import re
from export_bitrate import configuration

TARGETS=(-24,-23,-16,-14)
PEAKS=(-1,-2,-3)
STAGES={'loudnessMeasure':98,'loudnessApply':98,'loudnessVerify':99}
CANCELLED='내보내기를 취소했어요.'
BAD_TARGET='지원하지 않는 정상화 목표 음량이에요.'
NO_AUDIO='PNG 시퀀스에는 음량 정상화를 적용할 수 없어요.'
UNMEASURABLE='음량을 측정할 수 없어요. 무음 또는 너무 짧은 구간인지 확인하세요.'
DID_NOT_COMPLETE='음량 정상화를 완료하지 못했어요.'
VERIFY='최종 파일이 목표 음량 또는 피크 범위에 맞지 않아 저장하지 않았어요.'
_FIELDS=('input_i','input_tp','input_lra','input_thresh','target_offset')

def target(value,image_sequence=False):
    if value is None:return None
    if type(value) is not int or value not in TARGETS:raise ValueError(BAD_TARGET)
    if image_sequence:raise ValueError(NO_AUDIO)
    return value

def peak_limit(value,goal):
    if value is None:return -1
    if goal is None or type(value) is not int or value not in PEAKS:raise ValueError(BAD_TARGET)
    return value

def measurement(log):
    for obj in reversed(re.findall(r'\{[^{}]{1,2048}\}',log)):
        try:
            data=json.loads(obj)
            values=tuple(float(data[k]) for k in _FIELDS)
        except (ValueError,KeyError,TypeError,OverflowError):continue
        if not all(map(math.isfinite,values)):
            raise ValueError(UNMEASURABLE)
        return values
    raise ValueError(UNMEASURABLE)

def apply(ffmpeg,source,destination,goal,ceiling,run,*,aac_kbps=192,authored_project=None):
    target(goal)
    peak_limit(ceiling,goal)
    if destination.suffix=='.mp4':configuration('mp4',None,aac_kbps)
    base=[ffmpeg,'-hide_banner','-nostdin','-y','-nostats','-loglevel','info']
    def source_args(p):
        return ['-protocol_whitelist','file','-f','mov','-i',str(p)]
    filters=f'loudnorm=I={goal}:TP={ceiling-.5:.1f}:LRA=20'
    read=lambda stage,p:measurement(run(stage,base+source_args(p)+[
        '-map','0:a:0','-vn','-sn','-dn','-af',filters+':print_format=json','-f','null','-']))
    integrated,peak,lra,threshold,offset=read('loudnessMeasure',source)
    if not (-70<=integrated<=0 and -99<=peak<=10 and 0<=lra<=99 and -99<=threshold<=0 and -99<=offset<=99):
        raise ValueError(UNMEASURABLE)
    settings=dict(zip(('measured_I','measured_TP','measured_LRA','measured_thresh','offset'),
                      (integrated,peak,lra,threshold,offset)))
    suffix=''.join(f':{k}={v:.2f}' for k,v in settings.items())
    audio=['-c:a','aac','-b:a',f'{aac_kbps}k'] if destination.suffix=='.mp4' else ['-c:a','pcm_s24le']
    authored_args=()
    if authored_project is not None:
        import project_authored_metadata
        authored_args=project_authored_metadata.mux_args(authored_project,'mp4' if destination.suffix=='.mp4' else 'prores422')
    run('loudnessApply',base+source_args(source)+[
        '-map','0:v:0','-map','0:a:0','-c:v','copy','-af',filters+suffix+':linear=true',
        '-ar','48000',*audio,'-movflags','+faststart',*authored_args,str(destination)])
    actual,true_peak,*_=read('loudnessVerify',destination)
    if abs(actual-goal)>1 or true_peak>ceiling:
        raise ValueError(VERIFY)
