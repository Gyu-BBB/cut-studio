"""Read-only EBU R128 measurement of the actual native WAV program or float stem."""
import json
import re

RATE=48_000
MAX_SECONDS=120
MAX_CLIPS=32
LIMIT='프로그램 음량은 전체 120초와 오디오 포함 클립 32개까지 측정할 수 있어요.'
OPTION='프로그램 음량 측정은 WAV 편집 믹스에서만 사용할 수 있어요.'
ERROR='프로그램 음량 측정을 완료하지 못했어요.'


def bounds(project,frames,region):
    fps=project['fps']
    ids={a['id'] for a in project['assets'] if a['hasAudio']}
    if (fps not in (24,25,30,50,60) or not 0<frames<=MAX_SECONDS*fps or
        sum(c.get('assetId') in ids for c in project['clips'])>MAX_CLIPS):
        raise ValueError(LIMIT)
    start,end=region if region else (0,frames)
    if not 0<=start<end<=frames:raise ValueError(LIMIT)
    return start*(RATE//fps),end*(RATE//fps)


def measurement(log,start,end,*,floating=False):
    # ebur128 emits periodic frames and one terminal Summary. Keep only the
    # latter and insist on the named units and bounded numeric fields.
    if 'Summary:' not in log:raise ValueError(ERROR)
    summary=log.rsplit('Summary:',1)[1]
    def read(pattern):
        field=re.search(pattern,summary,re.MULTILINE)
        if not field:raise ValueError(ERROR)
        return float(field.group(1))
    integrated=read(r'^\s*I:\s+(-?[0-9]+\.[0-9]+) LUFS\s*$')
    lra=read(r'^\s*LRA:\s+([0-9]+\.[0-9]+) LU\s*$')
    peak=read(r'^\s*Peak:\s+(-inf|-?[0-9]+\.[0-9]+) dBFS\s*$')
    ceiling=80 if floating else 10
    if not (-70<=integrated<=ceiling and 0<=lra<=100 and (peak==float('-inf') or -180<=peak<=ceiling)):
        raise ValueError(ERROR)
    samples=end-start
    measured=integrated>-70 and samples>=19200
    return {'scope':'preMasterFloat32' if floating else 'postMasterPcm24','sampleRate':RATE,'channels':2,
            'startSample':start,'endExclusiveSample':end,
            'integratedLufs':integrated if measured else None,
            'truePeakDbtp':peak if peak!=float('-inf') else None,
            'loudnessRangeLu':lra if measured and samples>=144000 else None,
            'status':'short' if samples<19200 else 'measured' if measured else
                     'silence' if peak==float('-inf') else 'belowGate'}


def scan(executable,ffprobe,source,span,run,*,floating=False):
    start,end=span
    audio=['-protocol_whitelist','file','-f','wav','-i',str(source)]
    meta=run([ffprobe,'-v','error','-show_entries',
              'stream=codec_name,sample_rate,channels,time_base,duration_ts','-of','json',*audio],4,False)
    if meta is None:return None
    try:expected=json.loads(meta)['streams']
    except (ValueError,KeyError,TypeError) as exc:raise ValueError(ERROR) from exc
    if expected!=[{'codec_name':'pcm_f32le' if floating else 'pcm_s24le','sample_rate':'48000','channels':2,
                  'time_base':'1/48000','duration_ts':end-start}]:
        raise ValueError(ERROR)
    report=run([executable,'-hide_banner','-nostdin','-nostats','-loglevel','info','-xerror',
                *audio,'-map','0:a:0','-af','ebur128=peak=true:framelog=verbose',
                '-f','null','-'],20,True)
    # ebur128 is measurement only. The null muxer discards the unchanged signal.
    # ffmpeg labels its true-peak Summary value dBFS; the filter is expressly
    # in intersample true-peak mode, so the UI labels that field dBTP.
    return None if report is None else measurement(report.decode('utf-8','replace'),start,end,floating=floating)
