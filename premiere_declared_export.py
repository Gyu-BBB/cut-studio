"""Explicit synthetic declared interchange bundle, NOT an Adobe project writer."""
import base64,gzip,io,json,math,zipfile
import premiere_declared_clock_plan as planner
import premiere_declared_clock_draft as draft
import premiere_cut_import as clock
import source_technical, source_metadata, hdr_color, clip_retime, rgb_video_adjustment
from otio_export import PLAIN_KEYS,DEFAULTS

PROFILE='cut-studio-declared-picture-interchange-export-v1'
ERROR='Only simple silent picture tracks with exact source clock, explicit ordinal mapping and no unsupported authored settings can be exported.'
MAX_REQUEST=2*1024**2
MAX_ARCHIVE=256*1024
ROOT_KEYS={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
TRACK_KEYS={'id','name','type','muted','locked','syncRipple','editOff','insertTarget'}
BASE_ASSET_KEYS={'id','name','type','duration','width','height','hasAudio','url','previewUrl'}
REGISTRATION_FACTS={'sourceTechnical','sourceColor','reverseSource','rgbVideoSource','sourceMetadata'}
ASSET_KEYS=BASE_ASSET_KEYS|REGISTRATION_FACTS
OMISSIONS=['native project,track,clip and asset identities and names','source paths and source media binaries','read-only source probe descriptors and source metadata labels','original Adobe identity and host compatibility']


def need(ok):
    if not ok:raise ValueError(ERROR)


def identifier(v):return type(v)is str and draft.ID.fullmatch(v) is not None

def frame(v,fps):
    need(type(v) in (int,float) and math.isfinite(v) and v>=0)
    n=round(v*fps);need(abs(v*fps-n)<=1e-6 and n<=fps*planner.MAX_TIMELINE_SECONDS);return n


def neutral(v,want):
    if want is None or type(want)is bool or type(want)is str:return type(v)is type(want) and v==want
    return type(v) in (int,float) and math.isfinite(v) and v==want


def request(raw,confirmed):
    need(type(raw)is bytes and 0<len(raw)<=MAX_REQUEST)
    req=json.loads(raw,object_pairs_hook=planner.unique,parse_constant=lambda _:need(False))
    keys={'profile','project','mapping','acknowledged','trackOrder'}
    if confirmed:keys|={'confirmationDigest','sourceConfirmationDigest'}
    need(type(req)is dict and req.keys()==keys and req['profile']==PROFILE and req['acknowledged'] is True and req['trackOrder']=='bottom-first')
    if confirmed:need(all(type(req[k])is str and draft.HEX.fullmatch(req[k]) for k in ('confirmationDigest','sourceConfirmationDigest')))
    p=req['project'];need(type(p)is dict and set(p)<=ROOT_KEYS and ROOT_KEYS-{'markers','exportRange'}<=set(p))
    need(type(p['version'])is int and p['version']==1 and identifier(p['id']) and type(p['name'])is str and len(p['name'])<=160)
    need(p.get('markers',[])==[] and p.get('exportRange',{})=={})
    w,h,fps=(p[k] for k in ('width','height','fps'))
    need(all(type(v)is int for v in (w,h,fps)) and (w,h) in clock.SIZES and fps in planner.RATES)
    tracks,assets,clips=(p[k] for k in ('tracks','assets','clips'))
    need(type(tracks)is list and 1<=len(tracks)<=planner.MAX_TRACKS and type(assets)is list and 1<=len(assets)<=planner.MAX_SOURCES and type(clips)is list and 1<=len(clips)<=planner.MAX_ITEMS)
    tracks_by_id={};assets_by_id={}
    for i,t in enumerate(tracks,1):
        need(type(t)is dict and {'id','type'}<=t.keys()<=TRACK_KEYS and identifier(t['id']) and t['id'] not in tracks_by_id and t['type']=='visual')
        need(all(t.get(k,False) is False for k in ('muted','locked','syncRipple')) and ('name' not in t or type(t['name'])is str and len(t['name'])<=160))
        tracks_by_id[t['id']]=i
    for a in assets:
        need(type(a)is dict and {'id','type','hasAudio','duration','width','height'}<=a.keys()<=ASSET_KEYS and identifier(a['id']) and a['id'] not in assets_by_id)
        need(a['type']=='video' and a['hasAudio'] is False and type(a['width'])is int and type(a['height'])is int and (a['width'],a['height'])==(w,h))
        need('name' not in a or type(a['name'])is str and len(a['name'])<=160)
        need('url' not in a or a['url']=='/media/'+a['id']);need('previewUrl' not in a or a['previewUrl']=='/preview/'+a['id'])
        if 'sourceTechnical' in a:need(source_technical.validated(a['sourceTechnical']) is not None)
        duration=a['duration'];need(type(duration) in (int,float) and math.isfinite(duration) and duration>0)
        frames=round(duration*fps);need(1<=frames<=planner.MAX_SOURCE_FRAMES and abs(duration-frames/fps)<=.00000051)
        assets_by_id[a['id']]=frames
    rows=req['mapping'];need(type(rows)is list and len(rows)==len(assets))
    mapping={};declarations=[]
    for ordinal,r in enumerate(rows,1):
        need(type(r)is dict and r.keys()=={'mediaObjectOrdinal','assetId','originTicks','frameCount'} and type(r['mediaObjectOrdinal'])is int and r['mediaObjectOrdinal']==ordinal and r['originTicks']=='0')
        aid=r['assetId'];need(identifier(aid) and aid in assets_by_id and aid not in mapping and type(r['frameCount'])is int and r['frameCount']==assets_by_id[aid])
        mapping[aid]=ordinal;declarations.append({'mediaObjectOrdinal':ordinal,'originTicks':'0','frameCount':r['frameCount'],'rateNumerator':fps,'rateDenominator':1})
    seen=set();by_track={i:[] for i in tracks_by_id.values()};used=set()
    for c in clips:
        need(type(c)is dict and PLAIN_KEYS<=c.keys()<=PLAIN_KEYS|DEFAULTS.keys() and identifier(c['id']) and c['id'] not in seen and c['kind']=='video')
        need(identifier(c['trackId']) and c['trackId'] in tracks_by_id and identifier(c['assetId']) and c['assetId'] in mapping)
        for k,value in DEFAULTS.items():
            if k=='volume':need(type(c.get(k,1)) in (int,float) and c.get(k,1) in (0,1));continue # verified silent media
            need(k not in c or neutral(c[k],value))
        start,length,source=(frame(c[k],fps) for k in ('start','duration','sourceIn'))
        need(length>=1 and source+length<=assets_by_id[c['assetId']] and start+length<=planner.MAX_TIMELINE_SECONDS*fps)
        seen.add(c['id']);used.add(c['assetId']);by_track[tracks_by_id[c['trackId']]].append((start,start+length,source,source+length,mapping[c['assetId']]))
    need(used==set(mapping) and all(by_track.values()))
    cuts=[]
    for t,entries in by_track.items():
        previous=0
        for a,b,c,d,oid in sorted(entries):
            need(a>=previous);previous=b
            cuts.append({'mediaObjectOrdinal':oid,'startFrame':a,'endFrameExclusive':b,'declaredSourceInFrame':c,'declaredSourceOutFrameExclusive':d,**({'trackOrdinal':t} if len(tracks)>1 else {})})
    return req,p,declarations,cuts


def encode_graph(fps,track_count,source_count,cuts):
    # Fixed synthetic revision45, deterministic anonymous graph IDs, no
    # names/paths/native identities copied from the project or user input.
    uid=lambda n:f'00000000-0000-4000-8000-{n:012x}';step=planner.TICKS_PER_SECOND//fps
    out=['<?xml version="1.0" encoding="UTF-8"?>','<PremiereData Version="3">','<Project ObjectRef="1"/>',
         f'<Project ObjectID="1" ClassID="{planner.PROJECT_CLASS}" Version="45"/>',
         f'<Sequence ObjectUID="{uid(1)}"><TrackGroups><TrackGroup Index="0"><Second ObjectRef="2"/></TrackGroup></TrackGroups></Sequence>',
         f'<VideoTrackGroup ObjectID="2"><TrackGroup><FrameRate>{step}</FrameRate><Tracks>'+''.join(f'<Track Index="{i}" ObjectURef="{uid(10+i)}"/>' for i in range(track_count))+'</Tracks></TrackGroup></VideoTrackGroup>']
    for t in range(1,track_count+1):
        members=[i for i,c in enumerate(cuts) if c.get('trackOrdinal',1)==t]
        out.append(f'<VideoClipTrack ObjectUID="{uid(9+t)}"><ClipTrack><Track><Index>{t-1}</Index></Track><ClipItems><TrackItems>'+''.join(f'<TrackItem Index="{i}" ObjectRef="{10+j}"/>' for i,j in enumerate(members))+'</TrackItems></ClipItems></ClipTrack></VideoClipTrack>')
    for i,c in enumerate(cuts):
        oid=c['mediaObjectOrdinal'];a,b,si,so=(c[k]*step for k in ('startFrame','endFrameExclusive','declaredSourceInFrame','declaredSourceOutFrameExclusive'))
        out.extend([f'<VideoClipTrackItem ObjectID="{10+i}"><ClipTrackItem Version="8"><TrackItem Version="4"><Start>{a}</Start><End>{b}</End></TrackItem><SubClip ObjectRef="{100+i}"/></ClipTrackItem></VideoClipTrackItem>',
                    f'<SubClip ObjectID="{100+i}"><Clip ObjectRef="{200+i}"/><MasterClip ObjectURef="{uid(100+oid)}"/></SubClip>',
                    f'<VideoClip ObjectID="{200+i}"><Clip Version="18"><Source ObjectRef="{300+oid}"/><InPoint>{si}</InPoint><OutPoint>{so}</OutPoint><PlaybackSpeed>1</PlaybackSpeed></Clip><AdjustmentLayer>false</AdjustmentLayer></VideoClip>'])
    for oid in range(1,source_count+1):
        out.extend([f'<MasterClip ObjectUID="{uid(100+oid)}"><IsAdjustmentLayer>false</IsAdjustmentLayer></MasterClip>',
                    f'<VideoMediaSource ObjectID="{300+oid}"><MediaSource><Media ObjectURef="{uid(200+oid)}"/></MediaSource></VideoMediaSource>',f'<Media ObjectUID="{uid(200+oid)}"/>'])
    return gzip.compress(''.join(out+['</PremiereData>']).encode(),mtime=0)


def export_probe(fd,ffprobe,deadline,packets):
    return draft.probe_fd(fd,ffprobe,deadline,packets,include_format=not packets)


def verify_registration(declared,asset,suffix,info,frames,fps):
    # Registry and stream observations are obtained from the same held FDs
    # and checked again on confirm; never trust browser-supplied capability flags.
    need(type(asset)is dict and set(asset)<=ASSET_KEYS|{'filename','previewFilename'} and {'id','name','type','duration','width','height','hasAudio','url','filename','sourceTechnical','sourceColor'}<=asset.keys())
    # Raw browser asset may be the documented import draft's core projection;
    # every supplied field must equal the captured registry, no normalization
    # stripping or allowing stale/forged descriptors.
    need(all(k in asset and (type(v) in (int,float) and type(asset[k]) in (int,float) and math.isfinite(v) and math.isfinite(asset[k]) and v==asset[k] if k=='duration' else draft.canonical(v)==draft.canonical(asset[k])) for k,v in declared.items()))
    need(('previewUrl' in asset)==('previewFilename' in asset))
    if 'previewUrl' in asset:need(asset['previewUrl']=='/preview/'+asset['id'] and asset['previewFilename']==asset['id']+'-preview.mp4')
    v,=info['streams'];technical=source_technical.validated(asset['sourceTechnical'])
    need(technical is not None and technical==source_technical.from_probe(info,v,suffix) and technical['container'] in ('mp4','mov') and technical['videoCodec'] in ('h264','prores') and technical['videoProfile']!='unknown'
         and technical['declaredRate']==f'{fps}/1' and technical['clockStatus']=='timescale_reported' and technical['audioTrackCount']==0 and technical['audioCodecs']==[])
    color=hdr_color.tags(v);need(asset['sourceColor']==color and v.get('side_data_list') in (None,[]) and not hdr_color.hdr_flag(v))
    # Only explicit ordinary SDR YUV, not unknown/rotated/HDR/color-converted
    # representation. Source bytes are retained externally, not recolored.
    pix='yuv420p' if v['codec_name']=='h264' else 'yuv422p10le'
    need(hdr_color.key(v)==('bt709','bt709','bt709','tv',pix))
    reverse=clip_retime.reverse_source_info(v,suffix,True)
    need(('reverseSource' in asset)==(reverse is not None) and draft.canonical(asset.get('reverseSource'))==draft.canonical(reverse) and (reverse is None or reverse=={'fps':fps,'frames':frames}))
    if 'rgbVideoSource' in asset:
        need(reverse is not None and fps in rgb_video_adjustment.FPS and v['pix_fmt']=='yuv420p' and 0<asset['duration']<=rgb_video_adjustment.MAX_SOURCE_SECONDS
             and max(asset['width'],asset['height'])<=rgb_video_adjustment.MAX_SIDE and asset['width']*asset['height']<=rgb_video_adjustment.MAX_PIXELS
             and frames<=rgb_video_adjustment.MAX_SOURCE_SECONDS*fps and draft.canonical(asset['rgbVideoSource'])==draft.canonical({'fps':fps,'frames':frames}))
    metadata=source_metadata.from_probe(info,v,suffix)
    # Metadata labels (not source time origins or audio tracks) are explicitly
    # omitted in portable output, but must match the actual re-probed labels.
    need(set(metadata)<={'reel','cameraMake','cameraModel'} and ('sourceMetadata' in asset)==bool(metadata) and draft.canonical(asset.get('sourceMetadata',{}))==draft.canonical(metadata))


def export(raw,media,ffprobe,validate,*,confirmed=False,probe=export_probe):
    try:
        req,p,declarations,cuts=request(raw,confirmed);multi=len(p['tracks'])>1
        body=encode_graph(p['fps'],len(p['tracks']),len(p['assets']),cuts)
        plan=planner.plan(body,declarations,multitrack=multi);need(plan['cuts']==cuts)
        declared={'profile':planner.MULTI_PROFILE if multi else planner.PROFILE,'projectBase64':base64.b64encode(body).decode(),'projectSha256':draft.sha(body),'sourceClocks':declarations}
        selected={'profile':draft.MULTI_PROFILE if multi else draft.PROFILE,'declaredPlan':declared,'planDigest':plan['planDigest'],'width':p['width'],'height':p['height'],
                  'mapping':[{'mediaObjectOrdinal':r['mediaObjectOrdinal'],'assetId':r['assetId']} for r in req['mapping']],'acknowledged':True,**({'trackOrder':'bottom-first'} if multi else {})}
        if confirmed:selected['confirmationDigest']=req['sourceConfirmationDigest']
        declared_assets={a['id']:a for a in p['assets']}
        def bind(asset,suffix,info,frames):verify_registration(declared_assets[asset['id']],asset,suffix,info,frames,p['fps'])
        verification=draft.draft(draft.canonical(selected),media,ffprobe,validate,confirmed=confirmed,probe=probe,multitrack=multi,asset_binding=bind)
        need(verification['cuts']==cuts and verification['selectedRegistryBytesAndClockVerified'] is True and ('project' in verification)==confirmed and verification['projectSaved'] is False)
        source_digest=verification['confirmationDigest']
        receipt=[{'mediaObjectOrdinal':r['mediaObjectOrdinal'],'frameCount':r['frameCount'],'byteCount':r['byteCount'],'sourceSha256':r['sourceSha256']} for r in verification['sources']]
        digest=draft.sha(draft.canonical({'profile':PROFILE,'project':p,'mapping':req['mapping'],'sourceConfirmationDigest':source_digest,'planDigest':plan['planDigest']}))
        result={'profile':PROFILE,'confirmationDigest':digest,'sourceConfirmationDigest':source_digest,'trackCount':len(p['tracks']),'cutCount':len(cuts),'sourceReceipts':receipt,'omissions':OMISSIONS,'adobeHostVerified':False,'originalAdobeIdentityVerified':False,'projectModified':False}
        if confirmed:
            need(req['confirmationDigest']==digest and req['sourceConfirmationDigest']==source_digest and type(verification.get('project'))is dict)
            sidecar={'profile':PROFILE,'projectSha256':draft.sha(body),'planProfile':declared['profile'],'width':p['width'],'height':p['height'],'fps':p['fps'],'trackOrder':'bottom-first','sourceClocks':declarations,'sourceReceipts':receipt,'omissions':OMISSIONS,'hostVerified':False}
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_STORED) as z:
                for name,data in (('declared-picture.prproj',body),('declared-source-clocks.json',draft.canonical(sidecar))):
                    z.writestr(zipfile.ZipInfo(name),data)
            archive=buf.getvalue();need(0<len(archive)<=MAX_ARCHIVE)
            result.update(archiveBase64=base64.b64encode(archive).decode(),archiveSha256=draft.sha(archive))
        return result
    except (ValueError,OSError,TypeError,KeyError,ArithmeticError,UnicodeError,RecursionError,AttributeError):raise ValueError(ERROR) from None
