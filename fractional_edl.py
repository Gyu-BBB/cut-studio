"""Strict native 30000/1001 DF hard-cut exchange for the opt-in workbench."""
import re

import edl
import fractional_project as frac

ERROR='실험 EDL은 원본 하나, 연속 영상 하드 컷 1~4개와 29.97 DF만 지원해요.'
SOURCE='DF 타임코드 트랙이 있는 검증된 무음 29.97 MP4 원본을 연결하세요.'
ORIGIN='EDL의 소스 시작 타임코드가 선택한 원본과 다르거나 컷이 원본 범위를 벗어나요.'
MAX_BYTES=3000
TOKENS={'BL','BLACK'}
ALLOWED_NOTE='* NATIVE SILENT CUTS ONLY - NO MEDIA OR PATHS'


def df_label(i):
    if type(i) is not int or not 0<=i<24*6*17982:raise ValueError(ERROR)
    block,within=divmod(i,17982)
    skipped=block*18+2*(max(0,within-2)//1798)
    label=edl.tc(i+skipped,30)
    return label[:8]+';'+label[9:]


def composition(text):
    if (type(text) is not str or len(text.encode('utf-8',errors='surrogatepass'))>MAX_BYTES
        or any(not 32<=ord(c)<=126 and c not in '\r\n\t\ufeff' for c in text)):
        raise ValueError(ERROR)
    for raw in text.lstrip('\ufeff').splitlines():
        line=raw.strip()
        if not line or line.upper().startswith(('TITLE:','FCM:')):continue
        if edl.METADATA.fullmatch(line) or line==ALLOWED_NOTE or edl.DF_EVENT.fullmatch(line):continue
        # No directives, relink labels, speed changes or silent dropping.
        raise ValueError(ERROR)
    _title,metadata,_events=edl._parse(text,drop_report=True)
    rows=edl.inspect_drop_frame({'edl':text})['rows']
    if not 1<=len(rows)<=4:raise ValueError(ERROR)
    reel=rows[0]['reel'];at=first=rows[0]['recordFrames'][0]
    if reel in TOKENS:raise ValueError(ERROR)
    if 'RECORD ORIGIN' in metadata and edl.df_frame(metadata['RECORD ORIGIN'])!=first:
        raise ValueError(ERROR)
    for row in rows:
        if row['reel']!=reel or row['recordFrames'][0]!=at:raise ValueError(ERROR)
        at=row['recordFrames'][1]
    if at-first>frac.MAX_FRAMES:raise ValueError(ERROR)
    return reel,first,rows,metadata.get('SOURCE ORIGIN')


def verified_source(asset,dims,read_asset,ffprobe,file_input):
    if type(asset) is not str or not frac.ASSET.fullmatch(asset):raise ValueError(SOURCE)
    try:
        a,p=read_asset(asset)
        if a.get('type')!='video' or a.get('hasAudio'):raise ValueError(SOURCE)
        frames,audio,clock=frac.probe(p,ffprobe,file_input,dims,frac.PROFILE)
    except (FileNotFoundError,ValueError,OSError) as exc:
        raise ValueError(SOURCE) from exc
    if audio or clock is None:raise ValueError(SOURCE)
    return frames,clock


def incoming(data,raw,read_asset,ffprobe,file_input):
    if type(raw) is not dict or set(raw)!={'id','revision','assetId','edl'} or type(raw['revision']) is not int:
        raise ValueError(ERROR)
    reel,first,rows,declared=composition(raw['edl'])
    if not frac.WORK.acquire(blocking=False):raise ValueError(frac.BUSY)
    try:
        p=frac.open_project(data,raw['id'])
        if p['revision']!=raw['revision']:raise ValueError(frac.STALE)
        if p['frameRate']!=frac.PROFILE or p['cuts']:raise ValueError(ERROR)
        frames,clock=verified_source(raw['assetId'],(p['width'],p['height']),read_asset,ffprobe,file_input)
        base=edl.df_frame(clock)
        if declared is not None and edl.df_frame(declared)!=base:raise ValueError(ORIGIN)
        cuts=[]
        for row in rows:
            start,end=(x-base for x in row['sourceFrames'])
            if not 0<=start<end<=frames:raise ValueError(ORIGIN)
            cuts.append({'assetId':raw['assetId'],'sourceInFrame':start,'lengthFrames':end-start})
        start=df_label(first)
        frac.validate({**p,'cuts':cuts,'startTimecode':start})
        return {'reel':reel,'sourceStartTimecode':clock,'startTimecode':start,'cuts':cuts}
    finally:frac.WORK.release()


def outgoing(data,raw,read_asset,ffprobe,file_input):
    if type(raw) is not dict or set(raw)!={'id','revision','reel'} or type(raw['revision']) is not int:
        raise ValueError(ERROR)
    reel=raw['reel']
    if type(reel) is not str or not edl.REEL.fullmatch(reel) or reel in TOKENS:raise ValueError(ERROR)
    if not frac.WORK.acquire(blocking=False):raise ValueError(frac.BUSY)
    try:
        p=frac.open_project(data,raw['id'])
        if p['revision']!=raw['revision']:raise ValueError(frac.STALE)
        ids={c['assetId'] for c in p['cuts']}
        if p['frameRate']!=frac.PROFILE or len(ids)!=1:raise ValueError(ERROR)
        frames,clock=verified_source(ids.pop(),(p['width'],p['height']),read_asset,ffprobe,file_input)
        source=edl.df_frame(clock);record=edl.df_frame(p.get('startTimecode','00:00:00;00'))
        rows=['TITLE: Cut Studio 29.97 Native Cuts','FCM: DROP FRAME','','* CUT STUDIO FPS: 30000/1001',
              '* CUT STUDIO RECORD ORIGIN: '+df_label(record),'* CUT STUDIO SOURCE ORIGIN: '+df_label(source),
              ALLOWED_NOTE,'']
        for i,c in enumerate(p['cuts'],1):
            at,n=c['sourceInFrame'],c['lengthFrames']
            if at+n>frames:raise ValueError(ORIGIN)
            spans=map(df_label,(source+at,source+at+n,record,record+n))
            rows.append(f'{i:03}  {reel} V     C        '+' '.join(spans))
            record+=n
        return {'edl':'\r\n'.join(rows)+'\r\n','cuts':len(p['cuts'])}
    finally:frac.WORK.release()
