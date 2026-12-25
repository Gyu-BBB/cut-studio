"""Read-only handoff summary over the same supported serializer as export."""
import re
import subprocess

AAF_FORMATS=frozenset(('aaf','aaf-stereo','aaf-audio-only'))
FCPXML_VARIANTS=frozenset(('fcpxml-with-wav','fcpxml-origin','fcpxml-origin-with-wav'))
FORMATS=frozenset(('xml','edl','fcpxml','otio'))|FCPXML_VARIANTS
BAD_REQUEST='점검할 프로젝트와 교환 형식을 선택하세요.'
CHECK_FAILED='원본을 확인하지 못했어요. 파일과 접근 권한을 확인한 뒤 다시 시도하세요.'
MISSING='원본 미디어가 없어요. 원본을 다시 연결하세요.'
XML_CODES=frozenset(('title-generator','title-style','title-font','title-size','title-alignment','title-color',
                     'title-alpha','title-layout','title-other','disabled-clip','audio-filter','video-filter',
                     'linked-audio','track-mix','markers','export-range'))
VIDEO_WARNINGS={
    'otio':(('localPaths','local-media-paths'),),
    'edl':(('omittedClips','other-clips'),('omittedEffects','video-effects'),('omittedSourceAudio','source-audio'),
           ('omittedAudioEdits','audio-edits'),('omittedMarkers','markers'),('ignoredRange','export-range')),
    'fcpxml':(('omittedClips','other-clips'),('omittedEffects','video-effects'),('omittedAudioCuts','source-audio'),
              ('omittedAudioEdits','audio-edits'),('omittedMarkers','markers'),('ignoredRange','export-range')),
}


def check(request,export,aaf=None):
    if type(request) is not dict or set(request)!= {'format','project'}:
        raise ValueError(BAD_REQUEST)
    form,project=request['format'],request['project']
    if type(form) is not str or form not in FORMATS|AAF_FORMATS or type(project) is not dict:
        raise ValueError(BAD_REQUEST)
    if form in AAF_FORMATS:
        if aaf is None:raise ValueError(BAD_REQUEST)
        return {'format':form,**(aaf(project,False,audio_only=True) if form=='aaf-audio-only' else aaf(project,form=='aaf-stereo'))}
    try:
        result=export(form,project)
    except FileNotFoundError:
        return {'status':'blocked','format':form,'issue':MISSING}
    except (OSError,subprocess.SubprocessError):
        return {'status':'blocked','format':form,'issue':CHECK_FAILED}
    except ValueError as e:
        # Exporter validation produces user-facing messages; metadata parsing
        # failures are not echoed as raw exceptions with paths or file data.
        issue=e.args[0] if type(e.args[0] if e.args else None) is str else CHECK_FAILED
        scanned=re.sub(r'(?<!\d)24/25/30(?:/50/60)?(?!\d)','',issue)
        if 'file:' in scanned.lower() or any(c in scanned for c in ('/','\\','\n','\r')):
            issue=CHECK_FAILED
        return {'status':'blocked','format':form,'issue':issue[:220]}
    if form=='xml':
        pairs=((code,count) for code,count in result.get('omittedItems',{}).items() if code in XML_CODES)
    else:
        pairs=((code,result.get(key)) for key,code in VIDEO_WARNINGS['fcpxml' if form in FCPXML_VARIANTS else form])
    warnings=[{'code':code,'count':int(count)} for code,count in pairs if type(count) in (int,bool) and count>0]
    reply={'status':'review' if warnings else 'ready','format':form,'warnings':warnings}
    if type(result.get('cuts')) is int:reply['cuts']=result['cuts']
    if form in ('fcpxml-with-wav','fcpxml-origin-with-wav') and type(result.get('audioCuts')) is int:
        reply['audioCuts']=result['audioCuts']
    return reply
