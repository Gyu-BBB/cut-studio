#!/usr/bin/env python3
"""Local Cut Studio HTTP/media engine. No installation, account, or remote requests."""
from __future__ import annotations
import bounded_cut_mix
import vignette_source
import sequence_still_clock
from fractions import Fraction
import hdr10_copy, hdr10_crop, hdr10_cuts, hdr10_package, hdr10_trim, hdr_color, rec709_export, rec709_hard_cuts, rec709_trim_crop, source_df
import argparse, contextlib, hashlib, json, math, mimetypes, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time, uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, quote, unquote, urlsplit
import studio_features
import program_loudness
import audio_copy_provenance
import marker_placement, apple_eq_local, native_tone, frei0r_local, frei0r_video, audio_stems
from render_preflight import PRIVATE_MP4_1080_FRAMES, PRIVATE_PRORES_RANGE_FRAMES, WAV_PCM24_PRESET as WAV_EXPORT
from title_color_edit import is_title_color, TITLE_COLOR_DEFAULT
from title_size_edit import FONT_SIZE_MIN, FONT_SIZE_MAX, NATIVE_FONT_SIZE_DEFAULT
from audio_fade_edit import fade_max_seconds
from clip_position_edit import POSITION_MIN, POSITION_MAX, POSITION_DEFAULT
from clip_rotation_edit import ROTATION_MIN, ROTATION_MAX, ROTATION_DEFAULT
from clip_scale_edit import SCALE_MIN, SCALE_MAX, SCALE_DEFAULT
from clip_brightness_edit import BRIGHTNESS_MIN, BRIGHTNESS_MAX, BRIGHTNESS_DEFAULT
from clip_opacity_edit import OPACITY_MIN, OPACITY_MAX, OPACITY_DEFAULT
from clip_volume_edit import VOLUME_MIN, VOLUME_MAX, VOLUME_DEFAULT
from track_gain_edit import MIN_GAIN_DB, MAX_GAIN_DB
import premiere_cut_import, premiere_cut_export
import effect_packages, exchange, exchange_preflight, otio_export, otio_import, edl, fcpxml_import, fcpxml_export, psd_io, psd_layers, psd_export_layers, mask_tracking, mask_frame_edits, lut_library, audio_wave, multicam_sync, visual_presets, audio_fx
from transitions import normalize_transition, active_transition, wrap_transition, SPATIAL, has_lower_visual, wrap_spatial_transition, MATCH, MATCH_WARN, MATCH_OUTPUT, MATCH_MAX_PIXELS, MATCH_BUDGET, motion_match_supported, wrap_motion_match
import fractional_project, curve_audio, png_sequence, image_sequence_import, webm_clock, native_aac_clock, native_wav_clock
import clip_groups
import nested_preview, nested_project_store, rgb_video_adjustment, layer_style_output, layer_shadow, multicam_group, linked_source, clone_stamp, project_package, project_migration, brush_strokes, vector_shapes, region_fill, fill_layers, adjustment_layers
import audio_crossfade, clip_retime, graphic_blend, mosaic_effect, highlight_glow, lens_warp, noise_grain, photo_filters, mask_compound
import hardware_diagnostics, encode_policy, loudness_export, export_bitrate, output_cadence, output_size
import mask_similarity, range_prefix, vfr_predecessor, long_proxy_clock
import effect_scopes, track_layers
from mask_refinement import feather_amount, alpha_filter
import color_curves, sampled_blur, sdr_grade, title_typography, media_bin, source_metadata, multicam_timecode
import project_authored_metadata
import subclips
import flac_export
from motion import linear_endpoint_motion, normalize_motion, overlay_position
from transform_keys import normalize_transform_keys, build_transform_filters, animated_brightness_filter, animated_saturation_filter, MAX_BRIGHTNESS_PIXEL_FRAMES, animated_soft_focus_filter, MAX_SOFT_FOCUS_PIXEL_FRAMES

ROOT = Path(__file__).resolve().parent
APP_VERSION = (ROOT/'VERSION').read_text(encoding='ascii').strip()
STATIC = ROOT / 'static'
DATA = Path(os.environ.get('CUT_STUDIO_DATA', ROOT / 'data')).resolve()
MEDIA, PROJECTS, EXPORTS = [DATA / x for x in ('media', 'projects', 'exports')]
RECOVERY = DATA / 'recovery'
DRAFT_LOCK = threading.Lock()
PACKAGE_LOCK = threading.Lock()
import media_toolchain

FFMPEG, FFPROBE = media_toolchain.configured_pair() or (
    shutil.which('ffmpeg') or '/opt/homebrew/bin/ffmpeg',
    shutil.which('ffprobe') or '/opt/homebrew/bin/ffprobe')
ID = re.compile(r'^[a-zA-Z0-9_-]{1,64}$')
SAFE_EXT = {'.mp4','.mov','.m4v','.mkv','.mxf','.webm','.avi','.mpg','.mpeg','.mp3','.wav','.m4a','.aac','.flac','.ogg','.opus','.aiff','.aif','.png','.jpg','.jpeg','.webp','.tiff','.tif','.bmp'}
IMG_EXT = {'.png','.jpg','.jpeg','.webp','.tiff','.tif','.bmp'}
PROBE_FMT = {'.mp4':'mov','.mov':'mov','.m4v':'mov','.m4a':'mov','.mkv':'matroska','.mxf':'mxf','.webm':'matroska','.avi':'avi','.mpg':'mpeg','.mpeg':'mpeg','.wav':'wav','.mp3':'mp3','.aac':'aac','.flac':'flac','.ogg':'ogg','.opus':'ogg','.aiff':'aiff','.aif':'aiff'}
AUD_EXT = {'.mp3','.wav','.m4a','.aac','.flac','.ogg','.opus','.aiff','.aif'}
import track_matte
import stabilization

import color_proof
import aaf_inspect
import aaf_export
import aaf_relink
import sequences
from native_project_effects import BINARY_THRESHOLD, MIRROR_EFFECTS, RGB_ROUTE, VIGNETTE, SUPPORTED_EFFECTS, effect_findings

UI_ASSETS = {'generated-audio.js','generated-still.js','monitor-guides.js','render-queue.js','timeline-view-zoom.js','timeline-track-height.js','project-authored-metadata.js','source-profile-suggestion.js','project-notes.js','asset-usage.js','pen-diagnostic.html','pen-diagnostic.js','pen-diagnostic.css','dirty-guard.js','locale.js','fractional-entry.js','apple-eq.js','fixed-vst3.js','fixed-vst3-parameter.js','vst3-preset-envelope.js','marker-placement.js','marker-range.js','guide-exchange.js','timeline-snap.js','timeline-shuttle.js','mogrt-inspect.js','aaf-relink.js','aaf-export.js','aaf-inspector.js','color-proof.js','nested-native-view.html','nested-native-view.js','nested-workbench.html','nested-workbench.js','nested-workbench.css','atn-inspect.js','premiere-preset-inspect.js','premiere-opacity-draft.js','premiere-opacity-keys-draft.js','premiere-declared-draft.js','premiere-declared-export.js','private-copy-envelope.js','premiere-opacity-handoff.js','abr-brush.js','grd-gradient.js','pat-pattern.js','timecode-calculator.js','layer-gloss.js','layer-outline.js','motion-match.js','stabilization.js','track-matte.js','clone-stamp.js','adjustment-layer.js','compound-mask.js','fill-layer.js','photo-filter-gallery.js','title-motion.js','title-motion-recipes.js','region-fill.js','brush-tip.js','vector-shapes.js','command-search.js','audio-deesser-worklet.js','keyboard-shortcuts.js','export-presets.js','encode-policy.js','clip-retime.js','hardware-diagnostics.js','workspace-plan.js','panel-sizing.js','index.html','styles.css','editor.js','media-bin.js','unused-bin-assets.js','timeline.css','inspector.js','icon.svg','exchange.js','motion.js','multicam.js','psd_io.js','psd-report.js','scopes.js','lut.js','lut-library.js','fx-stack.js','captions.js','caption-srt.js','psd_layers.js','psd_bottom_first_pair.js','psd_bottom_first_stack.js','audio-wave.js','psd_export_layers.js','transform-keys.js','visual-presets.js','native-preset-codec.js','effect-packages.js','audio-fx.js','audio-meter.js','audio-crossfade.js','transitions.js','range-edit.js','region-lift.js','region-extract.js','precision-edit.js','mask-refinement.js','mask-frame-edits.js','av-link.js','clip-groups.js','clip-batch-move.js','ase-swatches.js','still-formats.js','feature-host.js','effect-registry.js','video-effects-key.js','video-effects-color.js','video-effects-detail.js','video-effects-geometry.js','video-effects-overlay.js','audio-effects.js','audio-ducking.js','multi-select.js','clip-duration.js','grab-move.js','timeline-spacer.js','edit-targets.js','match-frame.js','track-view.js','timeline-drag-ux.js','timeline-tools.js','clip-thumbnails.js','clip-badges.js','waveform-options.js','timeline-ruler.js','transport-nav.js','a11y-status.js','appearance.js','context-hints.js','audio-scrub.js','history-panel.js','project-versions.js','marker-manager.js','project-profile.js','preview-cache.js','cache-manager.js','proxy-policy.js','effect-scopes.js','preview-bypass.js','effect-browser.js','effect-copy.js','caption-languages.js','caption-formats.js','caption-editor.js','title-templates.js','sequences.js','bin-metadata.js','bin-virtual-list.js','bin-views.js','hover-scrub.js','relink-review.js','asset-replace.js','scene-detect.js','media-transcode.js','media-generators.js','stream-mapping.js','voice-record.js','speech-captions.js','mixer-meters.js','batch-export.js','render-jobs.js','output-profiles.js','clip-library.js','kdenlive-exchange.js','source-monitor.js','preview-quality.js','monitor-view.js','frame-capture.js','scopes-panel.js','workspace-layouts.js','toolbar-editor.js','effect-keyframes.js','dope-sheet.js','auto-keyframe.js','tracker-links.js','track-composite.js','luma-wipes.js','auto-mix.js','effect-gl.js','project-folder.js','bin-subclips.js','timeline-performance.js'}
HANDLED_MIME = {'.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.html':'text/html; charset=utf-8','.json':'application/json','.mkv':'video/x-matroska','.mxf':'application/mxf','.wav':'audio/wav','.flac':'audio/flac','.mp4':'video/mp4','.mov':'video/quicktime','.aac':'audio/aac','.m4a':'audio/mp4','.m4v':'video/mp4','.zip':'application/zip'}
EXPORT_PROFILES = {
    audio_stems.PRESET: ('.zip', None, audio_stems.CODEC),
    WAV_EXPORT: ('.wav', None, ('-vn','-c:a','pcm_s24le','-ar','48000','-ac','2','-f','wav')),
    flac_export.PRESET: ('.flac', None, flac_export.CODEC),
    'mp4': ('.mp4', 'yuv420p', (
        '-c:v','libx264','-threads','4','-preset','veryfast','-crf','18',
        '-c:a','aac','-b:a','192k','-movflags','+faststart')),
    'hevc': ('.mp4', 'yuv420p', (
        '-c:v','hevc_videotoolbox','-allow_sw','0','-profile:v','main',
        '-q:v','65','-tag:v','hvc1','-c:a','aac','-b:a','192k','-movflags','+faststart')),
    'prores422': ('.mov', 'yuv422p10le', (
        '-c:v','prores_ks','-profile:v','2','-tag:v','apcn','-threads','4',
        '-c:a','pcm_s24le','-movflags','+faststart')),
    'prores4444Alpha': ('.mov', 'yuva444p10le', (
        '-c:v','prores_ks','-profile:v','4','-alpha_bits','16','-tag:v','ap4h','-threads','4',
        '-c:a','pcm_s24le','-movflags','+faststart')),
}
TASKS: dict[str,dict] = {}
ACTIVE_RENDER={}
LOCK = threading.Lock()
PROXY_TASKS={}
HARDWARE_PROXY_ACTIVE=False
PROXY_PENDING=deque()
PROXY_DRAINING=False
PROXY_BATCHES={}
PROXY_FAILURES={}
PROXY_BATCH_LIMIT=6
PROXY_QUEUE_LIMIT=8
PROXY_HISTORY_LIMIT=16
PROXY_POOL=ThreadPoolExecutor(max_workers=1,thread_name_prefix='proxy')
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='render')
from native_export_limits import MAX_FILE, MAX_TIME, MAX_TRACKS, MAX_CLIPS, MAX_ASSETS, ORDINARY_RENDER_WALL_SECONDS

def slug(text: object, default: str = '새 프로젝트') -> str:
    result = str(text or '').strip()[:80]
    result = re.sub(r'[\x00-\x1f\x7f/\\:]', '_', result).strip(' .')
    return result or default

def cleanid(value):
    return value if isinstance(value,str) and ID.fullmatch(value) else None

def number(x, default, lo, hi):
    if isinstance(x,bool): x = default
    try: x=float(x)
    except (TypeError,ValueError): x=default
    if not math.isfinite(x): x=default
    return min(hi,max(lo,x))

def write_json(path, payload, *, sync_before_publish=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex)
    try:
        with tmp.open('x',encoding='utf-8') as f:
            json.dump(payload,f,ensure_ascii=False,indent=2); f.write('\n')
            if sync_before_publish:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        with contextlib.suppress(FileNotFoundError): tmp.unlink()

def write_effect_registry(path, payload):
    # A successful check/compile must not publish a catalog after an I/O
    # failure while staging its bytes. Do not follow a failed sync with rename.
    try:
        write_json(path, payload, sync_before_publish=True)
    except OSError:
        raise ValueError('효과 패키지 목록을 저장하지 못했어요. 이전 목록은 유지돼요.') from None


def load(path):
    if path.is_symlink(): raise ValueError('링크 파일은 읽지 않아요.')
    with path.open(encoding='utf-8') as f:return json.load(f)

def draft_meta(path):
    d=load(path)
    if not isinstance(d,dict) or not isinstance(d.get('project'),dict):raise ValueError('복구 사본을 읽지 못했어요.')
    return {'id':path.stem,'name':slug(d['project'].get('name')), 'updated':path.stat().st_mtime}

def draft_save(payload):
    if not isinstance(payload,dict):raise ValueError('복구 사본을 읽지 못했어요.')
    writer=cleanid(payload.get('writer'))
    if not writer or not re.fullmatch('[0-9a-f]{32}',writer):raise ValueError('복구 사본을 읽지 못했어요.')
    d=validate(payload.get('project'),allow_clip_groups=True,allow_subclips=True)
    path=RECOVERY/(writer+'-'+d['id']+'.json')
    with DRAFT_LOCK:
        if not path.exists() and sum(1 for _ in RECOVERY.glob('*.json'))>=100:
            raise ValueError('복구 사본이 100개예요. 프로젝트 열기에서 불필요한 사본을 정리하세요.')
        write_json(path,{'project':d})
        return draft_meta(path)

def draft_path(id_):
    if not re.fullmatch(r'[0-9a-f]{32}-[A-Za-z0-9_-]{1,64}',id_ or ''):raise ValueError('복구 사본을 읽지 못했어요.')
    return RECOVERY/(id_+'.json')

def validate_asset_record(id_,asset):
    if (type(asset) is not dict or asset.get('id')!=id_ or not isinstance(asset.get('filename'),str)
            or Path(asset['filename']).name!=asset['filename']):
        raise ValueError('미디어 목록이 손상됐어요.')
    return asset

def read_relink_asset_metadata(id_):
    # A missing WAV may still have an exact canonical registration receipt.
    # Read only that ID's bounded JSON, never the missing media path.
    import stat
    if not cleanid(id_):raise ValueError('미디어 ID가 잘못됐어요.')
    error='미디어 목록이 손상됐어요.'
    path=MEDIA/(id_+'.json')
    cap=2*1024**2
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return None  # Registration itself absent; only saved metadata remains.
    except OSError as exc:
        raise ValueError(error) from exc
    try:
        with os.fdopen(fd,'rb') as f:
            before=os.fstat(f.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_uid!=os.geteuid() or not 0<before.st_size<=cap:
                raise ValueError(error)
            raw=f.read(cap+1)
            after=os.fstat(f.fileno())
            stamp=lambda st:(st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
            if len(raw)!=before.st_size or stamp(before)!=stamp(after) or stamp(before)!=stamp(path.lstat()):
                raise ValueError(error)
        def unique(rows):
            value=dict(rows)
            if len(value)!=len(rows):raise ValueError(error)
            return value
        asset=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(error)))
        return validate_asset_record(id_,asset)
    except (OSError,ValueError,TypeError,RecursionError) as exc:
        raise ValueError(error) from exc

def read_asset(id_):
    if not cleanid(id_): raise ValueError('미디어 ID가 잘못됐어요.')
    root=sequences.media_root(id_,MEDIA,DATA)
    asset=validate_asset_record(id_,load(root/(id_+'.json')))
    path=root/asset['filename']
    if path.is_symlink(): raise ValueError('링크 파일은 읽지 않아요.')
    if not path.is_file(): raise FileNotFoundError('미디어 파일이 없어요.')
    return asset,path

def proxy_path(id_):
    return MEDIA/(id_+'.proxy.mp4')

def project_for_relink(id_):
    if not cleanid(id_):raise ValueError('잘못된 프로젝트 ID예요.')
    p=load(PROJECTS/(id_+'.cutstudio.json'))
    from mask_extent_workbench import reject_ordinary
    reject_ordinary(p)
    if not isinstance(p,dict) or p.get('id')!=id_ or not isinstance(p.get('assets'),list):
        raise ValueError('프로젝트를 확인하지 못했어요.')
    return nested_project_store.reject(p)

def missing_sources(p):
    missing=[]
    for asset in p['assets']:
        if not isinstance(asset,dict) or not cleanid(asset.get('id')):raise ValueError('유효하지 않은 미디어예요.')
        try: read_asset(asset['id'])
        except FileNotFoundError:
            missing.append({k:asset.get(k) for k in ('id','name','type','width','height','duration','hasAudio')})
    return missing

RGB_ROUTE_PARAMS=('fromRed','fromGreen','fromBlue')
BINARY_PIXEL_BUDGET=150_000_000
VIGNETTE_PIXEL_BUDGET=150_000_000

def normalize_effects(items):
    if not isinstance(items,list):return []
    if any(isinstance(fx,dict) and mosaic_effect.active(fx) for fx in items[8:]):
        raise ValueError('모자이크가 효과 스택 한도(8개)를 벗어나 적용할 수 없어요.')
    result=[]
    for item in items[:8]:
        if not isinstance(item,dict):continue
        t=item.get('type')
        if not isinstance(t,str) or t not in SUPPORTED_EFFECTS and t not in FEATURES.effects:continue
        e={'type':t,'enabled':item.get('enabled',True) is not False}
        if t in FEATURES.effects:e.update(FEATURES.effects[t].normalize(item))
        if t==sdr_grade.TYPE:
            e.update(exposure=round(number(item.get('exposure'),0,-3,3),1),
                     temperature=round(number(item.get('temperature'),0,-100,100)),
                     tint=round(number(item.get('tint'),0,-100,100)),
                     highlights=round(number(item.get('highlights'),0,-100,100)))
        if t==color_curves.TYPE:
            e.update({k:math.floor(number(item.get(k),v[2],v[0],v[1])+.5) for k,v in color_curves.PARAMS.items()})
        if t==mosaic_effect.TYPE:
            e.update({k:math.floor(number(item.get(k),v[2],v[0],v[1])+.5) for k,v in mosaic_effect.PARAMS.items()})
        if t==noise_grain.TYPE:
            e.update({k:math.floor(number(item.get(k),v[2],v[0],v[1])+.5) for k,v in noise_grain.PARAMS.items()})
            if item.get('grainAnimate') is True:e['grainAnimate']=True
        if t==lens_warp.TYPE:
            e.update({k:math.floor(number(item.get(k),v[2],v[0],v[1])+.5) for k,v in lens_warp.PARAMS.items()})
        if t==highlight_glow.TYPE:
            e.update({k:math.floor(number(item.get(k),v[2],v[0],v[1])+.5) for k,v in highlight_glow.PARAMS.items()})
        if t==VIGNETTE:e['vignetteStrength']=math.floor(number(item.get('vignetteStrength'),60,0,100)+.5)
        if t==BINARY_THRESHOLD:
            e.update(binCut=round(number(item.get('binCut'),128,0,255)),
                     binAlpha=item.get('binAlpha') is True,binInvert=item.get('binInvert') is True)
        if t==RGB_ROUTE:
            e.update({k:round(number(item.get(k),i,0,2)) for i,k in enumerate(RGB_ROUTE_PARAMS)})
        if t=='gaussianBlur':
            e.update(x=number(item.get('x'),4,0,24),y=number(item.get('y'),4,0,24))
        if t=='directionalBlur':
            e.update(angle=round(number(item.get('angle'),0,0,179)),length=round(number(item.get('length'),18,0,72)))
        if t=='radialBlur':
            e.update(centerX=round(number(item.get('centerX'),50,0,100)),
                     centerY=round(number(item.get('centerY'),50,0,100)),
                     strength=round(number(item.get('strength'),20,0,55)))
        if t=='spinBlur':
            e.update(centerX=round(number(item.get('centerX'),50,0,100)),
                     centerY=round(number(item.get('centerY'),50,0,100)),
                     spinDegrees=round(number(item.get('spinDegrees'),30,0,90)))
        if t=='posterize':
            e['levels']=round(number(item.get('levels'),5,2,32))
        if t=='sharpen':
            e.update(amount=round(number(item.get('amount'),75,0,200)),
                     radius=round(number(item.get('radius'),1,1,6)),
                     threshold=round(number(item.get('threshold'),4,0,64)))
        if t=='chromaKey':
            key=item.get('keyColor')
            e.update(keyColor=key.lower() if isinstance(key,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',key) else '#00ff00',
                     tolerance=round(number(item.get('tolerance'),28,1,100)),
                     softness=round(number(item.get('softness'),16,0,100)),
                     spill=round(number(item.get('spill'),40,0,100)))
        result.append(e)
    return result

def vignette_active(fx):
    return fx.get('type')==VIGNETTE and fx.get('enabled') is True and fx.get('vignetteStrength',0)>0

VIGNETTE_SCOPE='비네팅은 검증된 단일 SDR RGB8/RGBA8 PNG 정지 클립에서만 지원해요.'

def vignette_eligible(c,a,fps,working_color):
    if (working_color is not None or not isinstance(a,dict) or c.get('kind')!='image' or a.get('type')!='image'
        or any(a.get(k) is not None for k in ('nativeHdr10','colorConversion'))
        or any(c.get(k) for k in ('frei0rStillInvert','frei0rVideoInvert','stabilization','transition',
                                  'speedCurve','frameInterpolation','reverseVideo','reverseAudio','multicamGroup','layerShadow','layerOutline','layerGloss'))
        or c.get('ratePercent',100)!=100 or c.get('freezeAt') is not None):
        return False
    color=a.get('sourceColor',{})
    return (isinstance(color,dict) and color.get('color_transfer') not in ('smpte2084','arib-std-b67','linear')
        and color.get('color_primaries') not in ('bt2020','smpte431','smpte432')
        and c.get('sourceIn',0)==0 and isinstance(a.get('name'),str) and Path(a['name']).suffix.lower()=='.png'
        and color.get('pix_fmt') in (None,'rgb24','rgba'))

def vignette_project_scope(project):
    assets={a['id']:a for a in project['assets']}
    for c in project['clips']:
        if any(vignette_active(f) for f in c.get('effects',[])) and not vignette_eligible(c,assets.get(c.get('assetId')),project['fps'],project.get('stillWorkingColor')):
            raise ValueError(VIGNETTE_SCOPE)

def vignette_cost(c,a,fps,d,cw,ch,one_frame):
    if c.get('kind')!='image':raise ValueError(VIGNETTE_SCOPE)
    # Single actual PNG, explicitly looped at sequence fps. Count actual
    # first-frame path only, otherwise trim-duration + rounding margin.
    frames=1 if one_frame else max(1,math.ceil(d*fps)+2)
    return cw*ch*frames

def vignette_filter(fx):
    # Elliptical, centered in the resized layer; pixel-center normalized
    # squared radius averages X/Y, 0 at center and approaches 1 at corners.
    strength=fx['vignetteStrength']
    if type(strength)is not int or not 0<=strength<=100:raise ValueError('Invalid vignette strength.')
    gain=f'1-{strength}/200*(pow((2*X+1-W)/W,2)+pow((2*Y+1-H)/H,2))'
    return 'geq='+':'.join(f"{k}='floor({k}(X,Y)*({gain})+0.5)'" for k in 'rgb')+":a='alpha(X,Y)':interpolation=nearest"

def binary_threshold_filter(fx):
    # Operate on RGB but compare the rounded BT.709 limited-range luma code.
    # The stock alpha-comparison option classifies the picture, not its matte.
    plane='alpha(X,Y)' if fx['binAlpha'] else 'floor(16.5+219*(.2126*r(X,Y)+.7152*g(X,Y)+.0722*b(X,Y))/255)'
    low,high=(255,0) if fx['binInvert'] else (0,255)
    expression=f'if(lt({plane},{fx["binCut"]}),{low},{high})'
    return 'geq='+':'.join(f"{key}='{expression}'" for key in 'rgb')+":a='alpha(X,Y)':interpolation=nearest"

def rgb_route_active(fx):
    return (fx.get('type')==RGB_ROUTE and fx.get('enabled')
            and any(fx.get(k,i)!=i for i,k in enumerate(RGB_ROUTE_PARAMS)))

def rgb_route_filter(fx):
    return 'colorchannelmixer='+':'.join(f'{out}{src}={int(j==fx[k])}'
        for out,k in zip('rgb',RGB_ROUTE_PARAMS) for j,src in enumerate('rgb')) + ':aa=1'


def sharpen_filter(fx):
    """Four-neighbor unsharp mask in RGB; ignore invisible neighbors and keep alpha."""
    r,threshold,amount=fx['radius'],fx['threshold'],fx['amount']/100
    # Use the original center for taps outside the image. This also matches
    # the RGB/alpha substitution in the preview for a fully transparent tap.
    def expr(k):
        p=f'{k}(X,Y)'
        taps=[]
        for x,y,inside in ((f'X-{r}','Y',f'gte(X,{r})'),
                           (f'X+{r}','Y',f'lt(X+{r},W)'),
                           ('X',f'Y-{r}',f'gte(Y,{r})'),
                           ('X',f'Y+{r}',f'lt(Y+{r},H)')):
            taps.append(f'if({inside},lerp({p},{k}({x},{y}),alpha({x},{y})/255),{p})')
        diff=f'{p}-({"+".join(taps)})/4'
        return f"{k}='st(0,{diff});floor(clip({p}+if(gte(abs(ld(0)),{threshold}),ld(0)*{amount:.2f},0),0,255)+0.5)'"
    return 'geq='+':'.join(expr(k) for k in 'rgb')+":a='alpha(X,Y)':interpolation=nearest"


def chroma_key_filter(fx):
    # Preserve source alpha. Both engines measure maximum RGB channel distance.
    r,g,b=(int(fx['keyColor'][i:i+2],16) for i in (1,3,5))
    kr,kg,kb=(f'abs({c}(X,Y)-{v})' for c,v in zip('rgb',(r,g,b)))
    distance=f'max({kr},max({kg},{kb}))'
    tolerance=fx['tolerance']*255/100
    softness=fx['softness']*255/100
    matte=(f'clip(({distance}-{tolerance:.8f})/{softness:.8f},0,1)' if softness
           else f'gt({distance},{tolerance:.8f})')
    dominant='g' if g>=max(r,b)+32 else 'b' if b>=max(r,g)+32 else None
    planes=[]
    for c in 'rgb':
        px=f'{c}(X,Y)'
        expression=px
        if fx['spill'] and c==dominant:
            o1,o2=(f'{other}(X,Y)' for other in 'rgb' if other!=c)
            expression=f'floor({px}-max({px}-max({o1},{o2}),0)*{fx["spill"]/100:.2f}+0.5)'
        planes.append(f"{c}='{expression}'")
    return 'geq='+':'.join(planes)+f":a='floor(alpha(X,Y)*{matte}+0.5)':interpolation=nearest"


def inspect_project(p):
    missing,issues=[],[]
    for index,a in enumerate(p.get('assets',[])):
        if not isinstance(a,dict) or not cleanid(a.get('id')):
            issues.append({'kind':'media-damaged','name':f'#{index+1}','block':True})
            continue
        try: read_asset(a['id'])
        except FileNotFoundError:
            if not sequences.stand_in(a):missing.append({k:a.get(k) for k in ('id','name','type','width','height','duration','hasAudio')})
        except (OSError,ValueError,KeyError,TypeError):
            issues.append({'kind':'media-damaged','name':slug(a.get('name'),'미디어'),'block':True})
    if p.get('version')!=1 and not (p.get('version')==clip_groups.VERSION and type(p.get(clip_groups.KEY)) is list) and not (p.get('version')==subclips.VERSION and type(p.get(subclips.KEY)) is list):
        issues.append({'kind':'format','name':slug(p.get('name')),'block':True})
    for c in p.get('clips',[]):
        if not isinstance(c,dict):continue
        cid=c.get('id') if cleanid(c.get('id')) else ''
        if c.get('kind')=='text':
            requested=c.get('fontFamily')
            fonts=title_typography.available_fonts()
            if not fonts:
                issues.append({'kind':'font','name':title_typography.DEFAULT_FONT,'clipId':cid,'block':True})
            elif requested and requested not in fonts:
                issues.append({'kind':'font','name':slug(requested),'clipId':cid,'block':False})
        if c.get('lutId'):
            lid=cleanid(c.get('lutId'))
            f=DATA/'luts'/(lid+'.cube') if lid else None
            if not f or not f.is_file() or f.is_symlink():
                issues.append({'kind':'lut','name':slug(c.get('lutName'),'LUT'),'clipId':cid,'block':False})
        for _, label in effect_findings(c,include_labels=True):
            issues.append({'kind':'effect','name':slug(label,'효과'),'clipId':cid,'block':False})
    return {'missing':missing,'issues':issues[:500]}

def relink_copy(q):
    if not isinstance(q,dict) or not isinstance(q.get('mapping'),dict):raise ValueError('누락 미디어의 대체 파일을 모두 선택하세요.')
    p=project_for_relink(q.get('id'))
    if p.get('version')==clip_groups.VERSION:raise ValueError(clip_groups.UNSUPPORTED)
    if p.get('version')==subclips.VERSION:raise ValueError(subclips.UNSUPPORTED)
    report=inspect_project(p)
    if any(x['block'] for x in report['issues']) or (report['issues'] and q.get('allowOmissions') is not True):
        raise ValueError('열기 전 검수에서 빠진 항목을 확인하세요.')
    missing={a['id']:a for a in report['missing']}
    mapping=q['mapping']
    if not missing or set(mapping)!=set(missing) or not all(cleanid(v) for v in mapping.values()):
        raise ValueError('누락 미디어의 대체 파일을 모두 선택하세요.')
    if any(c.get('assetId') in mapping and frei0r_video.strict_source_digest(c) is not None for c in p['clips']):
        raise ValueError(frei0r_video.TIMELINE_LIMIT)
    audio_copy_provenance.reject_relink(p['assets'],mapping)
    # Saved metadata may be incomplete; use the canonical available records
    # to protect the source endpoint of any registered derived copy as well.
    for a in p['assets']:
        if a['id'] in mapping:
            receipt=read_relink_asset_metadata(a['id'])
            if receipt is not None:audio_copy_provenance.reject_relink([receipt],mapping)
        elif not sequences.is_derived(a['id']):
            real,_=read_asset(a['id'])
            audio_copy_provenance.reject_relink([real],mapping)
    for aid,replacement in mapping.items():
        old=missing[aid]
        new,_=read_asset(replacement)
        # Do not use a derived copy as a generic relink replacement: its
        # original reference may be the very missing ID being replaced.
        audio_copy_provenance.reject_move([new])
        if new['type']!=old['type'] or (new['width'],new['height'],new['hasAudio'])!=(old['width'],old['height'],old['hasAudio']):
            raise ValueError('대체 파일의 미디어 유형·크기·오디오 구성이 원본과 달라요.')
        if old['type'] in ('video','audio'):
            fps=int(number(p.get('fps'),30,24,60))
            needed=max((clip_retime.source_end(c,fps) for c in p['clips'] if c.get('assetId')==aid),default=0)
            if (abs(new['duration']-old['duration'])>0.49/fps
                or math.floor(new['duration']*fps+1e-6)<math.floor(needed*fps+.5+1e-8)):
                raise ValueError('대체 파일의 길이가 원본과 달라요.')
    for a in p['assets']:
        if a['id'] in mapping:a['id']=mapping[a['id']]
    for c in p['clips']:
        if c.get('assetId') in mapping:c['assetId']=mapping[c['assetId']]
        group=c.get('multicamGroup')
        if isinstance(group,dict) and isinstance(group.get('angles'),list):
            for angle in group['angles']:
                ref=angle.get('assetId') if isinstance(angle,dict) else None
                if cleanid(ref) and ref in mapping:angle['assetId']=mapping[ref]
        selection=c.get('regionDocument')
        if isinstance(selection,dict) and cleanid(selection.get('originalId')) and selection['originalId'] in mapping:
            selection['originalId']=mapping[selection['originalId']]
        source=c.get('linkedSource')
        if isinstance(source,dict):
            val=source.get('originalId')
            if cleanid(val) and val in mapping:source['originalId']=mapping[val]
        stamp=c.get('stampDocument')
        if isinstance(stamp,dict):
            for key in clone_stamp.REFERENCES:
                val=stamp.get(key)
                if cleanid(val) and val in mapping:stamp[key]=mapping[val]
    bin_=p.get('mediaBin')
    if isinstance(bin_,dict) and isinstance(bin_.get('assignments'),dict):
        assignments=bin_['assignments']
        for aid,replacement in mapping.items():
            if aid!=replacement and aid in assignments:
                assignments.setdefault(replacement,assignments.pop(aid))
    FEATURES.apply_remap(p,mapping)
    p['id']=uuid.uuid4().hex
    return validate(p)

def asset_public(a):
    public={k:v for k,v in a.items() if k not in ('filename','previewFilename')}
    if 'sourceTechnical' in public:
        import source_technical
        value=source_technical.validated(public.pop('sourceTechnical'))
        if value is not None:public['sourceTechnical']=value
    p=proxy_path(a['id'])
    if a.get('type')=='video' and p.is_file() and not p.is_symlink():
        public['proxyUrl']='/proxy/'+a['id']
    return public

def _proxy_source(id_):
    a,_=read_asset(id_)
    if a.get('type')!='video':raise ValueError('영상만 프록시를 만들 수 있어요.')


def _proxy_available(id_):
    p=proxy_path(id_)
    return p.is_file() and not p.is_symlink()


def _batch_proxy_state(batch_id):
    rows=PROXY_BATCHES.get(batch_id)
    if rows is None:raise ValueError('프록시 일괄 작업을 찾지 못했어요.')
    items=[{k:row[k] for k in ('assetId','state','proxyUrl','error') if k in row} for row in rows]
    return {'id':batch_id,'state':'running' if any(item['state'] in ('queued','running') for item in items) else 'complete',
            'items':items}


def _schedule_proxy(row):
    # Submit one draining future, not one future per item. Cancelled items
    # are removed from this bounded deque, so repeated cancellation does
    # not leave tombstones in a ThreadPoolExecutor's hidden FIFO.
    global PROXY_DRAINING
    id_=row['assetId']
    PROXY_TASKS[id_]=row
    PROXY_PENDING.append(row)
    PROXY_FAILURES.pop(id_,None)
    if PROXY_DRAINING:return
    PROXY_DRAINING=True
    try:
        PROXY_POOL.submit(_drain_proxies)
    except RuntimeError:
        PROXY_DRAINING=False
        PROXY_PENDING.remove(row)
        PROXY_TASKS.pop(id_,None)
        row.update(state='failed',error='프록시 생성에 실패했어요.')


def _drain_proxies():
    from proxy_queue_state import pop_queued_proxy
    global PROXY_DRAINING
    while True:
        with LOCK:
            row=pop_queued_proxy(PROXY_PENDING,PROXY_TASKS)
            if row is None:
                PROXY_DRAINING=False
                return
        render_proxy(row['assetId'],row)


def standard_proxy_codec_args(threads=2):
    return ['-map','0:v:0','-map','0:a:0?','-vf',
            "scale=w='min(iw,960)':h='min(ih,540)':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=bilinear",
            '-c:v','libx264','-threads',str(threads),'-preset','ultrafast','-crf','24','-pix_fmt','yuv420p']


def render_proxy(id_,row):
    with LOCK:
        if PROXY_TASKS.get(id_) is not row or row['state']!='queued':return
        row['state']='running'
    tmp=None
    outcome={'state':'failed','error':'프록시 생성에 실패했어요.'}
    try:
        a,source=read_asset(id_)
        p=proxy_path(id_)
        tmp=p.with_name('.'+id_+'.'+uuid.uuid4().hex+'.mp4')
        native_webm=source.suffix.lower()=='.webm' and a.get('nativeWebmClock') is True
        exact_long=long_proxy_clock.candidate(a,source)
        old=long_proxy_clock.inspect(source,FFPROBE,file_input) if exact_long else None
        args=[FFMPEG,'-v','error','-nostdin','-y',*(['-copyts'] if native_webm or exact_long else []),
              *file_input(source.suffix.lower()),*(['-enable_drefs','0','-use_absolute_path','0'] if exact_long else []),'-i',str(source),
              *standard_proxy_codec_args(),*(long_proxy_clock.mux_args(old) if exact_long else
              [*(webm_clock.timing_args() if native_webm else ['-fps_mode','passthrough']),'-c:a','aac','-b:a','128k']),
              '-movflags','+faststart',str(tmp)]
        result=subprocess.run(args,capture_output=True,timeout=900)
        if (result.returncode or not tmp.is_file() or tmp.stat().st_size<1000 or
                native_webm and not webm_clock.verify_video_preview(source,tmp,FFPROBE,file_input)):
            raise ValueError('프록시 생성에 실패했어요.')
        if exact_long and long_proxy_clock.inspect(tmp,FFPROBE,file_input)!=old:
            raise ValueError(long_proxy_clock.ERROR)
        # Both native and MCP writers keep the first completed regular proxy.
        # A competing job never replaces an already published output.
        try:os.link(tmp,p,follow_symlinks=False)
        except FileExistsError:
            if not _proxy_available(id_):raise
        outcome={'state':'complete','proxyUrl':'/proxy/'+id_}
    except Exception as exc:
        if str(exc)==long_proxy_clock.ERROR:outcome['error']=long_proxy_clock.ERROR
        # Keep the single drain worker alive even if a local media entry was damaged.
        pass
    finally:
        if tmp:
            with contextlib.suppress(OSError):tmp.unlink()
        with LOCK:
            if PROXY_TASKS.get(id_) is row:
                PROXY_TASKS.pop(id_,None)
                row.update(outcome)
                if outcome['state']=='failed':
                    PROXY_FAILURES[id_]=outcome
                    if len(PROXY_FAILURES)>64:PROXY_FAILURES.pop(next(iter(PROXY_FAILURES)))


def make_hardware_proxy(payload):
    global HARDWARE_PROXY_ACTIVE
    import hardware_proxy
    if type(payload) is not dict or set(payload)!={'assetId','mode'} or payload['mode']!='h264Hardware':
        raise ValueError(hardware_proxy.FAILED)
    if sys.platform!='darwin':raise ValueError(hardware_proxy.FAILED)
    id_=payload['assetId'];asset,source=read_asset(id_)
    with LOCK:
        if HARDWARE_PROXY_ACTIVE or PROXY_TASKS:raise ValueError('다른 프록시 생성이 끝난 뒤 다시 시도하세요.')
        HARDWARE_PROXY_ACTIVE=True
    try:
        # Separate opt-in hardware job; ordinary proxies / MCP never call it.
        report,reused=hardware_proxy.generate(MEDIA,asset,source,FFMPEG,FFPROBE,
                                    private_mp4_input('.mp4'),hardware_proxy.encoder_inventory(FFMPEG))
        key=report['cacheKey']
        return {'state':'complete','hardwareProxyUrl':'/hardware-proxy/'+id_+'/'+key,
                'encoder':report['encoder'],'hardwareOnly':True,'sourceSha256':report['sourceSha256'],
                'outputSha256':report['outputSha256'],'cacheReused':reused}
    finally:
        with LOCK:HARDWARE_PROXY_ACTIVE=False


def get_proxy(id_):
    _proxy_source(id_)
    with LOCK:
        if _proxy_available(id_):return {'state':'complete','proxyUrl':'/proxy/'+id_}
        # Keep legacy one-asset callers polling queued work as 'running'.
        if id_ in PROXY_TASKS:return {'state':'running'}
        return PROXY_FAILURES.get(id_,{'state':'absent'}).copy()


def queue_proxy(id_):
    _proxy_source(id_)
    with LOCK:
        if HARDWARE_PROXY_ACTIVE:raise ValueError("하드웨어 프록시 생성이 끝난 뒤 다시 시도하세요.")
        if _proxy_available(id_):return {'state':'complete','proxyUrl':'/proxy/'+id_}
        if id_ in PROXY_TASKS:return {'state':'running'}
        if len(PROXY_TASKS)>=2:raise ValueError('다른 프록시 생성이 끝난 뒤 다시 시도하세요.')
        row={'assetId':id_,'state':'queued'}
        _schedule_proxy(row)
        return {'state':'running'} if row['state']=='queued' else {'state':row['state'],'error':row['error']}


def queue_proxy_batch(payload):
    if type(payload) is not dict or set(payload)!={'assetIds'}:
        raise ValueError('프록시 일괄 작업은 영상 미디어 ID 목록을 받아요.')
    ids=payload['assetIds']
    if (type(ids) is not list or not 1<=len(ids)<=PROXY_BATCH_LIMIT
        or any(not cleanid(i) for i in ids) or len(set(ids))!=len(ids)):
        raise ValueError('일괄 프록시는 중복 없이 영상 1개에서 6개까지 선택하세요.')
    for id_ in ids:_proxy_source(id_)
    with LOCK:
        if HARDWARE_PROXY_ACTIVE:raise ValueError("하드웨어 프록시 생성이 끝난 뒤 다시 시도하세요.")
        have={id_ for id_ in ids if _proxy_available(id_)}
        needed=[id_ for id_ in ids if id_ not in have]
        if any(id_ in PROXY_TASKS for id_ in needed):
            raise ValueError('선택한 영상에 이미 대기 중이거나 생성 중인 프록시가 있어요.')
        if len(PROXY_TASKS)+len(needed)>PROXY_QUEUE_LIMIT:
            raise ValueError('프록시 대기열이 가득 찼어요. 작업이 끝나거나 대기를 취소한 뒤 다시 시도하세요.')
        if len(PROXY_BATCHES)>=PROXY_HISTORY_LIMIT:
            old=next((key for key,rows in PROXY_BATCHES.items()
                      if all(row['state'] not in ('queued','running') for row in rows)),None)
            if old is None:raise ValueError('프록시 대기열이 가득 찼어요. 작업이 끝나거나 대기를 취소한 뒤 다시 시도하세요.')
            PROXY_BATCHES.pop(old)
        id_=uuid.uuid4().hex
        rows=[{'assetId':x,'state':'complete','proxyUrl':'/proxy/'+x} if x in have else {'assetId':x,'state':'queued'} for x in ids]
        PROXY_BATCHES[id_]=rows
        for row in rows:
            if row['state']=='queued':_schedule_proxy(row)
        return _batch_proxy_state(id_)


def proxy_batch(batch_id):
    if not isinstance(batch_id,str) or not re.fullmatch('[a-f0-9]{32}',batch_id):
        raise ValueError('프록시 일괄 작업을 찾지 못했어요.')
    with LOCK:return _batch_proxy_state(batch_id)


def cancel_proxy_batch(payload):
    if type(payload) is not dict or set(payload) not in ({'id'},{'id','assetId'}):
        raise ValueError('프록시 일괄 작업을 찾지 못했어요.')
    batch_id=payload['id']
    if not isinstance(batch_id,str) or not re.fullmatch('[a-f0-9]{32}',batch_id):
        raise ValueError('프록시 일괄 작업을 찾지 못했어요.')
    with LOCK:
        _batch_proxy_state(batch_id)
        rows=PROXY_BATCHES[batch_id]
        requested=payload.get('assetId')
        if 'assetId' in payload and (not cleanid(requested) or not any(row['assetId']==requested for row in rows)):
            raise ValueError('이 일괄 작업에서 취소할 영상을 찾지 못했어요.')
        from proxy_queue_state import cancel_queued_proxies
        cancel_queued_proxies(rows,PROXY_PENDING,PROXY_TASKS,requested)
        return _batch_proxy_state(batch_id)

def file_input(ext):
    if ext in IMG_EXT:return ['-protocol_whitelist','file','-f','image2','-pattern_type','none']
    return ['-protocol_whitelist','file','-f',PROBE_FMT[ext]]

def private_mp4_input(ext):
    if ext!='.mp4':raise ValueError('Private MP4 staging required')
    return file_input(ext)+['-enable_drefs','0','-use_absolute_path','0']


def exchange_project(raw, *, linked_xml=False,preserve_ndf_origin=False):
    if isinstance(raw,dict) and isinstance(raw.get('assets'),list):audio_copy_provenance.reject_move(raw['assets'])
    project=validate(raw)
    if project.get('aafTimecode') and not preserve_ndf_origin:
        raise ValueError(exchange.ORIGIN_EXPORT_OTHER_ERROR)
    audio_copy_provenance.reject_move(project['assets'])
    FEATURES.require_plain(project,'교환 파일')
    if any(c.get('frei0rStillInvert') for c in project['clips']):raise ValueError(frei0r_local.STILL_TIMELINE)
    if any(c.get('frei0rVideoInvert') or c.get('frei0rSeatbeltSourceSha256') for c in project['clips']):raise ValueError(frei0r_video.TIMELINE_LIMIT)
    if any(c.get('multicamGroup') for c in project['clips']):
        raise ValueError('편집 가능한 멀티캠 앵글 묶음은 교환 파일로 보낼 수 없어요. 컷 스튜디오 프로젝트로 저장하세요.')
    if any(c.get('linkedSource') for c in project['clips']):
        raise ValueError('편집 가능한 연결 이미지의 원본 참조는 교환 파일로 보낼 수 없어요.')
    if any(c.get('stampDocument') for c in project['clips']):
        raise ValueError('편집 가능한 복제 스탬프는 교환 파일로 보낼 수 없어요. 컷 스튜디오 프로젝트로 저장하세요.')
    if any(c.get('layerGloss') for c in project['clips']):raise ValueError(layer_shadow.GLOSS_EXCHANGE)
    if any(c.get('layerOutline') for c in project['clips']):raise ValueError(layer_shadow.OUTLINE_EXCHANGE)
    if any(c.get('layerShadow') for c in project['clips']):raise ValueError(layer_shadow.EXCHANGE)
    if adjustment_layers.active_all(project):raise ValueError(adjustment_layers.EXCHANGE)
    if any(c.get('stabilization') for c in project['clips']):raise ValueError(stabilization.INTERCHANGE)
    if any(c.get('trackMatte') for c in project['clips']):raise ValueError(track_matte.EXCHANGE)
    if any(c.get('maskCompound') for c in project['clips']):
        raise ValueError(mask_compound.INTERCHANGE)
    if any(c['maskShape']=='polygon' and c.get('maskKeys') for c in project['clips']):
        raise ValueError('다각형 마스크 추적은 편집 교환 파일에 보존할 수 없어요.')
    if any(c.get('maskSimilarity') for c in project['clips']):
        raise ValueError('회전·크기 마스크 추적은 편집 교환 파일에 보존할 수 없어요.')
    if any(c.get('maskFrameEdits') for c in project['clips']):
        raise ValueError('프레임별 마스크 보정은 교환 형식에서 보존할 수 없어요.')
    if any(mosaic_effect.active(fx) for c in project['clips'] for fx in c.get('effects',[])):
        raise ValueError('모자이크는 교환 형식으로 보존할 수 없어요. MP4 또는 다른 합성 출력 형식을 사용하세요.')
    if any(highlight_glow.active(fx) for c in project['clips'] for fx in c.get('effects',[])):
        raise ValueError(highlight_glow.INTERCHANGE)
    if any(lens_warp.active(fx) for c in project['clips'] for fx in c.get('effects',[])):
        raise ValueError(lens_warp.INTERCHANGE)
    if any(noise_grain.active(fx) for c in project['clips'] for fx in c.get('effects',[])):
        raise ValueError(noise_grain.INTERCHANGE)
    if any(photo_filters.active(fx) for c in project['clips'] for fx in c.get('effects',[])):
        raise ValueError(photo_filters.INTERCHANGE)
    if any(color_curves.active(fx) for c in project['clips'] for fx in c.get('effects',[])):
        raise ValueError(color_curves.INTERCHANGE)
    if any(c.get('blendMode') for c in project['clips']):
        raise ValueError('혼합 모드를 교환 형식으로 보존할 수 없어요. 영상 또는 컷 스튜디오 프로젝트를 사용하세요.')
    if any(c.get('speedCurve') or c.get('reverseVideo') or c.get('ratePercent') or c.get('freezeAt') is not None for c in project['clips']):
        raise ValueError('속도·정지 프레임을 교환 형식으로 보존할 수 없어요. 영상 또는 컷 스튜디오 프로젝트를 사용하세요.')
    if not linked_xml and any(c.get('audioDetached') or c.get('audioFromVideo') for c in project['clips']):
        raise ValueError('분리 오디오는 이 교환 형식으로 보존할 수 없어요. MP4 또는 컷 스튜디오 프로젝트를 사용하세요.')
    return project

def run_exchange_export(kind,raw):
    if kind=='otio' and isinstance(raw,dict) and 'aafTimecode' in raw and 'aafReferenceBinding' in raw:
        # Native validation can discard a binding whose original asset is
        # no longer registered. Refuse the nonzero-origin handoff before it
        # can silently drop the authored identity during that normalization.
        raise ValueError(otio_export.BINDING)
    if kind in ('fcpxml-origin','fcpxml-origin-with-wav') and isinstance(raw,dict) and 'aafTimecode' in raw and 'aafReferenceBinding' in raw:
        # Validation may discard an AAF binding whose original asset is
        # unavailable. Refuse the new origin-preserving route before it
        # silently loses that identity; ordinary zero-clock routes unchanged.
        raise ValueError(fcpxml_export.ORIGIN_BINDING)
    project=exchange_project(raw,linked_xml=kind=='xml-linked',preserve_ndf_origin=kind in ('xml','xml-linked','fcpxml-origin','fcpxml-origin-with-wav','otio'))
    if kind in ('fcpxml','fcpxml-with-wav','fcpxml-origin','fcpxml-origin-with-wav'):
        deadline=time.monotonic()+15
        return fcpxml_export.export_fcpxml(project,read_asset,lambda path:inspect_fcpxml_asset(path,deadline),include_wav=kind in ('fcpxml-with-wav','fcpxml-origin-with-wav'),
            preserve_ndf_origin=kind in ('fcpxml-origin','fcpxml-origin-with-wav'))
    if kind=='otio':
        deadline=time.monotonic()+15
        return otio_export.export_otio(project,read_asset,lambda path:inspect_fcpxml_asset(path,deadline))
    if kind=='edl':return edl.export_edl(project,read_asset,df_source=edl_df_source_verifier())
    if kind=='xml-linked':
        clips={c['id']:c for c in project['clips']}
        assets={c['assetId'] for c in project['clips'] if c.get('audioFromVideo')}
        if not assets or any((c.get('audioFromVideo') and not exchange.verified_pair(clips.get(c.get('avPeerId')),c))
            or (c.get('audioDetached') and not c.get('avPeerId')) for c in project['clips']):
            raise ValueError(exchange.LINKED_AUDIO_ERROR)
        verify=linked_xml_source_verifier()
        channels={aid:verify(aid,project['fps']) for aid in assets}
        return exchange.export_xml(project,read_asset,channels)
    if kind=='xml':return exchange.export_xml(project,read_asset)
    raise ValueError(exchange_preflight.BAD_REQUEST)


def inspect_fcpxml_asset(path, deadline):
    remaining=deadline-time.monotonic()
    if remaining<=0:raise ValueError('FCPXML 원본 확인 시간이 초과됐어요. 영상 수를 줄여주세요.')
    result=subprocess.run([FFPROBE,'-v','error',*file_input(path.suffix.lower()),'-show_streams',
                           '-show_format','-of','json',str(path)],capture_output=True,timeout=min(remaining,8))
    if result.returncode or len(result.stdout)>1024**2:raise ValueError('FCPXML에 필요한 원본 영상 정보를 확인할 수 없어요.')
    return json.loads(result.stdout)

def edl_df_source_verifier():
    from fractions import Fraction
    from multicam_timecode import contiguous_frames
    deadline=time.monotonic()+15
    def verify(asset,path):
        ext=path.suffix.lower()
        remaining=deadline-time.monotonic()
        if (remaining<=0 or asset.get('hasAudio') or ext not in ('.mp4','.m4v','.mov')
                or not 0<asset.get('duration',0)<=180):
            raise ValueError(edl.DF_PROOF)
        try:
            result=subprocess.run([FFPROBE,'-v','error',*file_input(ext),'-enable_drefs','0','-use_absolute_path','0',
               '-read_intervals','%+#5401','-show_streams','-show_packets','-show_entries',
               'stream=codec_type,codec_name,disposition,pix_fmt,field_order,height,width,start_pts,avg_frame_rate,r_frame_rate,time_base,duration_ts,nb_frames:stream_disposition=attached_pic:stream_side_data=rotation:packet=pts,duration',
               '-of','json',str(path)],capture_output=True,check=True,timeout=min(8,remaining))
            if result.stderr or len(result.stdout)>2*1024**2:raise ValueError(edl.DF_PROOF)
            info=json.loads(result.stdout)
            if len(info['streams'])!=1:raise ValueError(edl.DF_PROOF)
            s=info['streams'][0]
            count=contiguous_frames(info,30)
            if (not count or count!=int(s.get('nb_frames',0)) or Fraction(s['duration_ts'])*Fraction(s['time_base'])!=Fraction(count,30)
                or s['codec_type']!='video' or s['codec_name']!='h264' or s['pix_fmt']!='yuv420p' or
                s['field_order']!='progressive' or s.get('disposition',{}).get('attached_pic') or s.get('side_data_list')):
                raise ValueError(edl.DF_PROOF)
            return count
        except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError,ZeroDivisionError) as exc:
            raise ValueError(edl.DF_PROOF) from exc
    return verify


def linked_xml_source_verifier():
    from fractions import Fraction
    deadline=time.monotonic()+15
    checked={}
    def verify(aid,fps):
        if (aid,fps) in checked:return checked[(aid,fps)]
        _,source=read_asset(aid)
        if source.suffix.lower() not in ('.mp4','.mov'):
            raise ValueError(exchange.LINKED_AUDIO_ERROR)
        try:
            streams=inspect_fcpxml_asset(source,deadline)['streams']
            video=[s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')]
            audio=[s for s in streams if s.get('codec_type')=='audio']
            if (len(video)!=1 or len(audio)!=1 or audio[0].get('channels') not in (1,2)
                or str(audio[0].get('sample_rate'))!='48000'
                or any(Fraction(video[0].get(key,'0'))!=fps for key in ('avg_frame_rate','r_frame_rate'))
                or any(abs(float(stream.get('start_time','0')))>1e-6 for stream in (video[0],audio[0]))):
                raise ValueError(exchange.LINKED_AUDIO_ERROR)
        except (ValueError,TypeError,ZeroDivisionError,KeyError,subprocess.TimeoutExpired) as exc:
            raise ValueError(exchange.LINKED_AUDIO_ERROR) from exc
        checked[(aid,fps)]=audio[0]['channels']
        return checked[(aid,fps)]
    return verify


def browser_aac(stream):
    return stream.get('codec_name')=='aac' and stream.get('profile')=='LC' and stream.get('channels') in (1,2)


def store_media(source,id_,name,*,media_dir=None,source_ext=None,preview_timeout=600,color_conversion=None,private_mp4_import=False,private_png_import=False,private_wav_import=False,private_sequence_import=False):
    media_dir=MEDIA if media_dir is None else media_dir
    ext=source_ext or Path(name).suffix.lower()
    private_count=sum((private_mp4_import,private_png_import,private_wav_import))
    if (private_count>1
        or private_count and media_dir==MEDIA
        or private_mp4_import and ext!='.mp4'
        or private_png_import and ext!='.png'
        or private_wav_import and ext!='.wav'):
        raise ValueError('Private media staging required')
    if private_sequence_import:
        if media_dir==MEDIA or ext!='.mov' or any((private_mp4_import,private_png_import,private_wav_import)):
            raise ValueError('Private generated MOV staging required')
        def registration_input(extension):
            if extension!='.mov':raise ValueError('Private generated MOV staging required')
            return file_input(extension)+['-enable_drefs','0','-use_absolute_path','0']
    else:
        registration_input=private_mp4_input if private_mp4_import else file_input
    input_args=registration_input(ext)
    result=subprocess.run([FFPROBE,'-v','error',*input_args,'-show_streams','-show_format','-of','json',str(source)],capture_output=True,timeout=30)
    if result.returncode: raise ValueError('이 파일을 영상·이미지·오디오로 읽을 수 없어요.')
    d=json.loads(result.stdout); streams=d.get('streams',[])
    videos=[s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')]
    primary_audio=next((s for s in streams if s.get('codec_type')=='audio'),None)
    audio=primary_audio is not None
    if private_sequence_import and (len(streams)!=1 or len(videos)!=1 or
            videos[0].get('codec_name')!='qtrle' or videos[0].get('pix_fmt')!='rgb24'):
        raise ValueError('Private generated QTRLE MOV required')
    if not videos and not audio: raise ValueError('지원하는 이미지·영상·오디오 트랙이 없어요.')
    v=videos[0] if videos else {}
    kind='image' if videos and ext in IMG_EXT else 'video' if videos else 'audio'
    duration=max([number(s.get('duration'),0,0,10**7) for s in streams]+[number(d.get('format',{}).get('duration'),0,0,10**7)])
    if kind!='image' and duration<=0: raise ValueError('길이를 읽을 수 없는 미디어예요.')
    width=int(number(v.get('width'),0,0,32768)); height=int(number(v.get('height'),0,0,32768))
    for side in v.get('side_data_list',[]):
        if abs(int(number(side.get('rotation'),0,-360,360))) % 180 == 90:
            width,height=height,width; break
    if videos and (not width or not height or width*height>45_000_000): raise ValueError('지원 범위를 넘는 이미지·영상 해상도예요.')
    if videos and any(hdr_color.hdr_flag(stream) for stream in videos):
        raise ValueError('HDR은 일반 가져오기를 지원하지 않아요. 지원되는 PQ 또는 HLG 영상은 해당 SDR 사본 가져오기를 사용하세요.')
    filename=id_+ext
    target=media_dir/filename
    shutil.copyfile(source,target)
    asset={'id':id_,'name':slug(name),'type':kind,'duration':round(duration,6) if kind!='image' else 5.0,
           'width':width,'height':height,'hasAudio':audio,'url':'/media/'+quote(id_),'filename':filename}
    clock_shape=kind=='video' and webm_clock.eligible(d,ext)
    native_audio=(clock_shape or kind=='audio' and webm_clock.eligible_audio(d,ext)) and audio and webm_clock.audio_starts_at_zero(target,FFPROBE,input_args)
    native_webm=clock_shape and (not audio or native_audio)
    if kind=='audio' and native_audio:asset['nativeWebmAudioClock']=True
    native_wav_samples=native_wav_clock.sample_count(d,ext)
    if native_wav_samples is not None:asset['nativeWavSamples']=native_wav_samples
    if native_aac_clock.eligible(d,ext):
        native_aac_samples=native_aac_clock.verify(target,d,FFPROBE,input_args)
        if native_aac_samples is not None:asset['nativeAacSamples']=native_aac_samples
    if kind=='video':
        if native_webm:asset['nativeWebmClock']=True
        if vfr_predecessor.integer_seek_candidate(d,ext):asset['integerVfrSeek']=True
        if source_df.original_mov_candidate(ext,d):asset['originalClockPreview']=True
        reverse_info=clip_retime.reverse_source_info(v,ext,not audio or browser_aac(primary_audio))
        if reverse_info:
            asset['reverseSource']=reverse_info
            if len(videos)==1 and sum(s.get('codec_type')=='audio' for s in streams)==1:
                samples=clip_retime.reverse_audio_proof(target,primary_audio,reverse_info,FFPROBE,registration_input)
                if samples:asset['reverseAudioSamples']=samples
        eligible_rgb=rgb_video_adjustment.proof(target,v,asset,reverse_info,len(videos),FFPROBE,registration_input)
        if eligible_rgb:asset['rgbVideoSource']=eligible_rgb
    if pcm:=aaf_export.pcm_metadata(d,kind,ext):
        asset['aafPcmSource']=pcm
        if primary_audio.get('channels')==1:asset['aafMonoSource']=True
    if stereo_pcm:=aaf_export.stereo_pcm_metadata(d,kind,ext):
        asset['aafStereoSource']=True
        asset['aafStereoPcmSource']=stereo_pcm
    if eqpcm:=apple_eq_local.registration_proof(d,kind,ext):asset['appleEqPcmSource']=eqpcm
    metadata=source_metadata.from_probe(d,v,ext)
    if metadata:asset['sourceMetadata']=metadata
    if kind=='video' and not color_conversion:
        import source_technical
        asset['sourceTechnical']=source_technical.from_probe(d,v,ext)
    if videos and (color:=hdr_color.tags(v)):
        asset['sourceColor']=color
    if color_conversion:
        asset['colorConversion']=color_conversion
    preview=None
    if kind=='image' and ext in {'.tiff','.tif','.bmp'}:
        preview=f'{id_}-preview.png'; output_args=['-frames:v','1','-threads','1','-update','1']
    elif kind=='video' and (ext not in {'.mp4','.m4v'} or v.get('codec_name')!='h264'
                            or v.get('pix_fmt') not in {'yuv420p','yuvj420p'}
                            or (audio and not browser_aac(primary_audio))):
        preview=f'{id_}-preview.mp4'
        timing_args=webm_clock.timing_args() if native_webm else source_metadata.browser_preview_timing(d.get('format',{}),v,ext)
        output_args=browser_video_preview_args(v,primary_audio,width,height,timing_args)
    elif kind=='audio' and (ext not in {'.wav','.mp3','.m4a'}
                            or ext=='.wav' and primary_audio.get('codec_name') not in {'pcm_s16le','pcm_s24le','pcm_s32le','pcm_f32le','pcm_u8'}
                            or ext=='.mp3' and primary_audio.get('codec_name')!='mp3'
                            or ext=='.m4a' and not browser_aac(primary_audio)):
        preview=f'{id_}-preview.m4a'
        output_args=['-map',f"0:{primary_audio['index']}",'-vn','-c:a','aac','-profile:a','aac_low','-ac','2','-b:a','160k','-movflags','+faststart']
    if preview:
        if private_mp4_import or private_png_import or private_wav_import:raise ValueError('Private registration cannot create a preview derivative')
        temp_target=media_dir/preview
        try:
            rc=subprocess.run([FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-y',*(['-copyts'] if native_webm else []),*input_args,'-i',str(target),*output_args,str(temp_target)],capture_output=True,timeout=preview_timeout)
            if (rc.returncode or not temp_target.is_file() or temp_target.stat().st_size<128 or
                    native_webm and not webm_clock.verify_video_preview(target,temp_target,FFPROBE,registration_input)):
                raise ValueError('브라우저에서 재생할 미리보기로 변환하지 못했어요.')
        except (subprocess.TimeoutExpired, OSError, ValueError) as exc:
            temp_target.unlink(missing_ok=True)
            target.unlink(missing_ok=True)
            raise ValueError('브라우저에서 재생할 미리보기로 변환하지 못했어요.') from exc
        asset['previewFilename']=preview
        asset['previewUrl']='/preview/'+id_
    write_json(media_dir/(id_+'.json'),asset)
    if private_mp4_import or private_png_import or private_wav_import or private_sequence_import:
        return {k:v for k,v in asset.items() if k not in ("filename","previewFilename")}
    return asset_public(asset)

def browser_video_preview_args(video, audio, width, height, timing_args, *, threads=4):
    """Native H.264/AAC browser derivative command (not the proxy command)."""
    output_args=['-map',f"0:{video['index']}"]
    if audio:output_args+=['-map',f"0:{audio['index']}"]
    return output_args + ['-vf','scale=1280:1280:force_original_aspect_ratio=decrease:force_divisible_by=2'
                     if max(width,height)>1280 else 'scale=max(2\\,trunc(iw/2)*2):max(2\\,trunc(ih/2)*2)',
                    *timing_args,
                    '-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-threads',str(threads),
                    '-c:a','aac','-profile:a','aac_low','-ac','2','-movflags','+faststart']


def validate(d, *, isolated_assets=None, allow_clip_groups=False, allow_subclips=False):
    from mask_extent_workbench import reject_ordinary
    reject_ordinary(d)
    if isinstance(d,dict) and d.get('schema')==fractional_project.FORM:
        raise ValueError('분수 프레임 속도의 실험 프로젝트는 별도 작업실에서만 열 수 있어요.')
    nested_project_store.reject(d)
    subclip_version=isinstance(d,dict) and type(d.get('version')) is int and d['version']==subclips.VERSION
    if subclip_version:
        if not allow_subclips or isolated_assets is not None:raise ValueError(subclips.UNSUPPORTED)
        subclips.raw_scope(d)
    elif isinstance(d,dict) and subclips.KEY in d:raise ValueError(subclips.UNSUPPORTED)
    group_version=isinstance(d,dict) and type(d.get('version')) is int and d['version']==clip_groups.VERSION
    if group_version:
        if not allow_clip_groups:raise ValueError(clip_groups.UNSUPPORTED)
        if type(d.get(clip_groups.KEY)) is not list:raise ValueError(clip_groups.INVALID)
        clip_groups.raw_scope(d)
    elif not subclip_version and (not isinstance(d,dict) or d.get('version')!=1 or clip_groups.KEY in d):
        raise ValueError('컷 스튜디오 1번 포맷만 열 수 있어요.')
    frame=(round(number(d.get('width'),1920,320,3840)),round(number(d.get('height'),1080,320,3840)))
    if frame not in {(2560,1440),(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}:
        raise ValueError('이 프로젝트의 출력 해상도는 지원하지 않아요.')
    fps=round(number(d.get('fps'),30,24,60))
    if fps not in (24,25,30,50,60): raise ValueError('유효하지 않은 프레임 속도예요.')
    tracks={}
    raw_tracks=d.get('tracks')
    if not isinstance(raw_tracks,list) or not 1<=len(raw_tracks)<=MAX_TRACKS:raise ValueError('트랙은 1~16개까지 사용할 수 있어요.')
    for t in raw_tracks:
        if not isinstance(t,dict) or not cleanid(t.get('id')) or t['id'] in tracks or t.get('type') not in ('visual','audio'):
            raise ValueError('트랙 목록이 올바르지 않아요.')
        tracks[t['id']]={'id':t['id'],'name':slug(t.get('name'),'트랙'),'type':t['type'],'muted':bool(t.get('muted')),'locked':t.get('locked') is True,'syncRipple':t.get('syncRipple') is True}
        if 'psdRaster' in t:
            if t['type']!='visual' or t.get('role')=='caption':
                raise ValueError('PSD 폴더는 일반 시각 트랙에서만 보존할 수 있어요.')
            from psd_folder_spec import normalize as normalize_psd_raster, name_ok as psd_name_ok
            origin=normalize_psd_raster(t['psdRaster'],*frame)
            tracks[t['id']]['psdRaster']=origin
            if 'folderPath' in origin or origin.get('ordinaryExact') is True:
                # Exact PSD layer labels are document text, never paths.
                # Retain the exact validated name instead of the ordinary
                # slug which drops leading/trailing dots and punctuation.
                if not psd_name_ok(t.get('name')):raise ValueError('Invalid exact PSD layer name.')
                tracks[t['id']]['name']=t['name']
        if t['type']=='visual' and t.get('role')=='caption':tracks[t['id']]['role']='caption'
        else:
            gain=round(number(t.get('audioGainDb'),0,MIN_GAIN_DB,MAX_GAIN_DB),1)
            if gain:tracks[t['id']]['audioGainDb']=gain
            if t.get('audioSolo') is True:tracks[t['id']]['audioSolo']=True
    from psd_folder_spec import validate_nested_tracks
    validate_nested_tracks(list(tracks.values()))
    assets={}
    raw_assets=d.get('assets',[])
    if not isinstance(raw_assets,list) or len(raw_assets)>MAX_ASSETS: raise ValueError('미디어는 최대 500개까지 사용할 수 있어요.')
    for a in raw_assets:
        aid=a.get('id') if isinstance(a,dict) else None
        if not cleanid(aid):raise ValueError('유효하지 않은 미디어예요.')
        if isolated_assets is not None:
            assets[aid]=isolated_assets[aid][0]
        else:
            try: real,_=read_asset(aid)
            except FileNotFoundError:
                real=sequences.stand_in(a)
                if real is None:raise ValueError('이 컴퓨터의 미디어 보관함에 없는 파일이 있어요.')
            assets[aid]=asset_public(real)
    clips={}
    raw_clips=d.get('clips',[])
    if not isinstance(raw_clips,list) or len(raw_clips)>MAX_CLIPS: raise ValueError('클립은 최대 180개까지 사용할 수 있어요.')
    for c in raw_clips:
        if not isinstance(c,dict) or not cleanid(c.get('id')) or c['id'] in clips or c.get('trackId') not in tracks:
            raise ValueError('유효하지 않은 클립 또는 트랙이에요.')
        kind=c.get('kind')
        if kind not in ('image','video','audio','text') or (tracks[c['trackId']]['type']=='audio') != (kind=='audio'):
            raise ValueError('선택한 미디어의 트랙 유형이 맞지 않아요.')
        a=assets.get(c.get('assetId'))
        extracted=bool(kind=='audio' and a and a['type']=='video' and a['hasAudio'] and c.get('audioFromVideo') is True)
        if kind!='text' and (not a or (a['type']!=kind and not extracted)):raise ValueError('클립에 필요한 미디어가 없어요.')
        max_frame=int(MAX_TIME*fps)
        def frame_of(value,default,maximum=MAX_TIME):
            return math.floor(number(value,default,0,maximum)*fps+.5+1e-8)
        start_f=min(max_frame-1,frame_of(c.get('start'),0))
        source_f=0
        source_end=0
        max_length=max_frame-start_f
        if a and kind in ('video','audio'):
            source_end=max(1,math.floor(a['duration']*fps+1e-6))
            source_f=min(source_end-1,frame_of(c.get('sourceIn'),0,a['duration']))
            max_length=min(max_length,source_end-source_f)
        requested=max(1,frame_of(c.get('duration'),5))
        if ('curveHold' in c or 'curveAudio' in c) and 'speedCurve' not in c:raise ValueError(clip_retime.INVALID)
        mask_span=(clip_retime.validate_step_mask(c,a,fps,source_f,source_end,requested)
                   if 'maskSourceSpan' in c else None)
        retime=(clip_retime.validate_curve(c,a,fps,start_f,source_f,source_end,kind,max_frame,requested)
                if 'speedCurve' in c else clip_retime.validate_explicit(c,fps,start_f,source_f,source_end,kind,max_frame,
                                                                       requested,allow_step_mask=mask_span is not None))
        if c.get('reverseVideo'):clip_retime.validate_reverse(a,fps,source_f,requested)
        clip_retime.validate_reverse_audio(c,a,fps,source_f,requested)
        if 'frameInterpolation' in c:
            clip_retime.validate_interpolation(c,a,fps,source_f,requested)

        length_f=retime[0] if retime else min(max_length,requested)
        start,src,dur=start_f/fps,source_f/fps,length_f/fps
        if ((c.get('speedCurve') or mask_span) and c.get('maskKeys') and
            clip_retime.curve_mask_cost(a,*frame,number(c.get('scale'),1,.05,4),length_f)>clip_retime.CURVE_MASK_PIXELS):
            raise ValueError(clip_retime.CURVE_LIMIT)
        patch={'id':c['id'],'trackId':c['trackId'],'kind':kind,'start':start,'duration':dur,'sourceIn':src,
               'x':number(c.get('x'),POSITION_DEFAULT,POSITION_MIN,POSITION_MAX),'y':number(c.get('y'),POSITION_DEFAULT,POSITION_MIN,POSITION_MAX),'scale':number(c.get('scale'),SCALE_DEFAULT,SCALE_MIN,SCALE_MAX),
               'opacity':number(c.get('opacity'),OPACITY_DEFAULT,OPACITY_MIN,OPACITY_MAX),'rotation':number(c.get('rotation'),ROTATION_DEFAULT,ROTATION_MIN,ROTATION_MAX),
               'volume':number(c.get('volume'),VOLUME_DEFAULT,VOLUME_MIN,VOLUME_MAX),'brightness':number(c.get('brightness'),BRIGHTNESS_DEFAULT,BRIGHTNESS_MIN,BRIGHTNESS_MAX)}
        if 'layerGloss' in c:
            if kind!='image':raise ValueError(layer_shadow.GLOSS_INVALID)
            patch['layerGloss']=layer_shadow.normalize_gloss(c['layerGloss'])
        if 'layerOutline' in c:
            if kind!='image':raise ValueError(layer_shadow.OUTLINE_INVALID)
            patch['layerOutline']=layer_shadow.normalize_outline(c['layerOutline'])
        if 'layerShadow' in c:
            if kind!='image':raise ValueError(layer_shadow.INVALID)
            patch['layerShadow']=layer_shadow.normalize(c['layerShadow'])
        if 'multicamGroup' in c:
            if kind!='video':raise ValueError(multicam_group.INVALID)
            patch['multicamGroup']=multicam_group.normalize(c['multicamGroup'],c.get('assetId'),assets,fps)
        if 'linkedSource' in c:
            if kind!='image' or any(k in c for k in ('fillDocument','brushDocument','vectorDocument','regionDocument','stampDocument')):
                raise ValueError(linked_source.INVALID)
            patch['linkedSource']=linked_source.normalize(c['linkedSource'],c.get('assetId'),assets)
        if 'stampDocument' in c:
            if kind!='image' or any(k in c for k in ('fillDocument','brushDocument','vectorDocument','regionDocument')):raise ValueError(clone_stamp.INVALID)
            patch['stampDocument']=clone_stamp.normalize(c['stampDocument'],c.get('assetId'),assets)
        if 'fillDocument' in c:
            if kind!='image' or any(k in c for k in ('brushDocument','vectorDocument','regionDocument')):raise ValueError(fill_layers.INVALID)
            patch['fillDocument']=fill_layers.normalize(c['fillDocument'],a)
        if 'regionDocument' in c:
            if kind!='image' or 'brushDocument' in c or 'vectorDocument' in c:raise ValueError(region_fill.INVALID)
            patch['regionDocument']=region_fill.normalize(c['regionDocument'],a,assets)
        if 'vectorDocument' in c:
            if kind!='image' or 'brushDocument' in c:raise ValueError(vector_shapes.INVALID)
            patch['vectorDocument']=vector_shapes.normalize(c['vectorDocument'],a)
        if 'brushDocument' in c:
            if kind!='image':raise ValueError(brush_strokes.INVALID)
            patch['brushDocument']=brush_strokes.normalize(c['brushDocument'],a)
        if retime:patch.update(retime[1])
        if mask_span is not None:patch['maskSourceSpan']=mask_span
        if 'frameInterpolation' in c:patch['frameInterpolation']=clip_retime.MOTION_INTERPOLATION
        for k in ('cropLeft','cropRight','cropTop','cropBottom'):
            patch[k]=number(c.get(k),0,0,.45)
        patch['maskShape']=c.get('maskShape') if c.get('maskShape') in ('rectangle','ellipse') else 'none'
        combined=mask_compound.normalize(c.get('maskCompound'))
        if combined and kind in ('image','video'):patch['maskCompound']=combined
        pts=c.get('maskPath')
        if isinstance(pts,list) and 3<=len(pts)<=12 and all(isinstance(p,list) and len(p)==2 for p in pts):
            patch['maskPath']=[[number(p[0],.5,0,1),number(p[1],.5,0,1)] for p in pts]
        if c.get('maskShape')=='polygon' and patch.get('maskPath'):patch['maskShape']='polygon'
        if kind in ('image','video'):
            patch['maskFeather']=feather_amount(c.get('maskFeather'))
            patch['maskInvert']=c.get('maskInvert') is True
        for k in ('maskX','maskY'):patch[k]=number(c.get(k),.5,0,1)
        for k in ('maskWidth','maskHeight'):patch[k]=number(c.get(k),.7,.05,1)
        patch['contrast']=number(c.get('contrast'),1,.5,1.5)
        patch['saturation']=number(c.get('saturation'),1,0,2)
        for k in ('fadeIn','fadeOut','audioFadeIn','audioFadeOut'):
            patch[k]=number(c.get(k),0,0,fade_max_seconds(dur))
        for k in ('endX','endY'):patch[k]=None if c.get(k) is None else number(c[k],patch[k[-1].lower()],0,1)
        lut_id=cleanid(c.get('lutId'))
        if lut_id and kind in ('video','image'):
            lp=DATA/'luts'/(lut_id+'.cube')
            if lp.is_file() and not lp.is_symlink():
                patch['lutId']=lut_id;patch['lutName']=slug(c.get('lutName'),'LUT')
        if kind in ('audio','video') and isinstance(c.get('audioFX'),dict):patch['audioFX']=audio_fx.normalize(c['audioFX'])
        cross=audio_crossfade.normalize(c.get('audioCrossfade'))
        if cross and kind=='audio':patch['audioCrossfade']=cross
        blend=graphic_blend.normalize(c,kind)
        tr=normalize_transition(c.get('transition'))
        if isinstance(c.get('transition'),dict) and c['transition'].get('kind')==MATCH and not tr:raise ValueError(MATCH_WARN)
        if blend!='normal':
            if tr:raise ValueError(graphic_blend.TRANSITION)
            patch['blendMode']=blend
        if tr and kind in ('image','video'):patch['transition']=tr
        if 'frei0rStillInvert' in c:
            if type(c['frei0rStillInvert']) is not bool:
                raise ValueError(frei0r_local.STILL_TIMELINE)
            if c['frei0rStillInvert']:
                if isolated_assets is not None or not a or not frei0r_local.still_asset(a) or not frei0r_local.still_clip(c):
                    raise ValueError(frei0r_local.STILL_TIMELINE)
                patch['frei0rStillInvert']=True
        if 'frei0rVideoInvert' in c or 'frei0rSeatbeltSourceSha256' in c:
            inversion=frei0r_video.normalize_inversion(c)
            if inversion is not None:
                if kind!='video':raise ValueError(frei0r_video.TIMELINE_LIMIT)
                if frei0r_video.inversion_active(c):
                    if isolated_assets is not None or not a or _proxy_available(a['id']) or not frei0r_video.timeline_asset(a) or not frei0r_video.timeline_clip(c):
                        raise ValueError(frei0r_video.TIMELINE_LIMIT)
                patch['frei0rVideoInvert']=inversion
        effects=normalize_effects(c.get('effects'))
        if any(noise_grain.animated(fx) for fx in effects) and not noise_grain.can_animate(c,a,fps):
            raise ValueError(noise_grain.ANIMATION_LIMIT)
        if effects and kind in ('image','video'):patch['effects']=effects
        mask_points=normalize_motion(c.get('maskKeys'))
        if mask_points and kind=='video' and patch['maskShape'] in ('ellipse','rectangle','polygon'):
            patch['maskKeys']=mask_points
        if kind=='video' and patch['maskShape'] in ('rectangle','ellipse') and not retime:
            similarity=mask_similarity.normalize(c.get('maskSimilarity'))
            if similarity and [k['t'] for k in similarity]==[k['t'] for k in mask_points]:
                patch['maskSimilarity']=similarity
            corrected=mask_frame_edits.normalize_frames(c.get('maskFrameEdits'),length_f)
            if corrected:patch['maskFrameEdits']=corrected
        transform_keys=normalize_transform_keys(c.get('transformKeys'))
        if transform_keys and kind!='audio':patch['transformKeys']=transform_keys
        points=normalize_motion(c.get('motionKeys'))
        if points and kind!='audio':patch['motionKeys']=points
        if kind=='text':
            patch['text']=''.join(x for x in str(c.get('text',''))[:240] if ord(x)>=32 or x in '\n\t')
            patch['fontSize']=round(number(c.get('fontSize'),NATIVE_FONT_SIZE_DEFAULT,FONT_SIZE_MIN,FONT_SIZE_MAX))
            patch.update(title_typography.normalize(c))
            patch['color']=c.get('color') if is_title_color(c.get('color')) else TITLE_COLOR_DEFAULT
        else: patch['assetId']=a['id']
        if extracted:
            origin=cleanid(c.get('avOriginId'))
            if not origin:raise ValueError('분리 오디오의 원본 영상 정보를 확인하지 못했어요.')
            patch.update(audioFromVideo=True,avOriginId=origin)
        if kind=='video' and a['hasAudio'] and c.get('audioDetached') is True:
            patch['audioDetached']=True
        if c.get('avPeerId') is not None:
            peer=cleanid(c.get('avPeerId'))
            if not peer:raise ValueError('영상·오디오 링크가 일치하지 않아요.')
            patch['avPeerId']=peer
        matte=c.get('trackMatte')
        if matte is not None:
            if kind not in ('image','video') or not isinstance(matte,dict) or not cleanid(matte.get('track')) or matte.get('mode') not in ('alpha','luma'):
                raise ValueError(track_matte.ERROR)
            patch['trackMatte']={'track':matte['track'],'mode':matte['mode']}
        stab=stabilization.normalize(c.get('stabilization'),patch,fps)
        if stab:patch['stabilization']=stab
        clips[c['id']]=patch
    for c in clips.values():
        if 'avPeerId' not in c:continue
        mate=clips.get(c['avPeerId'])
        if not mate or mate.get('avPeerId')!=c['id'] or {c['kind'],mate['kind']}!={'video','audio'}:
            raise ValueError('영상·오디오 링크가 일치하지 않아요.')
        video,audio=(c,mate) if c['kind']=='video' else (mate,c)
        if (not video.get('audioDetached') or not audio.get('audioFromVideo') or audio.get('avOriginId')!=video['id']
            or any(video[k]!=audio[k] for k in ('assetId','start','duration','sourceIn'))):
            raise ValueError('영상·오디오 링크가 일치하지 않아요.')
    # A positioned PSD's label is on its uniquely linked base track.
    # Keep printable document text exact, never its filesystem-safe slug.
    # The mask geometry stays on the matte; no extra raster marker needed.
    if any('positionedMaskDefault' in t.get('psdRaster',{}) for t in tracks.values()):
        import psd_positioned_mask
        from psd_folder_spec import name_ok as psd_name_ok
        owner=psd_positioned_mask.exact_label_owner(list(tracks.values()),list(clips.values()))
        origins={t['id'] for t in tracks.values() if 'positionedMaskDefault' in t.get('psdRaster',{})}
        candidates={c['trackId'] for c in clips.values() if c.get('trackMatte',{}).get('track') in origins}
        for raw_track in raw_tracks:
            ident=raw_track['id'];name=raw_track.get('name')
            if ident==owner:
                if not psd_name_ok(name):raise ValueError('Invalid exact PSD layer name.')
                tracks[ident]['name']=name
            elif ident in candidates and name!=tracks[ident]['name']:
                raise ValueError('Invalid positioned PSD label linkage.')
    markers={}
    for item in (d.get('markers') if isinstance(d.get('markers'),list) else [])[:marker_placement.MAX_MARKERS]:
        if not isinstance(item,dict) or not cleanid(item.get('id')):continue
        m=round(number(item.get('time'),0,0,MAX_TIME)*fps)/fps
        markers[item['id']]={'id':item['id'],'name':slug(item.get('name'),'마커'),'time':m}
    region=d.get('exportRange')
    bounds={}
    if isinstance(region,dict):
        for key in ('in','out'):
            v=region.get(key)
            if isinstance(v,(float,int)) and not isinstance(v,bool):
                bounds[key]=round(number(v,0,0,MAX_TIME)*fps)/fps
    result={'version':1,'id':cleanid(d.get('id')) or uuid.uuid4().hex,'name':slug(d.get('name')),
            'width':frame[0],'height':frame[1],'fps':fps,'tracks':list(tracks.values()),
            'assets':list(assets.values()),'clips':list(clips.values()),'markers':list(markers.values()),'exportRange':bounds}
    if group_version:
        result['version']=clip_groups.VERSION
        result[clip_groups.KEY]=clip_groups.normalize(d[clip_groups.KEY],result['clips'],result['tracks'],fps,raw_clips=raw_clips)
    if 'projectMetadata' in d:
        authored=project_authored_metadata.normalize(d['projectMetadata'])
        if authored:result['projectMetadata']=authored
    if 'aafReferenceBinding' in d:
        identity=aaf_export.reference_binding(d['aafReferenceBinding'],assets)
        if identity:result['aafReferenceBinding']=identity
    if 'aafTimecode' in d:
        c=d['aafTimecode']
        if (type(c) is not dict or c.keys()!={'fps','startFrame'} or type(c['fps']) is not int
                or type(d.get('fps')) is not int or c['fps']!=d['fps'] or c['fps']!=fps or fps not in (24,25,30)
                or type(c['startFrame']) is not int or not 0<c['startFrame']<86400*fps):
            raise ValueError('AAF 컴포지션 타임코드의 프레임 속도 또는 시작값이 맞지 않아요.')
        result['aafTimecode']=dict(c)
    still_color=d.get('stillWorkingColor')
    if still_color is not None:
        if still_color!='srgb-linear-16' or tuple(frame)!=(1280,720):
            raise ValueError('이 프로젝트의 정지 이미지 작업 색상 설정은 지원하지 않아요.')
        result['stillWorkingColor']=still_color
    raw_edl=d.get('edlExchange')
    meta=edl.exchange_meta(raw_edl,fps,assets)
    if isinstance(raw_edl,dict) and raw_edl.get('dfConform') is True and not meta:
        raise ValueError(edl.DF_EXPORT)
    if meta:result['edlExchange']=meta
    if 'trackAdjustment' in d:
        result['trackAdjustment']=adjustment_layers.normalize(d['trackAdjustment'],tracks)
    if 'trackColorAdjustment' in d:
        result['trackColorAdjustment']=adjustment_layers.normalize(d['trackColorAdjustment'],tracks,color=True)
    bin_=media_bin.normalize(d.get('mediaBin'),assets)
    if bin_:result['mediaBin']=bin_
    if 'projectNotes' in d:
        import project_notes
        notes=project_notes.normalize(d['projectNotes'],fps)
        if notes:result['projectNotes']=notes
    FEATURES.normalize(d,result)
    vignette_project_scope(result)
    if subclip_version:
        result['version']=subclips.VERSION
        result[subclips.KEY]=subclips.normalize(d[subclips.KEY],result['assets'],fps)
        clip_groups.authored_safe(d,result)
    if group_version:clip_groups.authored_safe(d,result)
    return result

def seed():
    for p in (MEDIA, PROJECTS, EXPORTS):p.mkdir(parents=True,exist_ok=True)
    dst=PROJECTS/'first-cut.cutstudio.json'
    if dst.exists():return
    example=ROOT/'examples'/'demo'
    if not example.is_dir():example=ROOT.parent/'examples'/'미디어'
    spec=[('01-orbit.mp4','demo-orbit','01 · 오비트.mp4'),('02-lanes.mp4','demo-lanes','02 · 트랙.mp4'),
          ('03-export.mp4','demo-export','03 · 내보내기.mp4'),('04-title.png','demo-graphic','투명 그래픽.png'),
          ('05-score.wav','demo-score','합성 음악.wav')]
    if not all((example/s[0]).is_file() for s in spec): return
    assets=[store_media(example/f,i,n) if not (MEDIA/(i+'.json')).exists() else asset_public(read_asset(i)[0]) for f,i,n in spec]
    tracks=[{'id':'a1','name':'음악','type':'audio'},{'id':'v1','name':'영상','type':'visual'},
            {'id':'v2','name':'그래픽','type':'visual'},{'id':'v3','name':'제목','type':'visual'}]
    clips=[{'id':i,'assetId':a['id'],'kind':'video','start':j*5,'duration':5,'trackId':'v1'} for j,(i,a) in enumerate(zip(('c1','c2','c3'),assets))]
    clips += [{'id':'g1','assetId':'demo-graphic','kind':'image','start':1,'duration':3,'trackId':'v2'},
              {'id':'m1','assetId':'demo-score','kind':'audio','start':0,'duration':15,'trackId':'a1','volume':.9},
              {'id':'t1','kind':'text','start':6,'duration':3.5,'trackId':'v3','text':'내가 바꾸는 첫 편집','fontSize':62,'color':'#bdf3e3','x':.40,'y':.60,'endX':.47,'endY':.60}]
    write_json(dst,validate({'version':1,'id':'first-cut','name':'첫 편집 · 15초 제품 데모','width':1920,'height':1080,'fps':30,
                             'tracks':tracks,'clips':clips,'assets':assets}))

def localpath(value):
    return str(value).replace('\\','\\\\').replace("'","'\\''").replace(':','\\:')

ISOLATED_RENDER_WALL_SECONDS = 20

def render(project, token, region=None, export_format='mp4', *, isolated_assets=None, private_result=None, encoding_plan=None, loudness_target=None, loudness_peak=-1, rates=None, output_fps=None, output_dimensions=None, stems_master_reference=False, measure_program=False, measure_track=None, preview=None):
    exact_private_png=(export_format==png_sequence.PRESET and type(region) is tuple and len(region)==2
                       and all(type(frame) is int for frame in region) and region[1]-region[0]==1)
    exact_private_prores=(export_format in PRIVATE_PRORES_RANGE_FRAMES and private_result is not None and private_result.suffix=='.mov'
                          and (project['width'],project['height'],project['fps'])==(1280,720,30)
                          and type(region) is tuple and len(region)==2 and all(type(f) is int for f in region)
                          and 0<=region[0]<region[1]<=region[0]+PRIVATE_PRORES_RANGE_FRAMES[export_format])
    exact_private_hd=(export_format=='mp4' and private_result is not None and private_result.suffix=='.mp4'
                      and (project['width'],project['height'],project['fps'])==(1920,1080,30)
                      and type(region) is tuple and len(region)==2 and all(type(f) is int for f in region)
                      and 0<=region[0]<region[1]<=region[0]+PRIVATE_MP4_1080_FRAMES)
    exact_private_mp4=(isolated_assets is not None and export_format=='mp4'
                       and ((project['width'],project['height'],project['fps'])==(1280,720,30) or exact_private_hd))
    exact_private_loudness=(export_format=='mp4' and private_result is not None and private_result.suffix=='.mp4'
                            and (project['width'],project['height'],project['fps'])==(1280,720,30)
                            and type(region) is tuple and len(region)==2 and all(type(f) is int for f in region)
                            and 0<=region[0]<region[1]<=region[0]+180
                            and type(loudness_target) is int and loudness_target in loudness_export.TARGETS
                            and type(loudness_peak) is int and loudness_peak in loudness_export.PEAKS)
    exact_private_rates=(export_format=='mp4' and private_result is not None and private_result.suffix=='.mp4'
                         and (project['width'],project['height'],project['fps'])==(1280,720,30)
                         and type(region) is tuple and len(region)==2 and all(type(f) is int for f in region)
                         and region[0]==0 and 1<=region[1]<=30
                         and type(rates) is tuple and len(rates)==2 and all(type(v) is int for v in rates)
                         and 500<=rates[0]<=8000 and rates[1] in (96,128,192)
                         and loudness_target is None and loudness_peak==-1)
    if ((isolated_assets is None)!=(private_result is None)
        or isolated_assets is not None and (not (exact_private_mp4 or export_format==WAV_EXPORT or exact_private_png or exact_private_prores)
            or not region or encoding_plan is not None or (loudness_target is not None and not exact_private_loudness) or (rates is not None and not exact_private_rates)
            or output_fps is not None or output_dimensions is not None or measure_program or measure_track is not None)):
        raise ValueError('invalid isolated render configuration')
    # A preview run renders private cache segments; it never reaches EXPORTS (preview_cache.py).
    if preview is not None and (export_format!='mp4' or region!=preview.region or isolated_assets is not None):
        raise ValueError('invalid preview render configuration')
    progress=lambda **data: update_task(token,**data)
    if not progress(state='rendering', percent=0, renderFormat=export_format):return
    try:
        companions=[] if isolated_assets is not None or measure_program or measure_track is not None else FEATURES.companion_files(project,export_format=export_format,region=region)
        project=FEATURES.prepare_render(project,token=token,export_format=export_format,region=region,isolated=isolated_assets is not None,measure_track=measure_track)
        vignette_project_scope(project)
        if isolated_assets is not None and any(vignette_active(f) for c in project['clips'] for f in c.get('effects',[])):
            raise ValueError(VIGNETTE_SCOPE)
        project_authored_metadata.require_standard(project,isolated=isolated_assets is not None and export_format in project_authored_metadata.MOV_FORMATS)
        authored_args=project_authored_metadata.mux_args(project,export_format)
        audio_only=export_format in (WAV_EXPORT,audio_stems.PRESET,flac_export.PRESET)
        if encoding_plan is not None:
            encode_policy.require_h264_scope(project,encoding_plan.policy,export_format,output_fps=output_fps,
                output_dimensions=output_dimensions,loudness_target=loudness_target,isolated=isolated_assets is not None)
        interpolated=not audio_only and any(c.get('frameInterpolation') for c in project['clips'])
        if interpolated:
            clip_retime.validate_interpolation_output(export_format,output_fps,project['fps'],isolated=isolated_assets is not None)
            if not clip_retime.have_motion_interpolation(FFMPEG):raise ValueError(clip_retime.INTERPOLATION_ENGINE)
        if isolated_assets is not None:
            if any(c.get('speedCurve') for c in project['clips']):raise ValueError(clip_retime.INVALID)
            layer_shadow.require_video_supported(project,region)
        sequence=png_sequence.plan(region,project['width'],project['height'],export_format) if export_format in png_sequence.PRESETS else None
        if sequence:
            extension,pixel_format,codec_args='.zip','rgba',()
        else:
            extension,pixel_format,codec_args=EXPORT_PROFILES[export_format]
            if encoding_plan is not None:codec_args=encoding_plan.args
            codec_args=export_bitrate.codec_args(codec_args,rates)
        transparent=bool(sequence) or export_format=='prores4444Alpha'
        observed_codec,observed_path=(('pcm_f32le' if export_format==audio_stems.PRESET else 'flac' if export_format==flac_export.PRESET else 'pcm_s24le'),'software') if audio_only else hardware_diagnostics.media_encoder(codec_args)
        if not project['clips']:raise ValueError('타임라인에 클립을 추가한 뒤 내보내세요.')
        duration=track_matte.end_time(project)
        if not duration:raise ValueError(track_matte.ERROR)
        fps=project['fps']; duration=round(duration*fps)/fps
        effective=duration if region is None else (region[1]-region[0])/fps
        selected_ticks=round(duration*fps) if region is None else region[1]-region[0]
        loudness_span=program_loudness.bounds(project,round(duration*fps),region) if measure_program else None
        stems=audio_stems.plan(project,region,round(duration*fps),stems_master_reference) if export_format==audio_stems.PRESET else None
        if measure_track is not None:stems=audio_stems.selected(stems,measure_track)
        stem_labels={t.track_id:[] for t in stems.stems} if stems else {}
        cadence=output_cadence.video_filters(output_fps,fps,selected_ticks)
        if duration > MAX_TIME: raise ValueError('첫 버전에서는 30분까지 내보낼 수 있어요.')
        # Keep the full selected clip's optical context and original audio clock.
        # Only the final composited picture and audio are trimmed to the range.
        prefix=None if audio_only or isolated_assets is not None or preview is not None or interpolated or FEATURES.used(project) else range_prefix.plan(project,region,export_format)
        if prefix:
            project={**project,'clips':prefix.clips}
            region=prefix.region
            duration=min(duration-prefix.offset_frames/fps,region[1]/fps+1)
            if not progress(rangePrefixSkippedFrames=prefix.offset_frames):return
        w,h=project['width'],project['height']
        sizing=output_size.video_filters(output_dimensions,(w,h),transparent) if preview is None else preview.sizing((w,h))
        base=f'color=c={"black@0" if transparent else "black"}:s={w}x{h}:r={fps}:d={duration:.6f}'
        # Force an alpha-capable format at the color source, before any compositing.
        if transparent:base+=',format=rgba'
        executable='/opt/homebrew/bin/ffmpeg' if isolated_assets is not None else FFMPEG
        args=[executable,'-hide_banner','-loglevel','error','-nostdin','-y','-filter_complex_threads','2','-progress','pipe:1',
              *(['-max_alloc','134217728'] if isolated_assets is not None else []),
              *([] if audio_only else ['-f','lavfi','-i',base]),
              '-f','lavfi','-i',f'anullsrc=r=48000:cl=stereo:d={duration:.6f}']
        ts={t['id']:j for j,t in enumerate(project['tracks'])}
        muted={t['id'] for t in project['tracks'] if t['muted']}
        solo={t['id'] for t in project['tracks'] if not t['muted'] and t.get('audioSolo') is True}
        # Audio solo never removes a visual layer. Legacy mute still hides/mutes the track.
        track_gain={t['id']:10**(t.get('audioGainDb',0)/20)
                    for t in project['tracks'] if not t['muted'] and (not solo or t['id'] in solo)}
        buses=effect_scopes.AudioBuses(project,track_gain);track_gain=buses.clip_gain
        # Same track: later array item is on top. Later visual track is on top of all preceding tracks.
        ordered=sorted(project['clips'],key=lambda c:ts[c['trackId']])
        matte_tracks,matte_sources=track_matte.sources(project)
        enabled=[c for c in ordered if c['trackId'] not in muted|matte_tracks and
                 (measure_track is None or c['trackId']==measure_track)]
        rgb_video={} if audio_only else rgb_video_adjustment.plan(project,region,matte_tracks)
        styled=layer_style_output.plans(project,region,read_asset,matte_tracks,png_sequence.PRESET if sequence else export_format,output_dimensions) if isolated_assets is None and not audio_only else {}
        blend_count=sum(bool(c.get('blendMode')) and (c['opacity']>0 or 'opacity' in c.get('transformKeys',{})) for c in enabled)
        if not audio_only and blend_count*w*h*round(duration*fps)>(graphic_blend.MAX_PIXELS if transparent else graphic_blend.MAX_OPAQUE_PIXELS):
            raise ValueError(graphic_blend.BUDGET)
        by_id={c['id']:c for c in enabled}
        assets_by_id={a['id']:a for a in project['assets']}
        match_pixels=0
        for c in (() if audio_only else enabled):
            hint=c.get('transition') or {}
            if hint.get('kind')!=MATCH:continue
            if region and (c['start']>=region[1]/fps or c['start']+hint['duration']<=region[0]/fps):continue
            transition=active_transition(c,enabled)
            if not transition or not motion_match_supported(c,by_id.get(hint['fromId']),assets_by_id,w,h) or has_lower_visual(c,hint,enabled,ts):
                raise ValueError(MATCH_WARN)
            if transparent:raise ValueError(MATCH_OUTPUT)
            match_pixels+=round(hint['duration']*fps)*w*h
            if match_pixels>MATCH_MAX_PIXELS:raise ValueError(MATCH_BUDGET)
        crossfades={} if sequence else audio_crossfade.intervals(enabled)
        visual='0:v'; aud=['0:a' if audio_only else '1:a']; nxt=1 if audio_only else 2; graph=[]; blur_samples=0; mosaic_pixels=0; glow_pixels=0; lens_pixels=0; grain_pixels=0; photo_pixels=0; binary_pixels=0; vignette_pixels=0; similarity_pixels=0; brightness_pixel_frames=0; soft_focus_pixel_frames=0; reverse_pixels=0; interpolation_pixels=0; curve_audio_samples=0
        predecessor_probes=vfr_predecessor.PredecessorProbes(FFPROBE)
        integer_vfr_seeks=0
        predecessor_adjustments=0
        def add_input(values):
            """Append one more FFmpeg input for a feature stage and return its index."""
            nonlocal nxt
            args.extend(values);index=nxt;nxt+=1
            return index
        webm_prefix_cost=0; native_audio_prefix_frames=0
        with tempfile.TemporaryDirectory(prefix='.cut-sequence-' if sequence else 'cut-export-',dir=private_result.parent if private_result is not None else preview.folder if preview is not None else EXPORTS if sequence or stems else None) as temp:
            temp=Path(temp)
            vignette_captures={};vignette_stage=0
            result=temp/('result'+extension)
            frames=None
            if stems and shutil.disk_usage(temp).free<stems.workspace_bytes:
                raise ValueError('트랙 스템 저장에 필요한 공간이 부족해요.')
            if sequence:
                if shutil.disk_usage(temp).free<sequence.required_disk:raise ValueError(png_sequence.msg(export_format,png_sequence.DISK_LOW))
                frames=temp/'frames';frames.mkdir(mode=0o700)
            grade_luts={};curve_luts={};routed=[] if audio_only else adjustment_layers.active_all(project);adjustment_pixels=0
            inverted_stills={}
            inverted_video={}
            has_transitions=any(c.get('transition') for c in enabled)
            bounded=None
            if (export_format=='hevc' and region is None and isolated_assets is None and not FEATURES.used(project)
                and not any((output_fps,output_dimensions,loudness_target,measure_program,measure_track))):
                bounded=bounded_cut_mix.verify(project,read_asset,FFPROBE,file_input,
                    lambda command:run_staged_reader(token,command,5,False,'Hard-cut source proof unavailable'))
            if not progress():return
            if bounded:
                clips,dims,direct_opaque=bounded
                if not progress(renderGraph='boundedHardCutConcat'):return
                indexes=[]
                for clip in clips:
                    _,path=read_asset(clip['assetId'])
                    indexes.append(nxt);nxt+=1
                    args+=file_input(path.suffix.lower())+['-threads','1','-t',f'{clip["duration"]+.12:.6f}','-i',str(path)]
                direct=bounded_cut_mix.graph_filters(clips,dims,w,h,indexes,graph,direct_opaque=direct_opaque)
                if direct and not progress(renderCompositor='opaqueFullFrame'):return
                visual='boundedcanvas';aud.append('boundeda')
                enabled=[]
            leading=0
            if preview is not None:visual,leading=preview.prepare(project,graph,visual,temp,duration)
            scope_stage=SimpleNamespace(graph=graph,add_input=add_input,tag='scope',width=w,height=h,canvas=(w,h),fps=fps,start=0,
                duration=duration,frames=round(duration*fps),kind='video',clip=None,temp=temp,localpath=localpath,transparent=transparent,region=region)
            layers=track_layers.TrackLayers(scope_stage,[] if audio_only else enabled,FEATURES.track_rules(project,scope_stage))
            if not audio_only:effect_scopes.require_time(project,layers,scope_stage,FEATURES.app,
                ISOLATED_RENDER_WALL_SECONDS if isolated_assets is not None else ORDINARY_RENDER_WALL_SECONDS)
            for i,c in enumerate(enabled):
                if preview is not None and (c:=preview.clip(c)) is None:continue
                visual=layers.advance(c['trackId'],visual)
                d=c['duration']; start=c['start']; source=c['sourceIn']; kind=c['kind']; volume=c['volume']*track_gain.get(c['trackId'],0)
                rate=c.get('ratePercent',100); hold=c.get('freezeAt'); reversed_video=c.get('reverseVideo',False); read_source=source if hold is None else hold
                speed_curve=clip_retime.curve_start(c.get('speedCurve')) is not None
                if audio_only and (kind not in ('audio','video') or volume<=0
                                   or not assets_by_id[c['assetId']]['hasAudio']
                                   or (not (c.get('reverseAudio') or c.get('curveAudio')) and (c.get('audioDetached') or hold is not None
                                                                     or reversed_video or speed_curve))):
                    continue
                interp=not audio_only and c.get('frameInterpolation')==clip_retime.MOTION_INTERPOLATION
                # A fixed built-in grayscale pass maps each frame independently.
                # Keep its CFR clip on the same exact tick clock as a plain cut
                # instead of rounding a 1/30- or 2/30-second placement to µs.
                effects=c.get('effects',[])
                gray_cfr=(kind=='video' and bool(effects) and all(fx['type']=='photoGray' for fx in effects)
                          and (assets_by_id[c['assetId']].get('reverseSource') or {}).get('fps')==fps)
                plain_bounds=(isolated_assets is None and not transparent and not sequence and not has_transitions and
                              c['maskShape']=='none' and (not effects or gray_cfr) and not any(c.get(k) for k in
                                  ('transition','blendMode','maskCompound','transformKeys',
                                   'stabilization','trackMatte','fadeIn','fadeOut')))
                simple_bounds=plain_bounds and not c.get('motionKeys')
                linear_still=(kind=='image' and plain_bounds and not c.get('maskKeys')
                              and linear_endpoint_motion(c.get('motionKeys',[])))
                exact_still=(kind=='image' and (simple_bounds or linear_still or c.get('frei0rStillInvert')) and not any(c['trackId'] in adjustment_layers.targets(r) for r in routed))
                # Transparent sequence output previously excluded every
                # ordinary still from the integer clock. At 30fps the old
                # 0.033333/TB expression is 0.99999 ticks. Admit only the
                # neutral PNG still lane to the exact existing frame path.
                if sequence_still_clock.eligible(c,assets_by_id.get(c.get('assetId')),project,
                        sequence=sequence is not None,isolated=isolated_assets is not None,
                        transitions=has_transitions,adjustments=bool(routed),mattes=bool(matte_tracks)):
                    exact_still=True
                # Static native title generators use the same integer program
                # clock as plain stills. Rounded fractional seconds can shift
                # a 1/30 offset back one tick and drop the final title frame.
                exact_title=(kind=='text' and simple_bounds and not c.get('maskKeys')
                             and c.get('endX') in (None,c['x']) and c.get('endY') in (None,c['y']))
                # Native text sequence rendering has the same half-open CFR
                # clock as ordinary stills. Restrict this added admission to
                # plain normalized static titles in PNG/TIFF sequences.
                sequence_title=sequence_still_clock.title_frames(c,project,
                        sequence=sequence is not None,isolated=isolated_assets is not None,
                        transitions=has_transitions,adjustments=bool(routed),mattes=bool(matte_tracks))
                if sequence_title is not None:
                    exact_title=True
                dynamic_grain=not audio_only and any(noise_grain.animated(fx) and noise_grain.active(fx) for fx in c.get('effects',[]))
                exact_bounds=exact_still or exact_title or dynamic_grain or (kind=='video' and rate==100 and hold is None and not reversed_video
                                             and not speed_curve and simple_bounds)
                first=round(start*fps)
                count=round(d*fps)
                if sequence_title is not None:
                    first,count=sequence_title
                if sequence and (kind=='audio' or start>=sequence.end/fps):continue
                if c['id'] in styled:
                    rgba=temp/f'layer-style-{i}.rgba'
                    layer_style_output.bake(executable,styled[c['id']],c,w,h,rgba)
                    j=nxt;nxt+=1
                    args+=['-f','rawvideo','-pixel_format','rgba','-video_size',f'{w}x{h}',
                           '-framerate',str(fps),'-i',str(rgba)]
                    count=round(d*fps)
                    graph.append(f'[{j}:v]loop=loop=-1:size=1:start=0,trim=end_frame={count},'
                                 f'setpts=N/({fps}*TB)+{start:.9f}/TB[styled{i}]')
                    visible=f'gte(t,{start-1e-7:.9f})*lt(t,{start+d-1e-7:.9f})'
                    overlay=f'overlay=x=0:y=0:enable={quote_graph(visible)}:eof_action=pass:repeatlast=0:format=auto:alpha=straight'
                    if layers.holds(c):
                        layers.over(c,f'styled{i}',overlay,f'v{i}')
                        continue
                    if c.get('blendMode'):
                        # Use a full-length transparent styled foreground exactly once per layer.
                        clear=nxt;nxt+=1
                        args+=['-f','lavfi','-i',f'color=c=black@0:s={w}x{h}:r={fps}:d={duration:.6f},format=rgba']
                        graph.append(f'[{clear}:v][styled{i}]{overlay}[gbfront{i}]')
                        # The foreground is clear outside the exact frame gate above.
                        graph.extend(graphic_blend.render_filters(visual,i,c['blendMode'],start-1e-6,d+2e-6,transparent))
                    else:
                        graph.append(f'[{visual}][styled{i}]{overlay}[v{i}]')
                    visual=f'v{i}'
                    continue
                keys=c.get('transformKeys',{})
                scale=1 if 'scale' in keys else c['scale']
                visible=not audio_only and (c['opacity']>0 or 'opacity' in keys)
                if kind=='text' and not visible:
                    continue
                preroll=0;video_preroll=0;held_video=None;integer_video=None; native_webm_cut=False; native_pcm_input=False; native_aac_end=None; native_wav_trim=None
                j=None; a=None; srcw=w; srch=h
                if kind!='text':
                    a, path=isolated_assets[c['assetId']] if isolated_assets is not None else read_asset(c['assetId'])
                    if any(vignette_active(f) for f in c.get('effects',[])):
                        if not vignette_eligible(c,a,fps,project.get('stillWorkingColor')) or path.suffix.lower()!='.png':
                            raise ValueError(VIGNETTE_SCOPE)
                        if a['id'] not in vignette_captures:
                            captured,size=vignette_source.capture(path,a,temp,len(vignette_captures),vignette_source.MAX_STAGE-vignette_stage)
                            vignette_captures[a['id']]=captured;vignette_stage+=size
                        path=vignette_captures[a['id']]
                    if c.get('frei0rStillInvert'):
                        if isolated_assets is not None or not frei0r_local.still_asset(a) or not frei0r_local.still_clip(c):
                            raise ValueError(frei0r_local.STILL_TIMELINE)
                        derived=inverted_stills.get(a['id'])
                        if derived is None:
                            if len(inverted_stills)>=12:raise ValueError(frei0r_local.STILL_TIMELINE)
                            derived=temp/f'frei0r-invert0r-{i}.png'
                            try:body=frei0r_local.derive(path,DATA,timeline=True)
                            except (native_tone.ToneError,OSError) as e:raise ValueError(frei0r_local.STILL_MISSING) from e
                            derived.write_bytes(body)
                            inverted_stills[a['id']]=derived
                        path=derived
                    if frei0r_video.inversion_active(c) and not audio_only:
                        if isolated_assets is not None or _proxy_available(a['id']) or not frei0r_video.timeline_asset(a) or not frei0r_video.timeline_clip(c):
                            raise ValueError(frei0r_video.TIMELINE_LIMIT)
                        required_digest=frei0r_video.strict_source_digest(c)
                        cache_key=(a['id'],required_digest)
                        derived=inverted_video.get(cache_key)
                        if derived is None:
                            if len(inverted_video)>=3:raise ValueError(frei0r_video.TIMELINE_LIMIT)
                            derived=temp/f'frei0r-invert0r-video-{i}.mp4'
                            try:derived.write_bytes(frei0r_video.timeline_bytes(a['id'],path,DATA,FFPROBE,FFMPEG,fps,required_digest=required_digest))
                            except (native_tone.ToneError,OSError) as e:raise ValueError(frei0r_local.STILL_MISSING) from e
                            inverted_video[cache_key]=derived
                        path=derived
                    srcw=a['width']; srch=a['height']; j=nxt; nxt+=1
                    if (path.suffix.lower()=='.webm' and a.get('nativeWebmClock') is True and simple_bounds
                            and kind=='video' and rate==100 and hold is None and not reversed_video and not speed_curve
                            and export_format=='mp4' and not audio_only and not interp and not dynamic_grain
                            and not c.get('reverseAudio') and not c.get('audioDetached') and not c.get('audioFX')):
                        cost=round((read_source+d)*240)*srcw*srch
                        if webm_prefix_cost+cost<=webm_clock.MAX_PREFIX_PIXELS:
                            webm_prefix_cost+=cost;native_webm_cut=True
                    if (audio_only and isolated_assets is None and path.suffix.lower()=='.webm'
                            and (a.get('nativeWebmClock') is True or a.get('nativeWebmAudioClock') is True)
                            and rate==100 and hold is None and not reversed_video and not speed_curve and not c.get('reverseAudio')):
                        audio_cost=round((source+d)*fps)
                        if native_audio_prefix_frames+audio_cost<=120*fps:
                            native_audio_prefix_frames+=audio_cost;native_pcm_input=True
                    if ((isolated_assets is None or exact_private_rates) and not sequence and (audio_only or export_format=='mp4')
                            and path.suffix.lower() in native_aac_clock.EXTENSIONS
                            and type(a.get('nativeAacSamples')) is int and 0<a['nativeAacSamples']<=native_aac_clock.MAX_SECONDS*48000
                            and kind in ('audio','video') and volume>0 and not c.get('audioDetached')
                            and rate==100 and hold is None and not reversed_video and not speed_curve and not c.get('reverseAudio')
                            and round(source*48000)<a['nativeAacSamples']):
                        audio_cost=round((source+d)*fps)
                        if native_audio_prefix_frames+audio_cost<=120*fps:
                            native_audio_prefix_frames+=audio_cost
                            native_aac_end=a['nativeAacSamples']
                            native_pcm_input=audio_only or kind=='audio'
                    if (isolated_assets is None and not sequence and kind=='audio' and path.suffix.lower()=='.wav'
                            and type(a.get('nativeWavSamples')) is int and round(source*48000)<a['nativeWavSamples']
                            and rate==100 and hold is None and not reversed_video and not speed_curve and not c.get('reverseAudio')):
                        native_wav_trim=native_wav_clock.clip_samples(round(source*fps),count,fps,a['nativeWavSamples'])
                    if not audio_only and (reversed_video or speed_curve):
                        reverse_pixels+=srcw*srch*(round(d*fps)+(round(source*fps)%fps if speed_curve or c.get('reverseAudio') else 0))
                        if reverse_pixels>2*clip_retime.MAX_REVERSE_PIXELS:
                            raise ValueError(clip_retime.CURVE_LIMIT if speed_curve else clip_retime.REVERSE_LIMIT)
                    args+=file_input(path.suffix.lower())
                    if native_pcm_input:args+=['-vn']
                    if native_pcm_input and native_aac_end is not None:args+=['-enable_drefs','0','-use_absolute_path','0']
                    if isolated_assets is not None:args+=['-enable_drefs','0','-use_absolute_path','0','-c:v','h264','-c:a','aac']
                    # Keep a bounded prior frame when the requested source-in
                    # falls between VFR timestamps. Apply only to normal video.
                    if not (native_webm_cut or native_pcm_input) and kind=='video' and isolated_assets is None and rate==100 and hold is None and not reversed_video and not speed_curve and read_source>0:
                        preroll=min(.25,read_source)
                    if speed_curve:
                        seek,read_len,_=clip_retime.curve_input(c,fps)
                        if seek:args+=['-ss',str(seek)]
                    elif c.get('reverseAudio'):
                        seek,read_len,_=clip_retime.reverse_input(c,fps)
                        if seek:args+=['-ss',str(seek)]
                    else:
                        if kind=='image':args+=['-loop','1','-framerate',str(fps)]
                        elif native_wav_trim is not None:
                            if native_wav_trim[0]:args+=['-ss',f'{native_wav_trim[0]/48000:.9f}']
                        elif read_source>preroll and not (native_webm_cut or native_pcm_input):args+=['-ss',f'{read_source-preroll:.6f}']
                        read_len=(max(.25,2/fps) if hold is not None else preroll+d*rate/100+.12)
                    if native_webm_cut or native_pcm_input:read_len=read_source+d+.12
                    args+=['-t',f'{read_len:.6f}','-i',str(path)]
                    video_preroll=preroll
                    if preroll and visible and not dynamic_grain:
                        # Missing held-frame context may require an older
                        # decoded video packet. Do not touch the original
                        # audio decoder or its sample-zero trim.
                        observed=predecessor_probes.seek(path,source,preroll,file_input(path.suffix.lower()))
                        if (integer_vfr_seeks<6 and a.get('integerVfrSeek') is True and path.suffix.lower() in vfr_predecessor.FORMATS
                                and exact_bounds and simple_bounds and export_format=='mp4' and not audio_only
                                and not interp and not a.get('colorConversion')):
                            integer_video=vfr_predecessor.integer_video_seek(source,preroll,observed)
                            held_video=nxt;nxt+=1;integer_vfr_seeks+=1
                            args+=file_input(path.suffix.lower())+['-enable_drefs','0','-use_absolute_path','0','-an',
                                '-threads','1']
                            if integer_video:args+=['-ss',str(integer_video)]
                            args+=['-t',f'{(source-integer_video+d+.12):.6f}','-i',str(path)]
                        elif observed is not None:
                            held_video=nxt;nxt+=1
                            video_preroll=source-observed
                            args+=file_input(path.suffix.lower())+['-enable_drefs','0','-use_absolute_path','0']
                            if observed:args+=['-ss',f'{observed:.6f}']
                            args+=['-t',f'{(video_preroll+d+.12):.6f}','-i',str(path)]
                            predecessor_adjustments+=1
                            if not progress(heldFramePredecessorAdjustments=predecessor_adjustments):return
                    if dynamic_grain:
                        # Read from a whole-second seek and select source video
                        # by frame index without changing the ordinary audio input.
                        grain_video=nxt;nxt+=1
                        seconds,grain_offset=divmod(round(source*fps),fps)
                        args+=file_input(path.suffix.lower())
                        if seconds:args+=['-ss',str(seconds)]
                        args+=['-t',f'{(grain_offset+count+2)/fps:.6f}','-i',str(path)]
                    if interp:
                        # Leave the original constant-speed audio input/seek untouched.
                        # Read video from an independent whole-second decoder
                        # and trim the exact source-frame interval.
                        interp_video=nxt;nxt+=1
                        seek,span,_=clip_retime.interpolation_input(c,fps)
                        interpolation_pixels+=clip_retime.interpolation_cost(c,fps,srcw,srch)
                        if interpolation_pixels>2*clip_retime.INTERPOLATION_BUDGET:
                            raise ValueError(clip_retime.INTERPOLATION_LIMIT)
                        args+=file_input(path.suffix.lower())
                        if seek:args+=['-ss',str(seek)]
                        args+=['-t',f'{span:.6f}','-i',str(path)]
                if audio_only:
                    src=None
                elif kind=='text':
                    px=max(9,math.floor(c['fontSize']*scale+.5))
                    layout=','.join(title_typography.filters(c,temp,i,px,localpath))
                    base_title=f'color=c=black@0.0:s={w}x{h}:r={fps}:d={d:.6f},format=rgba'
                    graph.append(base_title+(','+layout if layout else '')+f'[orig{i}]')
                    src=f'[orig{i}]'
                elif kind in ('video','image'):
                    src=f'[{grain_video if dynamic_grain else interp_video if interp else held_video if held_video is not None else j}:v]'
                else:src=None
                if src is not None and visible:
                    chain=[f'{src}trim=duration={d:.6f}',f'setpts=round(PTS-STARTPTS+{start:.6f}/TB)']
                    if exact_still or exact_title:
                        # Like the ordinary video cut path, keep the native
                        # CFR program clock in integer ticks at cut edges.
                        chain=[f'{src}trim=end_frame={count}',f'settb=1/{fps}',f'setpts=N+{first}']
                    if gray_cfr and exact_bounds and not video_preroll:
                        # No pre-roll is needed at source frame zero; still
                        # rebuild PTS in sequence ticks before the spatial pass.
                        chain=[f'{src}fps={fps}:start_time=0:round=up',f'trim=end_frame={count}',
                               f'settb=1/{fps}',f'setpts=N+{first}']
                    if video_preroll:
                        # Rebase to requested source-in, not the first decoded frame.
                        # Round future input timestamps up, holding the earlier frame.
                        # fps establishes 1/fps as the time base, so use integer
                        # frame counts rather than rounded seconds in this path.
                        cutoff=f'trim=end_frame={count}' if exact_bounds else f'trim=duration={d:.6f}'
                        offset=f'setpts=PTS+{first}' if exact_bounds else f'setpts=PTS+{start:.6f}/TB'
                        chain=[f'{src}setpts=PTS-{video_preroll:.6f}/TB',f'fps={fps}:start_time=0:round=up',cutoff,offset]
                    if integer_video is not None:
                        chain=vfr_predecessor.integer_video_filter(src,fps,first,round(source*fps),count,integer_video)
                    if native_webm_cut:
                        chain=webm_clock.video_trim(src,fps,first,round(source*fps),count)
                    if dynamic_grain:
                        chain=[f'{src}trim=start_frame={grain_offset}:end_frame={grain_offset+count}',
                               f'settb=1/{fps}',f'setpts=N+{first}']
                    if interp:
                        chain=clip_retime.interpolation_filters(src,c,fps)
                    elif kind=='video' and (rate!=100 or hold is not None or reversed_video or speed_curve):
                        chain=clip_retime.video_filters(src,c,fps)
                    if c.get('stabilization') and any(x or y for x,y in c['stabilization']['offsets']):
                        chain+=['setpts=PTS-STARTPTS',f'fps={fps}:start_time=0:round=up',
                                stabilization.crop(c['stabilization']['offsets']),f'setpts=PTS+{start:.6f}/TB']
                    if kind!='text':
                        adjust=([recipe for recipe in routed if c['trackId'] in adjustment_layers.targets(recipe)] if kind=='image' and adjustment_layers.supported(a)
                                else [recipe for recipe in routed if recipe['version']==3] if c['id'] in rgb_video else [])
                        if adjust and kind=='image':
                            adjustment_pixels+=srcw*srch*len(adjust)
                            if adjustment_pixels>24_000_000:
                                raise ValueError('하위 이미지 보정의 렌더 입력 한도를 넘었어요.')
                        static_effect=kind=='image' and any(vignette_active(fx) or rgb_route_active(fx) or photo_filters.active(fx) or color_curves.active(fx) or sdr_grade.active(fx) or sampled_blur.active(fx) or mosaic_effect.active(fx) or highlight_glow.active(fx) or lens_warp.active(fx) or noise_grain.active(fx) or fx['enabled'] and (fx['type'] in MIRROR_EFFECTS or fx['type'] in ('chromaKey',BINARY_THRESHOLD) or fx['type']=='sharpen' and fx['amount'] or FEATURES.is_static_effect(fx)) for fx in c.get('effects',[]))
                        static_refined_mask=kind=='image' and (bool(c.get('maskCompound')) or c['maskShape']!='none' and (c.get('maskFeather') or c.get('maskInvert')))
                        if adjust and kind=='image':static_effect=True
                        soft_focus_keys=c.get('transformKeys',{}).get('softFocus')
                        if soft_focus_keys and any(key['v'] for key in soft_focus_keys):
                            # The filter follows the visual stack and precedes masks. Retain timeline PTS.
                            static_effect=static_refined_mask=False
                        else:
                            soft_focus_keys=None
                        if static_effect or static_refined_mask:
                            chain=[f'{src}trim=end_frame=1','setpts=PTS-STARTPTS']
                        if kind=='image':
                            for recipe in adjust:chain+=adjustment_layers.filters(recipe)
                        fit=min(w/srcw,h/srch)*scale
                        cw=max(2,round(srcw*fit/2)*2);ch=max(2,round(srch*fit/2)*2)
                        chain+=[f'scale={cw}:{ch}:flags=bicubic','setsar=1','format=rgba']
                        if c['id'] in rgb_video:
                            # Apply after the normal YUV-to-RGBA resize so the
                            # unmasked RGB bytes are identical to the normal path.
                            for recipe in adjust:chain+=adjustment_layers.filters(recipe)
                        for fx_no,fx in enumerate([*c.get('effects',[]),None]):
                            # Source effects come first, then the LUT of the clip, then its own effects.
                            if fx_no==c.get('sourceEffectCount',0) and c.get('lutId'):
                                lut=DATA/'luts'/(c['lutId']+'.cube')
                                chain += [f"lut3d=file={localpath(lut)}:interp=trilinear",'format=rgba']
                            if fx is None or not fx['enabled']:continue
                            if fx['type'] in FEATURES.effects:
                                chain=FEATURES.apply_effect(chain,fx,SimpleNamespace(graph=graph,add_input=add_input,tag=f'feature{i}_{fx_no}',
                                    width=cw,height=ch,canvas=(w,h),fps=fps,start=0 if static_effect or static_refined_mask else start,
                                    duration=d,frames=1 if static_effect or static_refined_mask else count,kind=kind,clip=c,temp=temp,localpath=localpath))
                                continue
                            if mosaic_effect.active(fx):
                                mosaic_pixels+=cw*ch*(1 if kind=='image' else max(1,round(d*fps)))
                                if mosaic_pixels>mosaic_effect.MAX_PIXELS:raise ValueError(mosaic_effect.BUDGET)
                                prefix=f'mosaic{i}_{fx_no}'
                                graph.append(','.join(chain)+f'[{prefix}_before]')
                                sections,label=mosaic_effect.filters(f'{prefix}_before',prefix,fx,cw,ch)
                                graph.extend(sections)
                                chain=[f'[{label}]format=rgba']
                            if highlight_glow.active(fx):
                                glow_pixels+=cw*ch*(1 if kind=='image' else max(1,math.ceil(d*fps)))
                                if glow_pixels>highlight_glow.MAX_PIXELS:raise ValueError(highlight_glow.BUDGET)
                                prefix=f'glow{i}_{fx_no}'
                                graph.append(','.join(chain)+f'[{prefix}_before]')
                                sections,label=highlight_glow.filters(f'{prefix}_before',prefix,fx,cw,ch)
                                graph.extend(sections)
                                chain=[f'[{label}]format=rgba']
                            if noise_grain.active(fx):
                                grain_pixels+=cw*ch*(1 if kind=='image' else max(1,math.ceil(d*fps)))
                                if grain_pixels>noise_grain.MAX_PIXELS:raise ValueError(noise_grain.BUDGET)
                                chain+=noise_grain.filters(fx,fps=fps,start=start)
                            if vignette_active(fx):
                                vignette_pixels+=vignette_cost(c,a,fps,d,cw,ch,static_effect or static_refined_mask)
                                if vignette_pixels>VIGNETTE_PIXEL_BUDGET:
                                    raise ValueError('비네팅 효과의 출력 한도를 넘었어요. 길이, 해상도 또는 효과 수를 줄이세요.')
                                tag=f'vignette{i}_{fx_no}'
                                graph.append(','.join(chain)+f',format=rgba,split[{tag}_work][{tag}_keep]')
                                graph.append(f'[{tag}_keep]alphaextract[{tag}_alpha]')
                                graph.append(f'[{tag}_work]{vignette_filter(fx)},format=rgba[{tag}_rgb]')
                                chain=[f'[{tag}_rgb][{tag}_alpha]alphamerge,format=rgba']
                            if fx['type']==BINARY_THRESHOLD:
                                binary_pixels+=cw*ch*(1 if kind=='image' else max(1,math.ceil(d*fps)))
                                if binary_pixels>BINARY_PIXEL_BUDGET:
                                    raise ValueError('흑백 임계값 효과의 출력 한도를 넘었어요. 길이, 해상도 또는 효과 수를 줄이세요.')
                                tag=f'binary{i}_{fx_no}'
                                graph.append(','.join(chain)+f',format=rgba,split[{tag}_work][{tag}_keep]')
                                graph.append(f'[{tag}_keep]alphaextract[{tag}_alpha]')
                                graph.append(f'[{tag}_work]{binary_threshold_filter(fx)},format=rgba[{tag}_rgb]')
                                chain=[f'[{tag}_rgb][{tag}_alpha]alphamerge,format=rgba']
                            if rgb_route_active(fx):chain.append(rgb_route_filter(fx))
                            if fx['type'] in MIRROR_EFFECTS:chain.append(MIRROR_EFFECTS[fx['type']])
                            if photo_filters.active(fx):
                                photo_pixels+=cw*ch*(1 if kind=='image' else max(1,math.ceil(d*fps)))
                                if photo_pixels>photo_filters.MAX_PIXELS:raise ValueError(photo_filters.BUDGET)
                                chain+=photo_filters.filters(fx['type'])
                            if lens_warp.active(fx):
                                lens_pixels+=cw*ch*(1 if kind=='image' else max(1,math.ceil(d*fps)))
                                if lens_pixels>lens_warp.MAX_PIXELS:raise ValueError(lens_warp.BUDGET)
                                chain+=lens_warp.filter_chain(fx)
                            if fx['type']=='gaussianBlur' and (fx['x'] or fx['y']):
                                chain += [f"gblur=sigma={fx['x']:.6f}:sigmaV={fx['y']:.6f}:steps=3"]
                            if fx['type']=='posterize':
                                levels=fx['levels']-1
                                chain += ['lutrgb=' + ':'.join(f"{k}='floor(val/255*{levels}+0.5)*255/{levels}'" for k in 'rgb')]
                            if fx['type']=='sharpen' and fx['amount']:
                                chain += [sharpen_filter(fx)]
                            if fx['type']=='chromaKey':
                                chain += [chroma_key_filter(fx)]
                            if sdr_grade.active(fx):
                                cube=sdr_grade.get_cube(fx,temp,grade_luts)
                                chain += [f"lut3d=file={localpath(cube)}:interp=trilinear",'format=rgba']
                            if color_curves.active(fx):
                                cube=color_curves.get_cube(fx,temp,curve_luts)
                                chain += [f"lut3d=file={localpath(cube)}:interp=trilinear",'format=rgba']
                            if sampled_blur.active(fx):
                                blur=sampled_blur.plan(fx,cw,ch)
                                blur_samples+=blur.samples_per_frame*(1 if kind=='image' else max(1,round(d*fps)))
                                if blur_samples>sampled_blur.MAX_SAMPLES:
                                    raise ValueError('방향·방사형 블러 계산량이 너무 커요. 효과가 걸린 클립 길이, 개수 또는 해상도를 줄이세요.')
                                chain += blur.filters
                        if soft_focus_keys:
                            soft_focus_pixel_frames+=cw*ch*max(1,math.ceil(d*fps))
                            if soft_focus_pixel_frames>MAX_SOFT_FOCUS_PIXEL_FRAMES:
                                raise ValueError('소프트 블러 키프레임의 출력 계산량이 너무 커요. 해상도, 길이 또는 대상 클립 수를 줄이세요.')
                            chain.append(animated_soft_focus_filter(soft_focus_keys,start,d))
                        if c['id'] in matte_sources:
                            aid=matte_sources[c['id']]
                            _,mpath=isolated_assets[aid] if isolated_assets is not None else read_asset(aid)
                            if mpath.suffix.lower()!='.png' or isolated_assets is not None:
                                raise ValueError(track_matte.ERROR)
                            matte_input=nxt;nxt+=1
                            args+=file_input('.png')+['-framerate',str(fps),'-i',str(mpath)]
                            begin=0 if static_effect or static_refined_mask else start
                            coverage=track_matte.mask_filter(c['trackMatte']['mode'],cw,ch,begin)
                            graph.extend([
                                ','.join(chain)+f',format=rgba,split=2[mtbase{i}][mtin{i}]',
                                f'[mtin{i}]alphaextract[mtalpha{i}]',
                                f'[{matte_input}:v]{coverage}[mtcoverage{i}]',
                                f'[mtalpha{i}][mtcoverage{i}]blend=all_mode=multiply:repeatlast=1[mtproduct{i}]',
                                f'[mtbase{i}][mtproduct{i}]alphamerge[mtout{i}]'])
                            chain=[f'[mtout{i}]format=rgba']
                        if static_effect and not static_refined_mask:
                            # Process a still image once, before timed masks, fades and transforms.
                            chain += ['loop=loop=-1:size=1:start=0',f'trim=duration={d:.6f}',f'setpts=round(N/({fps}*TB)+{start:.6f}/TB)']
                        brightness_keys=c.get('transformKeys',{}).get('brightness')
                        saturation_keys=c.get('transformKeys',{}).get('saturation')
                        dynamic_color=[]
                        defer_color=static_refined_mask and bool(brightness_keys or saturation_keys)
                        brightness_pixel_frames+=cw*ch*max(1,round(d*fps))*(bool(brightness_keys)+bool(saturation_keys))
                        if brightness_pixel_frames>MAX_BRIGHTNESS_PIXEL_FRAMES:
                            raise ValueError('밝기·채도 키프레임의 출력 계산량이 너무 커요. 해상도, 길이 또는 대상 클립 수를 줄이세요.')
                        if brightness_keys:
                            (dynamic_color if defer_color else chain).append(animated_brightness_filter(brightness_keys,start,d))
                        elif c['brightness']:
                            factor=1+c['brightness']
                            chain+=[f'colorchannelmixer=rr={factor}:gg={factor}:bb={factor}']
                        if any(c[k] for k in ('cropLeft','cropRight','cropTop','cropBottom')):
                            l,r=(round(c[k]*cw) for k in ('cropLeft','cropRight'))
                            t,b=(round(c[k]*ch) for k in ('cropTop','cropBottom'))
                            l=min(l,cw-1);r=min(r,cw-l-1);t=min(t,ch-1);b=min(b,ch-t-1)
                            chain += [f'crop={cw-l-r}:{ch-t-b}:{l}:{t}:exact=1',f'pad={cw}:{ch}:{l}:{t}:color=black@0']
                        color_chain=dynamic_color if defer_color else chain
                        con,sat=c['contrast'],c['saturation']
                        if saturation_keys:
                            color_chain.append(animated_saturation_filter(saturation_keys,start,d))
                        elif sat!=1:
                            terms=[]
                            for dst in 'rgb':
                                for src_ch,val in zip('rgb',(.213,.715,.072)):
                                    co=val*(1-sat)+(sat if dst==src_ch else 0)
                                    terms.append(f"{dst}{src_ch}={co:.8f}")
                            color_chain += ['colorchannelmixer=' + ':'.join(terms)]
                        if con!=1:
                            color_chain += ['lutrgb=' + ':'.join(f"{k}='(val-128)*{con:.6f}+128'" for k in 'rgb')]
                        if c.get('maskCompound'):
                            matte=temp/f'compound-mask-{i}.png'
                            mask_compound.write_png(matte,c['maskCompound'],cw,ch)
                            matte_input=nxt;nxt+=1
                            args+=file_input('.png')+['-framerate',str(fps),'-i',str(matte)]
                            begin=0 if static_refined_mask else start
                            graph.extend([
                                ','.join(chain)+f',format=rgba,split=2[cmrgb{i}][cmin{i}]',
                                f'[cmin{i}]alphaextract[cma{i}]',
                                f'[{matte_input}:v]format=gray,setpts=PTS-STARTPTS+{begin:.6f}/TB[cmm{i}]',
                                f'[cma{i}][cmm{i}]blend=all_mode=multiply[cmproduct{i}]',
                                f'[cmrgb{i}][cmproduct{i}]alphamerge[cmout{i}]'])
                            chain=[f'[cmout{i}]format=rgba']
                        elif c['maskShape']!='none':
                            mx,my=f"{c['maskX']:.6f}",f"{c['maskY']:.6f}"
                            polygon_shift=None;source_clock=None
                            if c.get('maskKeys') and c['maskShape'] in ('rectangle','ellipse','polygon'):
                                mx,my=overlay_position(c['maskKeys'],start,d)
                                if speed_curve or c.get('maskSourceSpan'):
                                    if not clip_retime.curve_mask(c):raise ValueError(clip_retime.CURVE_CONFLICT)
                                    similarity_pixels+=cw*ch*round(d*fps)
                                    if similarity_pixels>clip_retime.CURVE_MASK_PIXELS:raise ValueError(clip_retime.CURVE_LIMIT)
                                    source_clock=(clip_retime.curve_source_clock(c,fps) if speed_curve else clip_retime.step_mask_clock(c,fps))
                                clock='ld(6)' if source_clock else 'T'
                                mx=re.sub(r'\bt\b',clock,mx).replace('main_w','1').replace('overlay_w','0')
                                my=re.sub(r'\bt\b',clock,my).replace('main_h','1').replace('overlay_h','0')
                                if c['maskShape']=='polygon':
                                    origin=c['maskKeys'][0]
                                    polygon_shift=(f'({mx})-{origin["x"]:.12f}',f'({my})-{origin["y"]:.12f}')
                            mx,my=mask_frame_edits.expressions(c.get('maskFrameEdits'),start,fps,mx,my)
                            dx=f"((X+.5)/W-{mx})/{c['maskWidth']/2:.6f}"
                            dy=f"((Y+.5)/H-{my})/{c['maskHeight']/2:.6f}"
                            shape=f"lte(pow({dx},2)+pow({dy},2),1)" if c['maskShape']=='ellipse' else f"lte(max(abs({dx}),abs({dy})),1)"
                            if c['maskShape']=='polygon':
                                edges=[]
                                pts=c['maskPath']
                                polygon_x,polygon_y=('ld(8)/W','ld(9)/H') if polygon_shift else ('(X+.5)/W','(Y+.5)/H')
                                for (x0,y0),(x1,y1) in zip(pts,pts[1:]+pts[:1]):
                                    if abs(y1-y0)<.0000001:continue
                                    y=f'({polygon_y}-{y0:.8f})'
                                    crossing=f'lt({polygon_x},{x0:.8f}+{y}*{(x1-x0)/(y1-y0):.8f})'
                                    edges.append(f'gte({polygon_y},{min(y0,y1):.8f})*lt({polygon_y},{max(y0,y1):.8f})*{crossing}')
                                shape=f"mod({'+'.join(edges)},2)" if edges else '0'
                            keys=c.get('maskSimilarity')
                            if keys:
                                similarity_pixels+=cw*ch*max(1,round(d*fps))
                                if similarity_pixels>mask_similarity.MAX_RENDER_PIXELS:
                                    raise ValueError('회전·크기 마스크 추적의 출력 계산량이 너무 커요. 해상도, 추적 클립 수 또는 길이를 줄이세요.')
                            geometry=mask_similarity.alpha_coordinates(keys,start,d,mx,my) if keys else None
                            chain += [alpha_filter(c,mx,my,shape,geometry,polygon_shift,source_clock)]
                        if static_refined_mask:
                            # Cache the fully masked still once; fades and transform keyframes remain timed.
                            chain += ['loop=loop=-1:size=1:start=0',f'trim=duration={d:.6f}',f'setpts=round(N/({fps}*TB)+{start:.6f}/TB)']
                        chain.extend(dynamic_color)
                    if c['fadeIn']:
                        chain += [f'fade=t=in:st={start:.6f}:d={c["fadeIn"]:.6f}:alpha=1']
                    if c['fadeOut']:
                        chain += [f'fade=t=out:st={start+d-c["fadeOut"]:.6f}:d={c["fadeOut"]:.6f}:alpha=1']
                    chain += build_transform_filters(c,start,d,w if kind=='text' else cw,h if kind=='text' else ch)
                    chain[-1]+=f'[clip{i}]'
                    graph.append(','.join(chain))
                    x0=c['x'];x1=c['endX'] if c['endX'] is not None else x0
                    y0=c['y'];y1=c['endY'] if c['endY'] is not None else y0
                    x=f'(main_w*({x0:.6f}+({x1-x0:.6f})*clip((t-{start:.6f})/{d:.6f},0,1))-overlay_w/2)'
                    y=f'(main_h*({y0:.6f}+({y1-y0:.6f})*clip((t-{start:.6f})/{d:.6f},0,1))-overlay_h/2)'
                    if c.get('motionKeys'):x,y=overlay_position(c['motionKeys'],start,d,stabilize_linear=linear_still and exact_still)
                    # Eligible overlays all have the CFR canvas as their main
                    # input. A half-open frame interval includes the first frame
                    # and cannot accidentally include or exclude a cut boundary
                    # by rounding its fractional seconds (e.g. frame 2 at 30fps).
                    # Seconds rounded to six digits can lie behind the frame they mean (2/30 -> 0.066667), which
                    # dropped the first frame of the clip.  A window that opens a hair early shows exactly its frames.
                    visible_at,visible_until=start-1e-5,start+d-1e-5
                    visibility=f"gte(t,{visible_at:.9f})*lt(t,{visible_until:.9f})"
                    if exact_bounds:
                        visibility=f"gte(n,{first})*lt(n,{first+count})"
                        if leading and not layers.holds(c):visibility=f"gte(n,{first-leading})*lt(n,{first+count-leading})"
                    overlay_line=f'[{visual}][clip{i}]overlay=x={quote_graph(x)}:y={quote_graph(y)}:enable={quote_graph(visibility)}:eof_action=pass:repeatlast=0:format=auto[v{i}]'
                    if transparent:
                        # Keep straight alpha across layers. A forced RGB output here would flatten the backdrop.
                        overlay_line=overlay_line.removesuffix(f'[v{i}]')+f':alpha=straight[v{i}]'
                    transition=active_transition(c,enabled)
                    if transition and (sequence or transition['kind'] in SPATIAL or transition['kind']==MATCH) and region and (
                            start>=region[1]/fps or start+transition['duration']<=region[0]/fps):
                        transition=None
                    if sequence and transition and not transition['kind'].startswith('wipe'):
                        raise ValueError(png_sequence.msg(export_format,png_sequence.UNSUPPORTED))
                    if transition and transition['kind'] in SPATIAL:
                        if transparent:raise ValueError('투명 MOV는 푸시·슬라이드 전환을 지원하지 않아요. 불투명 형식을 선택하세요.')
                        if has_lower_visual(c,transition,enabled,ts):
                            raise ValueError('푸시·슬라이드 전환과 아래 영상 트랙이 겹쳐요. 아래 트랙을 숨기거나 전환을 바꾸세요.')
                    if layers.holds(c) and not (transparent and transition and not transition['kind'].startswith('wipe')):
                        layers.place(i,c,transition,x,y,visibility)
                    elif transition and transition['kind'] in SPATIAL:
                        parts,visual=wrap_spatial_transition(visual,i,c,transition,x,y)
                        graph.extend(parts)
                    elif transition and transition['kind']==MATCH:
                        parts,visual=wrap_motion_match(visual,overlay_line,i,transition,start)
                        graph.extend(parts)
                    elif transition:
                        parts,visual=wrap_transition(visual,overlay_line,i,transition,start,transparent=transparent)
                        graph.extend(parts)
                    elif c.get('blendMode'):
                        clear=nxt;nxt+=1
                        args+=['-f','lavfi','-i',f'color=c=black@0:s={w}x{h}:r={fps}:d={duration:.6f},format=rgba']
                        front=(overlay_line.replace(f'[{visual}][clip{i}]',f'[{clear}:v][clip{i}]',1)
                               .removesuffix(f'[v{i}]').removesuffix(':alpha=straight')+f':alpha=straight[gbfront{i}]')
                        graph.append(front)
                        graph.extend(graphic_blend.render_filters(visual,i,c['blendMode'],start,d,transparent))
                        visual=f'v{i}'
                    else:
                        graph.append(overlay_line)
                        visual=f'v{i}'
                if not sequence and c.get('curveAudio') and volume>0:
                    step=curve_audio.RATE//fps
                    n=count*step
                    curve_audio_samples+=n
                    if curve_audio_samples>curve_audio.MAX_RENDER_SAMPLES:
                        raise ValueError('곡선 소리는 한 번에 총 12초까지 내보낼 수 있어요.')
                    raw_audio=temp/f'curve-audio-{i}.f32'
                    if not curve_audio.render(FFMPEG,path,file_input(path.suffix.lower()),raw_audio,
                            round(source*fps)*step,n,clip_retime.curve_start(c['speedCurve']),lambda:progress(),
                            lambda cmd:run_staged_reader(token,cmd,6,False,curve_audio.ERROR)):return
                    index=nxt;nxt+=1
                    args+=['-f','f32le','-ar','48000','-ac','2','-i',str(raw_audio)]
                    graph.append(f'[{index}:a]asetpts=N/SR/TB{FEATURES.clip_audio_prefix(c)},adelay={first*step}S:all=1,volume={volume:.6f}[a{i}]')
                    if stems and stems.master_reference:
                        graph.append(f'[a{i}]asplit=2[stema{i}][mastera{i}]')
                        stem_labels[c['trackId']].append(f'stema{i}')
                        aud.append(f'mastera{i}')
                    else:
                        (stem_labels[c['trackId']] if stems else aud).append(f'a{i}')
                if (not sequence and c.get('reverseAudio') and volume>0):
                    # Decode from stream zero (no AAC seek/priming guess); cap
                    # the input at the exact source out plus decoder context.
                    source_frame=round(source*fps)
                    index=nxt;nxt+=1
                    args+=file_input(path.suffix.lower())+['-vn','-t',f'{source+d+.05:.6f}','-i',str(path)]
                    reverse_audio=clip_retime.reverse_audio_filter(source_frame,count,first,fps)
                    graph.append(f'[{index}:a]{reverse_audio}{FEATURES.clip_audio_prefix(c)},volume={volume:.6f}[a{i}]')
                    if stems and stems.master_reference:
                        graph.append(f'[a{i}]asplit=2[stema{i}][mastera{i}]')
                        stem_labels[c['trackId']].append(f'stema{i}')
                        aud.append(f'mastera{i}')
                    else:
                        (stem_labels[c['trackId']] if stems else aud).append(f'a{i}')
                if not sequence and j is not None and a['hasAudio'] and kind in ('audio','video') and volume>0 and not c.get('audioDetached') and hold is None and not reversed_video and not speed_curve:
                    audio_index=j
                    if native_aac_end is not None and not native_pcm_input:
                        audio_index=nxt;nxt+=1
                        args+=file_input(path.suffix.lower())+['-enable_drefs','0','-use_absolute_path','0',
                            *(['-c:a','aac'] if isolated_assets is not None else []),'-vn','-t',f'{source+d+.12:.6f}','-i',str(path)]
                    fx=FEATURES.clip_audio_prefix(c)+audio_fx.filter_suffix(c.get('audioFX'))+FEATURES.clip_audio_suffix(c)
                    fades=''
                    if c['audioFadeIn']: fades+=f",afade=t=in:st=0:d={c['audioFadeIn']:.6f}"
                    if c['audioFadeOut']: fades+=f",afade=t=out:st={d-c['audioFadeOut']:.6f}:d={c['audioFadeOut']:.6f}"
                    overlap_fades=crossfades.get(c['id'],[])
                    fades+=audio_crossfade.filter_suffix(overlap_fades)
                    delay=f'{round(start*48000)}S' if overlap_fades or native_webm_cut or native_pcm_input or native_aac_end is not None or native_wav_trim is not None else str(round(start*1000))
                    tempo=(f'atrim=duration={d*rate/100:.6f},asetpts=PTS-STARTPTS,atempo={rate/100:.2f},apad,' if rate!=100 else '')
                    trim_source=(f'atrim=start_sample={round(source*48000)},asetpts=PTS-STARTPTS,' if native_webm_cut else
                                 f'atrim=start={preroll:.6f},asetpts=PTS-STARTPTS,' if preroll else '')
                    trim_duration=f'atrim=duration={d:.6f},asetpts=PTS-STARTPTS,'
                    if native_pcm_input:
                        trim_source=webm_clock.audio_trim(round(source*fps),count,fps)
                        trim_duration=''
                    if native_aac_end is not None:
                        sample_in=round(source*48000)
                        sample_out=min(native_aac_end,round((round(source*fps)+count)*48000/fps))
                        trim_source=f'atrim=start_sample={sample_in}:end_sample={sample_out},asetpts=N/SR/TB,'
                        trim_duration=''
                    if native_wav_trim is not None:
                        trim_source=f'atrim=end_sample={native_wav_trim[1]},asetpts=N/SR/TB,'
                        trim_duration=''
                    graph.append(f'[{audio_index}:a]{trim_source}{tempo}{trim_duration}aformat=sample_rates=48000:channel_layouts=stereo{fx}{fades},adelay={delay}:all=1,volume={volume:.6f}[a{i}]')
                    if stems and stems.master_reference:
                        graph.append(f'[a{i}]asplit=2[stema{i}][mastera{i}]')
                        stem_labels[c['trackId']].append(f'stema{i}')
                        aud.append(f'mastera{i}')
                    else:
                        (stem_labels[c['trackId']] if stems else aud).append(f'a{i}')
            visual=layers.advance(None,visual)
            if buses.buses:
                aud=[aud[0],*buses.mix(graph,aud[1:],enabled,duration,'bus')]
                stem_labels={track:buses.mix(graph,labels,enabled,duration,f'stembus{ts[track]}x') for track,labels in stem_labels.items()}
            vtrim=atrim=''
            if region:
                vtrim=f'trim=start_frame={region[0]}:end_frame={region[1]},setpts=PTS-STARTPTS,'
                # A programme stage may put the dropped leading frames back, so a cached preview is cut by time.
                if leading:vtrim=f'trim=start={(region[0]-.25)/fps:.9f}:end={(region[1]-.25)/fps:.9f},setpts=PTS-STARTPTS,'
                start_sample=round(region[0]*48000/fps)
                end_sample=round(region[1]*48000/fps)
                atrim=f',atrim=start_sample={start_sample}:end_sample={end_sample},asetpts=PTS-STARTPTS'
            if not audio_only:
                visual=FEATURES.finish_video(project,visual,SimpleNamespace(graph=graph,add_input=add_input,tag='featuretail',
                    width=w,height=h,canvas=(w,h),fps=fps,start=0,duration=duration,frames=round(duration*fps),kind='program',
                    clip=None,temp=temp,localpath=localpath,transparent=transparent,region=region))
                graph.append(f'[{visual}]{vtrim}{cadence}{sizing}format={pixel_format}[outv]')
            if stems:
                audio_stems.append_mix(graph,stems,stem_labels,aud[1:],atrim,FEATURES.finish_audio(project))
            elif not sequence:
                graph.append(''.join(f'[{x}]' for x in aud)+f'amix=inputs={len(aud)}:duration=first:normalize=0,{FEATURES.finish_audio(project)}alimiter=limit=.97:latency=1{atrim}[outa]')
            filters=temp/'filters.txt'
            filters.write_text(';'.join(graph),encoding='utf-8')
            args+=['-/filter_complex',str(filters)]
            if not audio_only:args+=['-map','[outv]']
            if preview is not None:args=preview.command(args)
            elif sequence:
                codec, options=sequence.codec
                args+=['-an','-frames:v',str(sequence.count),'-c:v',codec,'-threads','2',
                       *options,'-fps_mode','passthrough','-start_number',str(sequence.start),
                       '-f','image2',str(frames/('frame_%08d.'+codec))]
            elif stems:
                for i,t in enumerate(stems.stems):
                    args+=['-map',f'[stemout{i}]',*codec_args,str(temp/t.filename)]
                if stems.master_reference:
                    args+=['-map','[masterout]','-t',f'{effective:.6f}',*audio_stems.MASTER_CODEC,str(temp/audio_stems.MASTER_FILENAME)]
            else:
                args+=['-map','[outa]','-t',f'{effective:.6f}',
                       *([] if audio_only else ['-r',str(output_fps or fps)]),*codec_args,*output_cadence.container_args(output_fps),*authored_args,str(result)]
            with (temp/'ffmpeg.log').open('w+b') as log, subprocess.Popen(args,stdout=subprocess.PIPE,stderr=log,text=True) as proc:
                with LOCK:
                    already_cancelled=TASKS[token]['state']=='cancelled'
                    if not already_cancelled:ACTIVE_RENDER[token]=proc
                if already_cancelled:
                    with contextlib.suppress(ProcessLookupError):proc.terminate()
                    return
                timer=threading.Timer(ISOLATED_RENDER_WALL_SECONDS if isolated_assets is not None else 120 if stems or measure_program else ORDINARY_RENDER_WALL_SECONDS,proc.kill);timer.daemon=True;timer.start()
                try:
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        if preview is not None and line.startswith('progress=') and not preview.collect():proc.terminate()
                        if sequence:
                            if line.startswith('frame='):
                                n=number(line.split('=',1)[-1].strip(),0,0,sequence.count)
                                progress(percent=min(94,round(n/sequence.count*94)))
                        elif line.startswith('out_time_us='):
                            us=number(line.split('=',1)[-1].strip(),0,0,effective*1e6)
                            progress(percent=max(0,min(90 if stems else 98,round(us/1e6/effective*100))))
                    code=proc.wait()
                finally:
                    timer.cancel()
                    with LOCK:ACTIVE_RENDER.pop(token,None)
                FEATURES.tell_render('encoded',token,args,temp/'ffmpeg.log',code)
                with LOCK:
                    if TASKS[token]['state']=='cancelled':return
                if code or not sequence and not stems and preview is None and (not result.is_file() or result.stat().st_size<1000):
                    log.seek(0); details=log.read(1800).decode('utf-8','replace')
                    raise ValueError('FFmpeg 내보내기 실패: '+details.strip())
                if preview is not None:
                    preview.collect(final=True)
                    progress(state='complete',percent=100)
                    return
                if sequence:
                    if not progress(percent=94,phase='packaging'):return
                    if not png_sequence.pack(frames,result,sequence,lambda percent:progress(percent=percent)):return
                if measure_track is not None:
                    if not progress(percent=98,phase='programLoudness'):return
                    track=stems.stems[0]
                    report=program_loudness.scan(executable,FFPROBE,temp/track.filename,
                        (stems.start_sample,stems.end_sample),lambda args,seconds,stderr:
                        run_staged_reader(token,args,seconds,stderr,program_loudness.ERROR),floating=True)
                    if report is not None:
                        progress(state='complete',percent=100,
                                 programLoudness={**report,'trackId':track.track_id,'trackName':track.name,'routing':track.routing})
                    return
                if stems:
                    if not progress(percent=90,phase='audioPackaging'):return
                    if not audio_stems.pack(FFPROBE,temp,result,stems,
                                            lambda pct:progress(percent=pct),
                                            lambda args: run_staged_reader(token,args,4,False,audio_stems.OUTPUT)):return
                if measure_program:
                    if not progress(percent=98,phase='programLoudness'):return
                    report=program_loudness.scan(executable,FFPROBE,result,loudness_span,lambda args,seconds,stderr:
                        run_staged_reader(token,args,seconds,stderr,program_loudness.ERROR))
                    if report is not None:progress(state='complete',percent=100,programLoudness=report)
                    return
                if loudness_target is not None:
                    def loudness_stage(stage,args):
                        status=loudness_export.STAGES[stage]
                        if not progress(percent=status,phase=stage):raise ValueError(loudness_export.CANCELLED)
                        with (temp/'loudness.log').open('w+b') as stages:
                            with LOCK:
                                if TASKS[token]['state']=='cancelled':raise ValueError(loudness_export.CANCELLED)
                                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=stages)
                                ACTIVE_RENDER[token]=proc
                            try:
                                try:code=proc.wait(timeout=ISOLATED_RENDER_WALL_SECONDS if isolated_assets is not None else 600)
                                except subprocess.TimeoutExpired:
                                    proc.kill();proc.wait();raise ValueError(loudness_export.DID_NOT_COMPLETE)
                            finally:
                                with LOCK:ACTIVE_RENDER.pop(token,None)
                            stages.seek(max(0,stages.tell()-32768))
                            log_tail=stages.read().decode('utf-8','replace')
                        if code:raise ValueError(loudness_export.DID_NOT_COMPLETE)
                        return log_tail
                    normalized=temp/('normalized'+extension)
                    loudness_export.apply(executable,result,normalized,loudness_target,loudness_peak,loudness_stage,
                                          aac_kbps=(rates[1] or 192) if rates else 192,
                                          **({'authored_project':project} if authored_args else {}))
                    result=normalized
                if export_format==flac_export.PRESET:
                    with result.open('rb') as candidate:flac_export.verify_streaminfo(candidate.read(42),flac_export.expected_samples(selected_ticks,fps))
                if authored_args:
                    observed=run_staged_reader(token,project_authored_metadata.probe_args(FFPROBE,result),5,False,project_authored_metadata.VERIFY)
                    if observed is None:return
                    project_authored_metadata.verify(observed,project)
                if private_result is not None:
                    # A controlled file in the caller's private staging directory.
                    # The caller publishes separately through its pinned output fd.
                    if result.stat().st_size>16*1024**2:raise ValueError('isolated output size limit')
                    shutil.move(result,private_result)
                    progress(state='complete',percent=100,size=private_result.stat().st_size)
                    return
                format_label=' · audio-stems' if stems else ' · '+sequence.codec[0].upper()+' sequence' if sequence else ' · 4444 Alpha' if transparent else ' · HEVC' if export_format=='hevc' else ''
                title=slug(project['name'])
                if sequence or stems:
                    title=title.encode('utf-8')[:150].decode('utf-8','ignore').rstrip(' .') or 'PNG'
                filename=title+format_label+(' · range' if region else '')+' · '+time.strftime('%Y%m%d-%H%M%S')+'-'+(token if sequence or stems else token[:6])+extension
                output=EXPORTS/filename
                with LOCK:
                    if TASKS[token]['state']=='cancelled':return
                    if sequence:png_sequence.publish(result,output,export_format)
                    elif stems:os.replace(result,output)
                    else:shutil.move(result,output)
                    TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                                        size=output.stat().st_size,encoderCodec=observed_codec,encoderPath=observed_path,
                                        **FEATURES.publish_companions(output,companions))
    except Exception as e:
        progress(state='failed', error=str(e)[:1900])

def render_rec709_trim_crop(project,spec,token):
    progress=lambda **values:update_task(token,**values)
    if not progress(state='rendering',percent=0):return
    try:
        paths=[]; sounds=[]; count=0; checked={}
        for aid,_,length,native,_ in spec:
            if aid not in checked:
                _,source=read_asset(aid)
                base=(aid,rec709_trim_crop.FPS,native,rec709_trim_crop.DIMS)
                checked[aid]=(source,rec709_export.verify(source,base,FFPROBE,file_input))
            source,sound=checked[aid]
            paths.append(source);sounds.append(sound);count+=length
        audio=rec709_trim_crop.common_audio(sounds)
        with tempfile.TemporaryDirectory(prefix='cut-rec709-trim-',dir=DATA) as work:
            result=Path(work)/'rec709.mp4'
            args=rec709_trim_crop.command(FFMPEG,paths,result,spec,audio,file_input)
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                ACTIVE_RENDER[token]=proc
            try:
                try:rc=proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait();raise ValueError(rec709_export.OUTPUT) from None
            finally:
                with LOCK:ACTIVE_RENDER.pop(token,None)
            if not progress(percent=75):return
            check=(spec[0][0],rec709_trim_crop.FPS,count,rec709_trim_crop.DIMS)
            if rc or rec709_export.verify(result,check,FFPROBE,file_input)!=audio:
                raise ValueError(rec709_export.OUTPUT)
            title=slug(project['name']).encode('utf-8')[:140].decode('utf-8','ignore').rstrip(' .') or 'Rec.709'
            filename=title+' · Rec.709 trim · '+token[:10]+'.mp4'
            output=EXPORTS/filename
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                os.link(result,output)
                TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                                    size=output.stat().st_size,sourceColor=dict(zip(hdr_color.COLOR_KEYS,hdr_color.SDR)))
    except (ValueError,OSError,KeyError) as exc:
        progress(state='failed',error=str(exc))


def render_rec709_copy(project, spec, token):
    progress=lambda **values: update_task(token,**values)
    if not progress(state='rendering',percent=0):return
    try:
        _,source=read_asset(spec[0])
        audio=rec709_export.verify(source,spec,FFPROBE,file_input)
        if not progress(percent=35):return
        with tempfile.TemporaryDirectory(prefix='cut-rec709-') as directory:
            result=Path(directory)/'copy.mp4'
            args=[FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-xerror','-y',
                  *file_input('.mp4'),'-i',str(source),'-map','0:v:0','-map','0:a:0?',
                  '-c','copy','-movflags','+faststart',str(result)]
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                ACTIVE_RENDER[token]=proc
            try:
                try:rc=proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait();raise ValueError(rec709_export.OUTPUT)
            finally:
                with LOCK:ACTIVE_RENDER.pop(token,None)
            if not progress(percent=75):return
            if rc:raise ValueError(rec709_export.OUTPUT)
            try:
                if rec709_export.verify(result,spec,FFPROBE,file_input)!=audio:
                    raise ValueError(rec709_export.OUTPUT)
            except ValueError as exc:
                raise ValueError(rec709_export.OUTPUT) from exc
            title=slug(project['name']).encode('utf-8')[:140].decode('utf-8','ignore').rstrip(' .') or 'Rec.709'
            filename=title+' · Rec.709 · '+time.strftime('%Y%m%d-%H%M%S')+'-'+token[:8]+'.mp4'
            output=EXPORTS/filename
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                shutil.move(result,output)
                TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                                    size=output.stat().st_size,sourceColor=dict(zip(hdr_color.COLOR_KEYS,hdr_color.SDR)),encoderPath='stream-copy')
    except (ValueError,OSError) as exc:
        progress(state='failed',error=str(exc))


def render_hdr10_copy(project,spec,token,*,trim=False):
    progress=lambda **values:update_task(token,**values)
    if not progress(state='rendering',percent=0):return
    try:
        audio=None
        asset,_=read_asset(spec[0])
        source=hdr10_copy.locate(DATA/hdr10_copy.ROOT,asset)
        info=hdr10_copy.inspect(source,FFPROBE,file_input)
        if info['frames']!=(spec[3] if trim else spec[2]) or info['mastering']!=asset['colorConversion']['mastering']:
            raise ValueError(hdr10_copy.SOURCE)
        if trim:
            _,start,count,_=spec
            expected=hdr10_trim.trimmed_info(info,start,count,allow_audio=True)
            if info['audio']:
                channels=info['audio'][1]
                original_audio=hdr10_trim.decode_pcm(source,FFMPEG,file_input,channels,info['duration'],allow_tail=True)
                step=1600*channels*4
                audio=original_audio[start*step:(start+count)*step]
            decoded=hdr10_trim.decoded_hashes(source,FFMPEG,file_input,start,count)
        else:expected=info
        if not progress(percent=35):return
        with tempfile.TemporaryDirectory(prefix='cut-hdr10-',dir=DATA) as tmp:
            result=Path(tmp)/('proof.mov' if audio is not None else 'proof.mp4')
            pcm=None
            if audio is not None:
                pcm=Path(tmp)/'selected.f32le'
                pcm.write_bytes(audio)
            args=(hdr10_trim.command(FFMPEG,source,result,info,start,count,file_input,pcm) if trim
                  else hdr10_copy.command(FFMPEG,source,result,info,file_input))
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                ACTIVE_RENDER[token]=proc
            try:
                try:rc=proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait();raise ValueError(hdr10_copy.OUTPUT) from None
            finally:
                with LOCK:ACTIVE_RENDER.pop(token,None)
            if not progress(percent=75):return
            if rc:raise ValueError(hdr10_trim.OUTPUT if trim else hdr10_copy.OUTPUT)
            actual=hdr10_copy.inspect(result,FFPROBE,file_input,pcm=audio is not None)
            if audio is not None:
                if (not hdr10_trim.pcm_ok(actual['audio'],info['audio'],expected['duration'])
                        or hdr10_trim.decode_pcm(result,FFMPEG,file_input,channels,expected['duration'])!=audio):
                    raise ValueError(hdr10_trim.OUTPUT)
                # The exact video proof is independent of the PCM muxer.
                actual.update(audio=expected['audio'],audioCodecHash=expected['audioCodecHash'])
            if actual!=expected:raise ValueError(hdr10_trim.OUTPUT if trim else hdr10_copy.OUTPUT)
            if trim and hdr10_trim.decoded_hashes(result,FFMPEG,file_input,0,count)!=decoded:
                raise ValueError(hdr10_trim.OUTPUT)
            if hdr10_copy.digest(source)!=asset['nativeHdr10']['digest']:
                raise ValueError(hdr10_copy.SOURCE)
            title=slug(project['name']).encode('utf-8')[:140].decode('utf-8','ignore').rstrip(' .') or 'HDR10'
            filename=title+(' · HDR10 trim · ' if trim else ' · HDR10 · ')+token[:10]+result.suffix
            output=EXPORTS/filename
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                os.link(result,output)
                TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                   size=output.stat().st_size,sourceColor=dict(zip(hdr_color.COLOR_KEYS,hdr_color.PQ)),
                   mastering=info['mastering'],encoderCodec='hevc',encoderPath='stream-copy')
    except (ValueError,OSError,KeyError) as exc:
        progress(state='failed',error=str(exc))


def render_hdr10_crop(project,spec,token):
    progress=lambda **values:update_task(token,**values)
    if not progress(state='rendering',percent=0):return
    try:
        aid,start,count,native,crop=spec
        asset,_=read_asset(aid)
        source=hdr10_copy.locate(DATA/hdr10_copy.ROOT,asset)
        info=hdr10_copy.inspect(source,FFPROBE,file_input)
        if (info['audio'] is not None or info['frames']!=native or info['mastering']!=asset['colorConversion']['mastering']):
            raise ValueError(hdr10_crop.PROJECT)
        hdr10_crop.chroma(source,FFPROBE,file_input)
        source_pixels=hdr10_crop.raw(source,FFMPEG,file_input,start,count)
        if not progress(percent=30):return
        with tempfile.TemporaryDirectory(prefix='cut-hdr10-crop-',dir=DATA) as work:
            result=Path(work)/'crop.mp4'
            args=hdr10_crop.command(FFMPEG,source,result,spec,info['mastering'],file_input)
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                ACTIVE_RENDER[token]=proc
            try:
                try:rc=proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait();raise ValueError(hdr10_crop.OUTPUT) from None
            finally:
                with LOCK:ACTIVE_RENDER.pop(token,None)
            if not progress(percent=70):return
            if rc:raise ValueError(hdr10_crop.OUTPUT)
            hdr10_crop.chroma(result,FFPROBE,file_input)
            actual=hdr10_copy.inspect(result,FFPROBE,file_input,edited_crop=True)
            master={**info['mastering'],'maxContentNits':0,'maxAverageNits':0}
            duration=Fraction(1,hdr10_copy.FPS)
            if (actual['audio'] is not None or actual['frames']!=count or actual['mastering']!=master
                    or any(pts!=i*duration or dts!=pts or span!=duration
                           for i,(_,pts,dts,span,_) in enumerate(actual['packets']))
                    or not hdr10_crop.exact_crop(source_pixels,hdr10_crop.raw(result,FFMPEG,file_input,0,count),
                                                 count,crop,hdr10_copy.DIMS)
                    or hdr10_copy.digest(source)!=asset['nativeHdr10']['digest']):
                raise ValueError(hdr10_crop.OUTPUT)
            title=slug(project['name']).encode('utf-8')[:140].decode('utf-8','ignore').rstrip(' .') or 'HDR10'
            filename=title+' · HDR10 native crop · '+token[:10]+'.mp4'
            output=EXPORTS/filename
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                os.link(result,output)
                TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                    size=output.stat().st_size,sourceColor=dict(zip(hdr_color.COLOR_KEYS,hdr_color.PQ)),
                    mastering=master,encoderCodec='hevc',encoderPath='software-lossless')
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as exc:
        progress(state='failed',error=hdr10_crop.OUTPUT if isinstance(exc,subprocess.SubprocessError) else str(exc))


def render_hdr10_cuts(project,spec,token):
    progress=lambda **values:update_task(token,**values)
    if not progress(state='rendering',percent=0):return
    def run_command(args):
        with LOCK:
            if TASKS[token]['state']=='cancelled':return False
            proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            ACTIVE_RENDER[token]=proc
        try:
            try:rc=proc.wait(timeout=18)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait();raise ValueError(hdr10_cuts.OUTPUT) from None
            if not progress():return False
            if rc:raise ValueError(hdr10_cuts.OUTPUT)
            return True
        finally:
            with LOCK:ACTIVE_RENDER.pop(token,None)
    try:
        sources={}
        plan=[]
        for aid,start,count,total in spec:
            if aid not in sources:
                asset,_=read_asset(aid)
                path=hdr10_copy.locate(DATA/hdr10_copy.ROOT,asset)
                info=hdr10_copy.inspect(path,FFPROBE,file_input)
                if info['frames']!=total or info['mastering']!=asset['colorConversion']['mastering']:
                    raise ValueError(hdr10_copy.SOURCE)
                sources[aid]=(asset,path,info)
            _,path,info=sources[aid]
            plan.append((path,info,start,count,hdr10_trim.trimmed_info(info,start,count,allow_audio=True)))
        audio=hdr10_cuts.common_audio([row[-1] for row in plan])
        expected=hdr10_cuts.combined_info([row[-1] for row in plan])
        if not progress(percent=20):return
        with tempfile.TemporaryDirectory(prefix='cut-hdr10-cuts-',dir=DATA) as work:
            working=Path(work); names=[]; decoded=[]; pcm_archive={}; pcm_parts=[]
            for index,(path,info,start,count,selected) in enumerate(plan):
                part=working/f'part-{index}.mp4'; names.append(part.name)
                if audio is not None:
                    channels=audio[1]
                    if path not in pcm_archive:
                        pcm_archive[path]=hdr10_trim.decode_pcm(path,FFMPEG,file_input,channels,info['duration'],allow_tail=True)
                    step=1600*channels*4
                    pcm_parts.append(pcm_archive[path][start*step:(start+count)*step])
                    selected={**selected,'audio':None,'audioCodecHash':None,'mux':info['scale']}
                if not run_command(hdr10_trim.command(FFMPEG,path,part,info,start,count,file_input,video_only=True)):return
                if hdr10_copy.inspect(part,FFPROBE,file_input)!=selected:
                    raise ValueError(hdr10_cuts.OUTPUT)
                decoded.extend(hdr10_trim.decoded_hashes(path,FFMPEG,file_input,start,count))
                if not progress(percent=30+15*index):return
            playlist=working/'parts.ffconcat'
            playlist.write_text('ffconcat version 1.0\n'+''.join(f"file '{name}'\n" for name in names),encoding='ascii')
            pcm=None
            if audio is not None:
                pcm=working/'selected.f32le'
                samples=b''.join(pcm_parts)
                if len(samples)!=expected['frames']*step:raise ValueError(hdr10_cuts.OUTPUT)
                pcm.write_bytes(samples)
            result=working/('joined.mov' if pcm is not None else 'joined.mp4')
            if not run_command(hdr10_cuts.command(FFMPEG,playlist,result,expected,pcm,audio[2] if audio else None)):return
            actual=hdr10_copy.inspect(result,FFPROBE,file_input,pcm=pcm is not None)
            if pcm is not None:
                if (not hdr10_trim.pcm_ok(actual['audio'],audio,expected['duration'])
                        or hdr10_trim.decode_pcm(result,FFMPEG,file_input,channels,expected['duration'])!=samples):
                    raise ValueError(hdr10_cuts.OUTPUT)
                actual.update(audio=None,audioCodecHash=None)
            if (actual!=expected
                    or hdr10_trim.decoded_hashes(result,FFMPEG,file_input,0,expected['frames'])!=tuple(decoded)):
                raise ValueError(hdr10_cuts.OUTPUT)
            if any(hdr10_copy.digest(path)!=asset['nativeHdr10']['digest'] for asset,path,_ in sources.values()):
                raise ValueError(hdr10_copy.SOURCE)
            title=slug(project['name']).encode('utf-8')[:140].decode('utf-8','ignore').rstrip(' .') or 'HDR10'
            filename=title+' · HDR10 cuts · '+token[:10]+result.suffix; output=EXPORTS/filename
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                os.link(result,output)
                TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                   size=output.stat().st_size,sourceColor=dict(zip(hdr_color.COLOR_KEYS,hdr_color.PQ)),
                   mastering=expected['mastering'],encoderCodec='hevc',encoderPath='stream-copy')
    except (ValueError,OSError,KeyError) as exc:
        progress(state='failed',error=str(exc))


def render_rec709_hard_cuts(project, spec, token):
    progress=lambda **values: update_task(token,**values)
    if not progress(state='rendering',percent=0):return
    try:
        fps,bounds=spec
        paths=[read_asset(item[0])[1] for item in bounds]
        audio=[rec709_hard_cuts.verify(path,fps,FFMPEG,FFPROBE,file_input,minimum=start+count)
               for path,(_,start,count) in zip(paths,bounds)]
        if audio[0]!=audio[1]:raise ValueError(rec709_hard_cuts.SOURCE)
        if not progress(percent=35):return
        with tempfile.TemporaryDirectory(prefix='cut-rec709-cuts-') as directory:
            result=Path(directory)/'cuts.mov'
            args=rec709_hard_cuts.command(FFMPEG,paths,bounds,fps,audio[0],result,file_input)
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                ACTIVE_RENDER[token]=proc
            try:
                try:rc=proc.wait(timeout=45)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait();raise ValueError(rec709_hard_cuts.FAILED)
            finally:
                with LOCK:ACTIVE_RENDER.pop(token,None)
            if not progress(percent=75):return
            if rc or rec709_hard_cuts.verify(result,fps,FFMPEG,FFPROBE,file_input,output=True,
                                            expected_frames=sum(item[2] for item in bounds))!=audio[0]:
                raise ValueError(rec709_hard_cuts.FAILED)
            title=slug(project['name']).encode('utf-8')[:120].decode('utf-8','ignore').rstrip(' .') or 'Rec.709'
            filename=title+' · Rec.709 cuts · '+token[:12]+'.mov'
            output=EXPORTS/filename
            with LOCK:
                if TASKS[token]['state']=='cancelled':return
                shutil.move(result,output)
                TASKS[token].update(state='complete',percent=100,url='/exports/'+quote(filename),filename=filename,
                                    size=output.stat().st_size,sourceColor=dict(zip(hdr_color.COLOR_KEYS,hdr_color.SDR)),
                                    encoderCodec='libx264',encoderPath='software')
    except (ValueError,OSError) as exc:
        progress(state='failed',error=str(exc))


def quote_graph(s): return "'"+s+"'"

def update_task(token,**values):
    with LOCK:
        if TASKS[token]['state']=='cancelled':return False
        TASKS[token].update(values)
        return True

def run_staged_reader(token,args,timeout,stderr,error):
    """Use the same cancellable child slot as the mix or loudness worker."""
    with LOCK:
        if TASKS[token]['state']=='cancelled':return None
        proc=subprocess.Popen(args,stdout=subprocess.DEVNULL if stderr else subprocess.PIPE,
                              stderr=subprocess.PIPE if stderr else subprocess.DEVNULL,stdin=subprocess.DEVNULL)
        ACTIVE_RENDER[token]=proc
    with proc:
        try:
            try:stdout,errout=proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as err:
                proc.kill()
                proc.communicate()
                raise ValueError(error) from err
            with LOCK:
                if TASKS[token]['state']=='cancelled':return None
            if proc.returncode:raise ValueError(error)
            return errout if stderr else stdout
        finally:
            with LOCK:ACTIVE_RENDER.pop(token,None)


def cancel_render(payload):
    if not isinstance(payload,dict) or not cleanid(payload.get('id')):
        raise ValueError('이 렌더 작업이 없어요.')
    token=payload['id']
    with LOCK:
        job=TASKS.get(token)
        if job is None:raise ValueError('이 렌더 작업이 없어요.')
        if job['state'] not in ('queued','rendering'):return job.copy()
        job['state']='cancelled'
        proc=ACTIVE_RENDER.get(token)
        reply=job.copy()
    if proc is not None:
        # A bounded grace period gives FFmpeg time to close its own pipe before cleanup.
        with contextlib.suppress(ProcessLookupError):proc.terminate()
        def stop_if_needed():
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):proc.kill()
        timer=threading.Timer(2.0,stop_if_needed);timer.daemon=True;timer.start()
    return reply

class LocalServer(ThreadingHTTPServer):
    # The page asks for about 180 scripts at once.  The default queue of 5 can refuse some of them, and the
    # editor then starts without a module.
    request_queue_size=128
    allow_reuse_address=True
    timeout=0.5

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='CutStudio/'+APP_VERSION
    def log_message(self,fmt,*args):
        if os.environ.get('CUT_STUDIO_LOG_HTTP'):super().log_message(fmt,*args)

    def safety(self, html=False):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cache-Control','no-store')
        if html:self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

    def payload(self, status, value):
        b=json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status); self.safety(); self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(b)));self.end_headers()
        if self.command!='HEAD':self.wfile.write(b)

    def authority(self):
        h=self.headers.get('Host','')
        allowed={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        if h not in allowed:return False
        if self.command=='POST':
            origin=self.headers.get('Origin')
            return self.headers.get('X-Cut-Studio')=='local' and (origin is None or origin=='http://'+h)
        return True

    def data(self,max_size):
        n=int(self.headers.get('Content-Length','0'))
        if not 0<n<=max_size:raise ValueError('요청 크기가 허용 범위를 넘어요.')
        b=self.rfile.read(n)
        if len(b)!=n:raise ValueError('전송이 끝나지 않았어요.')
        return b

    def file(self, path, downloadable=False, *, approved_body=None):
        if approved_body is None and (not path.is_file() or path.is_symlink()):
            return self.payload(404,{'error':'파일이 없어요.'})
        size=path.stat().st_size if approved_body is None else len(approved_body)
        lo=0; hi=size-1; code=200
        r=self.headers.get('Range')
        if r:
            m=re.fullmatch(r'bytes=(\d*)-(\d*)',r)
            if not m or not size:return self.payload(416,{'error':'잘못된 범위예요.'})
            a,b=m.groups()
            if a:lo=int(a);hi=min(hi,int(b)) if b else hi
            elif b:lo=max(0,size-int(b))
            else:return self.payload(416,{'error':'잘못된 범위예요.'})
            if lo>hi:return self.payload(416,{'error':'잘못된 범위예요.'})
            code=206
        ext=path.suffix.lower()
        self.send_response(code);self.safety(ext=='.html')
        self.send_header('Content-Type',HANDLED_MIME.get(ext) or mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
        self.send_header('Content-Length',str(hi-lo+1));self.send_header('Accept-Ranges','bytes')
        if code==206:self.send_header('Content-Range',f'bytes {lo}-{hi}/{size}')
        if downloadable:self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(path.name))
        self.end_headers()
        if self.command=='HEAD':return
        if approved_body is not None:
            self.wfile.write(memoryview(approved_body)[lo:hi+1])
            return
        with path.open('rb') as f:
            f.seek(lo); remaining=hi-lo+1
            while remaining:
                b=f.read(min(1024**2,remaining))
                if not b: break
                self.wfile.write(b);remaining-=len(b)

    def do_HEAD(self):self.do_GET()

    def do_GET(self):
        if not self.authority():return self.payload(403,{'error':'루프백에서만 사용할 수 있어요.'})
        pieces=urlsplit(self.path); route=unquote(pieces.path)
        try:
            if route.startswith(studio_features.PREFIX) and FEATURES.dispatch(self,'GET',route,parse_qs(pieces.query,keep_blank_values=True)):return
            if route.startswith(('/api/frei0r-video/','/api/frei0r-video-strict/')):
                strict=route.startswith('/api/frei0r-video-strict/')
                required_digest=None
                if strict:
                    _,_,_,rate,aid,required_digest=route.split('/') if route.count('/')==5 else ('','','','','','')
                    if not re.fullmatch(r'[a-f0-9]{64}',required_digest):
                        return self.payload(422,{'reason':'format'})
                else:
                    _,_,_,rate,aid=route.split('/') if route.count('/')==4 else ('','','','','')
                if not cleanid(aid) or not rate.isascii() or not rate.isdigit() or len(rate)>2:
                    return self.payload(422,{'reason':'format'})
                asset,path=read_asset(aid)
                if _proxy_available(aid) or not frei0r_video.timeline_asset(asset):return self.payload(422,{'reason':'externalVideo'})
                try:body=frei0r_video.timeline_bytes(aid,path,DATA,FFPROBE,FFMPEG,int(rate),required_digest=required_digest)
                except native_tone.ToneError as e:return self.payload(422,{'reason':str(e)})
                except OSError:return self.payload(422,{'reason':'externalUnavailable'})
                return self.file(Path('preview.mp4'),approved_body=body)
            if route.startswith('/api/frei0r-still/'):
                aid=route.removeprefix('/api/frei0r-still/')
                if not cleanid(aid):return self.payload(422,{'reason':'format'})
                asset,path=read_asset(aid)
                if not frei0r_local.still_asset(asset) or path.suffix.lower()!='.png':
                    return self.payload(422,{'reason':'format'})
                try:body=frei0r_local.derive(path,DATA,timeline=True)
                except (native_tone.ToneError,OSError):
                    return self.payload(422,{'reason':'externalUnavailable'})
                self.send_response(200);self.safety()
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Type','image/png')
                self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
                return
            if route=='/api/native-tone-capabilities':
                from frei0r_capability import report
                status=report()
                return self.payload(200,{'available':native_tone.available(),
                                         'externalInvert':status['preflightReady'],
                                         'externalVideoCapability':status})
            if route=='/api/chunk-export-4k-capability':
                return self.payload(200,{'enabled':(os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT_4K')=='1' and os.environ.get('CUT_STUDIO_QA_LOOPBACK_ONLY')=='1' and os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT')!='1' and sys.platform=='darwin')})
            if route=='/api/chunk-export-capability':
                return self.payload(200,{'enabled':os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT')=='1'})
            if route in ('/chunk-export-workbench.html','/chunk-export-workbench.js','/chunk-export-workbench.css'):
                if os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT')!='1':
                    return self.payload(404,{'error':'CHUNK_EXPORT_DISABLED'})
                return self.file(STATIC/route[1:])
            if route=='/api/mask-extent-capability':
                return self.payload(200,{'enabled':os.environ.get('CUT_STUDIO_EXPERIMENTAL_MASK_EXTENT')=='1'})
            if route.startswith('/api/mask-extent/') or route in ('/mask-extent-workbench.html','/mask-extent-workbench.js','/mask-extent-workbench.css'):
                if os.environ.get('CUT_STUDIO_EXPERIMENTAL_MASK_EXTENT')!='1':
                    return self.payload(404,{'error':'MASK_EXTENT_DISABLED'})
                import mask_extent_store
                if route in ('/mask-extent-workbench.html','/mask-extent-workbench.js','/mask-extent-workbench.css'):
                    return self.file(STATIC/route[1:])
                try:
                    if route=='/api/mask-extent/projects':
                        return self.payload(200,{'projects':mask_extent_store.list_projects(DATA)})
                    if match:=re.fullmatch(r'/api/mask-extent/projects/([a-f0-9]{32})',route):
                        return self.payload(200,{'project':mask_extent_store.open_project(DATA,match[1])})
                except (ValueError,OSError):
                    return self.payload(400,{'error':'MASK_EXTENT_PROJECT_UNAVAILABLE'})
                return self.payload(404,{'error':'MASK_EXTENT_ROUTE_UNKNOWN'})
            if route=='/api/fractional-capability':
                return self.payload(200,{'enabled':os.environ.get(fractional_project.MODE)=='1'})
            if os.environ.get(fractional_project.MODE)=='1':
                if route=='/api/fractional/projects':
                    return self.payload(200,{'projects':fractional_project.list_projects(DATA)})
                if route in ('/fractional-workbench.html','/fractional-workbench.js'):
                    return self.file(STATIC/route[1:])
                if match:=re.fullmatch(r'/api/fractional/projects/([a-f0-9]{32})',route):
                    return self.payload(200,{'project':fractional_project.open_project(DATA,match[1])})
            if route=='/':return self.file(STATIC/'index.html')
            if route[1:] in UI_ASSETS:return self.file(STATIC/route[1:])
            if route=='/api/health':return self.payload(200,{'ok':True,'app':'cut-studio-unified','version':APP_VERSION,'build':'editor-tools-197'})
            if route=='/api/assets/fixed-vst3-parameter-gain':
                import fixed_vst3_parameter_local
                return self.payload(200,{'available':fixed_vst3_parameter_local.available()})
            if route=='/api/assets/fixed-vst3-parameter-gain-extended':
                import fixed_vst3_parameter_extended
                import vst3_copy_publish as publication
                retention=publication.retention_status(MEDIA)
                return self.payload(200,{'available':fixed_vst3_parameter_extended.available() and retention['status']=='ready','retention':retention})
            if route=='/api/assets/fixed-vst3-gain':
                import fixed_vst3_local
                return self.payload(200,{'available':fixed_vst3_local.available()})
            if route in ('/api/assets/apple-eq','/api/assets/apple-highpass','/api/assets/apple-dynamics'):
                import apple_au_capability
                return self.payload(200,apple_au_capability.report(route.rsplit('apple-',1)[-1]))
            if route=='/api/retime-capabilities':return self.payload(200,{'motionInterpolation':clip_retime.have_motion_interpolation(FFMPEG)})
            if route=='/api/hardware-diagnostics':
                with LOCK:
                    jobs=[{k:job[k] for k in ('renderFormat','encoderCodec','encoderPath','state') if k in job}
                          for job in TASKS.values()]
                return self.payload(200,hardware_diagnostics.report(FFMPEG,EXPORT_PROFILES,jobs,encode_policy.SOFTWARE_HEVC,encode_policy.H264_HARDWARE))
            if route=='/api/encode-policy':
                q=parse_qs(pieces.query)
                form=q.get('format',['mp4'])[0]
                if form not in EXPORT_PROFILES:raise ValueError('지원하지 않는 내보내기 형식이에요.')
                policy=encode_policy.check_policy(q.get('policy',['auto'])[0])
                found=hardware_diagnostics.build_encoders(FFMPEG)
                return self.payload(200,encode_policy.choose(form,policy,EXPORT_PROFILES[form][2],found).public())
            if route=='/api/title-fonts':return self.payload(200,{'fonts':title_typography.available_fonts()})
            if proof16_match:=re.fullmatch(r'/api/color-proof/([A-Za-z0-9_-]{1,64})/srgb16',route):
                import srgb16_source
                id_=proof16_match.group(1)
                asset,path=read_asset(id_)
                try: output,name=srgb16_source.render(asset,path,FFMPEG)
                except color_proof.ProofError as exc:
                    return self.payload(422,{'reason':str(exc)})
                self.send_response(200);self.safety()
                self.send_header('Content-Type','image/png')
                self.send_header('Content-Disposition','attachment; filename="sRGB16-source-proof.png"')
                self.send_header('X-Cut-Source-ICC',name)
                self.send_header('Content-Length',str(len(output)));self.end_headers()
                if self.command!='HEAD':self.wfile.write(output)
                return
            if proof_match:=re.fullmatch(r'/api/color-proof/([A-Za-z0-9_-]{1,64})(/srgb)?',route):
                id_,mode=proof_match.groups()
                asset,path=read_asset(id_)
                try:
                    if not mode:
                        name,w,h,_=color_proof.source(asset,path)
                        return self.payload(200,{'source':name,'destination':'sRGB','width':w,'height':h})
                    output=color_proof.render(asset,path)
                except color_proof.ProofError as exc:
                    return self.payload(422,{'reason':str(exc)})
                self.send_response(200);self.safety(False)
                self.send_header('Content-Type','image/png')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(output)))
                self.end_headers()
                if self.command!='HEAD':self.wfile.write(output)
                return
            if route=='/api/nested-native/catalog':
                return self.payload(200,nested_project_store.catalog(PROJECTS))
            if route.startswith('/api/nested-native/'):
                payload,_=nested_project_store.open_project(PROJECTS,route.rsplit('/',1)[-1],validate,read_asset)
                return self.payload(200,payload)
            if route=='/api/projects':
                entries=[]
                for p in sorted(PROJECTS.glob('*.cutstudio.json'),key=lambda p:p.stat().st_mtime,reverse=True):
                    with contextlib.suppress(Exception):
                        d=nested_project_store.reject(load(p))
                        from mask_extent_workbench import reject_ordinary
                        reject_ordinary(d);entries.append({'id':d['id'],'name':d['name'],'updated':p.stat().st_mtime})
                return self.payload(200,{'projects':entries})
            if route=='/api/recovery':
                with DRAFT_LOCK:
                    entries=[]
                    for path in sorted((p for p in RECOVERY.glob('*.json') if p.is_file() and not p.is_symlink()),key=lambda p:p.stat().st_mtime,reverse=True)[:100]:
                        with contextlib.suppress(OSError,ValueError,KeyError): entries.append(draft_meta(path))
                return self.payload(200,{'drafts':entries})
            if route.startswith('/api/recovery/'):
                path=draft_path(route.rsplit('/',1)[-1])
                with DRAFT_LOCK: d=load(path)
                return self.payload(200,{'project':validate(d['project'],allow_clip_groups=True,allow_subclips=True)})
            if route.startswith('/api/relink/'):
                p=project_for_relink(route.rsplit('/',1)[-1])
                return self.payload(200,inspect_project(p))
            if route.startswith('/api/project/'):
                id_=route.rsplit('/',1)[-1]
                if not cleanid(id_):raise ValueError('잘못된 프로젝트 ID예요.')
                p=project_for_relink(id_)
                report=inspect_project(p)
                if report['missing'] or any(x['block'] for x in report['issues']):
                    return self.payload(409,{'error':'열기 전 검수에서 빠진 항목을 확인하세요.'})
                if report['issues'] and 'recover_copy' not in parse_qs(pieces.query):
                    return self.payload(409,{'error':'열기 전 검수에서 빠진 항목을 확인하세요.'})
                d=validate(p,allow_clip_groups=True,allow_subclips=True)
                if report['issues']:
                    d['id']=uuid.uuid4().hex
                info={'project':d}
                if d.get('version')==clip_groups.VERSION and not report['issues']:info['groupRevision']=clip_groups.revision(p)
                if d.get('version')==subclips.VERSION and not report['issues']:info['subclipRevision']=subclips.revision(p)
                return self.payload(200,info)
            if route.startswith('/media/'):
                _,path=read_asset(route.split('/')[-1]);return self.file(path)
            if route=='/api/lut-library':
                return self.payload(200,lut_library.entries(DATA))
            if route.startswith('/api/lut/'):
                size,rows=lut_library.read_profile(DATA,route.split('/')[-1])
                return self.payload(200,{'size':size,'values':[v for row in rows for v in row]})
            if route.startswith('/api/waveform-stereo/'):
                import stereo_wave
                return self.payload(200,stereo_wave.waveform(sequences.media_root(route.rsplit('/',1)[-1],MEDIA,DATA),route.rsplit('/',1)[-1],parse_qs(pieces.query,keep_blank_values=True),validate_asset_record))
            if route.startswith('/api/waveform/'):
                asset,path=read_asset(route.rsplit('/',1)[-1])
                return self.payload(200,audio_wave.waveform(asset,path,FFMPEG,file_input(path.suffix.lower()),parse_qs(pieces.query)))
            if route.startswith('/api/proxy-batch/'):
                return self.payload(200,proxy_batch(route.rsplit('/',1)[-1]))
            if route.startswith('/api/proxy/'):
                return self.payload(200,get_proxy(route.split('/')[-1]))
            if route.startswith('/hardware-proxy/'):
                import hardware_proxy
                match=re.fullmatch(r'/hardware-proxy/([a-zA-Z0-9_-]{1,64})/([0-9a-f]{64})',route)
                if not match:raise ValueError(hardware_proxy.CACHE_ERROR)
                id_,key=match.groups();asset,source=read_asset(id_)
                body=hardware_proxy.serve(MEDIA,asset,source,key)
                return self.file(Path('proxy.mp4'),approved_body=body)
            if route.startswith('/proxy/'):
                id_=route.split('/')[-1]
                a,_=read_asset(id_)
                if a['type']!='video':raise ValueError('영상만 프록시를 만들 수 있어요.')
                return self.file(proxy_path(id_))
            if route.startswith('/preview/'):
                asset,_=read_asset(route.split('/')[-1]); name=asset.get('previewFilename','')
                if not name or Path(name).name!=name:raise ValueError('미리보기를 찾을 수 없어요.')
                return self.file(sequences.media_root(asset['id'],MEDIA,DATA)/name)
            if route.startswith('/exports/'):
                name=route[len('/exports/'):]
                if name!=Path(name).name or not (name.endswith(('.mp4','.mov','.wav','.flac','.srt','.vtt','.sbv','.ass')) or audio_stems.SUFFIX.fullmatch(name) or
                        re.fullmatch(r'.+ · (?:PNG|TIFF) sequence · range · [0-9]{8}-[0-9]{6}-[a-f0-9]{32}\.zip',name)):
                    raise ValueError('잘못된 파일 이름이에요.')
                return self.file(EXPORTS/name,downloadable='download' in parse_qs(pieces.query,keep_blank_values=True))
            if route.startswith('/api/render/'):
                token=route.split('/')[-1]
                with LOCK:data=TASKS.get(token,{}).copy()
                return self.payload(200 if data else 404,data or {'error':'이 렌더 작업이 없어요.'})
            return self.payload(404,{'error':'요청을 찾지 못했어요.'})
        except (BrokenPipeError,ConnectionResetError):return
        except FileNotFoundError:return self.payload(404,{'error':'파일을 찾지 못했어요.'})
        except (ValueError,OSError) as e:return self.payload(400,{'error':str(e)})

    def do_POST(self):
        if not self.authority():
            self.close_connection=True
            return self.payload(403,{'error':'로컬 편집 앱에서만 변경할 수 있어요.'})
        try:
            if self.path.startswith(studio_features.PREFIX):
                pieces=urlsplit(self.path)
                if FEATURES.dispatch(self,'POST',unquote(pieces.path),parse_qs(pieces.query,keep_blank_values=True)):return
            if self.path.startswith('/api/chunk-export-4k/'):
                if not (os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT_4K')=='1' and os.environ.get('CUT_STUDIO_QA_LOOPBACK_ONLY')=='1' and os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT')!='1' and sys.platform=='darwin'):
                    self.close_connection=True
                    return self.payload(404,{'error':'CHUNK_EXPORT_DISABLED'})
                import chunk_export_workbench as chunk_720
                import chunk_export_workbench_4k as chunk_4k
                if not chunk_720.LOCK.acquire(blocking=False):
                    self.close_connection=True
                    return self.payload(409,{'error':'CHUNK_4K_RESOURCE_UNAVAILABLE'})
                try:
                    raw=chunk_4k.decode(self.data(8192))
                    result=chunk_4k.dispatch(DATA,PROJECTS,MEDIA,self.path.rsplit('/',1)[-1],raw,FFMPEG,FFPROBE,profile=chunk_4k.PROFILE_4K)
                    if isinstance(result,bytes):return self.file(Path('experimental-chunk-export-4k.mp4'),downloadable=True,approved_body=result)
                    return self.payload(200,result)
                except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
                    self.close_connection=True
                    if str(e)=='CHUNK_4K_RESOURCE_UNAVAILABLE':
                        return self.payload(409,{'error':'CHUNK_4K_RESOURCE_UNAVAILABLE'})
                    return self.payload(400,{'error':'CHUNK_EXPORT_REFUSED'})
                finally:
                    chunk_720.LOCK.release()
            if self.path.startswith('/api/chunk-export/'):
                if os.environ.get('CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT')!='1':
                    self.close_connection=True
                    return self.payload(404,{'error':'CHUNK_EXPORT_DISABLED'})
                import chunk_export_workbench as chunk_export
                try:
                    raw=chunk_export.decode(self.data(8192))
                    result=chunk_export.dispatch(DATA,PROJECTS,MEDIA,self.path.rsplit('/',1)[-1],raw,FFMPEG,FFPROBE)
                    if isinstance(result,bytes):return self.file(Path('experimental-chunk-export.mp4'),downloadable=True,approved_body=result)
                    return self.payload(200,result)
                except (ValueError,OSError,KeyError,TypeError,IndexError,subprocess.SubprocessError):
                    self.close_connection=True
                    return self.payload(400,{'error':'CHUNK_EXPORT_REFUSED'})
            if self.path.startswith('/api/mask-extent/'):
                if os.environ.get('CUT_STUDIO_EXPERIMENTAL_MASK_EXTENT')!='1':
                    self.close_connection=True
                    return self.payload(404,{'error':'MASK_EXTENT_DISABLED'})
                import mask_extent_store
                try:
                    if self.path=='/api/mask-extent/register-source':
                        if self.headers.get('X-Mask-Extent-Approve')!='1':
                            self.close_connection=True
                            return self.payload(400,{'error':'MASK_EXTENT_APPROVAL_REQUIRED'})
                        kind=self.headers.get('X-Mask-Extent-Type')
                        if kind not in ('png','mp4'):
                            self.close_connection=True
                            return self.payload(400,{'error':'MASK_EXTENT_SOURCE_SCOPE'})
                        return self.payload(201,{'source':mask_extent_store.register_source(DATA,self.data(mask_extent_store.MAX_MEDIA),kind,FFMPEG,FFPROBE)})
                    raw=mask_extent_store.decode(self.data(16384))
                    if self.path=='/api/mask-extent/source':
                        return self.payload(200,{'source':mask_extent_store.inspect_source(DATA,raw)})
                    if self.path=='/api/mask-extent/new':
                        return self.payload(201,{'project':mask_extent_store.new_project(DATA,raw)})
                    if self.path=='/api/mask-extent/save':
                        return self.payload(200,{'project':mask_extent_store.save_project(DATA,raw)})
                    if self.path=='/api/mask-extent/export-sequence':
                        body=mask_extent_store.render_sequence(DATA,raw,FFMPEG,FFPROBE)
                        return self.file(Path('mask-extent-sequence.zip'),downloadable=True,approved_body=body)
                    if self.path in ('/api/mask-extent/render','/api/mask-extent/preview'):
                        body=mask_extent_store.render_frame(DATA,raw,FFMPEG,FFPROBE,preview=self.path.endswith('/preview'))
                        return self.file(Path('mask-extent.png'),approved_body=body)
                except (ValueError,OSError) as error:
                    self.close_connection=True
                    code=str(error)
                    return self.payload(400,{'error':code if re.fullmatch(r'(?:MASK_EXTENT|EXTENT|INVALID_EXTENT)_[A-Z0-9_]+',code) else 'MASK_EXTENT_REQUEST_FAILED'})
                return self.payload(404,{'error':'MASK_EXTENT_ROUTE_UNKNOWN'})
            if os.environ.get(fractional_project.MODE)=='1' and self.path.startswith('/api/fractional/'):
                raw=json.loads(self.data(8192))
                if self.path=='/api/fractional/source':
                    return self.payload(200,{'source':fractional_project.inspect_source(raw,read_asset,FFPROBE,file_input)})
                if self.path=='/api/fractional/audio-source':
                    return self.payload(200,{'source':fractional_project.inspect_audio(raw,read_asset,FFPROBE,file_input)})
                if self.path=='/api/fractional/new':
                    return self.payload(201,{'project':fractional_project.new_project(DATA,raw,write_json)})
                if self.path=='/api/fractional/edl-scan':
                    import fractional_edl
                    return self.payload(200,fractional_edl.scan_project(DATA,raw))
                if self.path in ('/api/fractional/edl-preview','/api/fractional/edl-export'):
                    import fractional_edl
                    exchange_edl=fractional_edl.incoming if self.path.endswith('preview') else fractional_edl.outgoing
                    return self.payload(200,exchange_edl(DATA,raw,read_asset,FFPROBE,file_input))
                if self.path=='/api/fractional/save':
                    p=fractional_project.save(DATA,raw,write_json,read_asset,FFPROBE,file_input)
                    return self.payload(200,{'project':p})
                if self.path=='/api/fractional/render':
                    name,b=fractional_project.render(DATA,raw,read_asset,FFPROBE,FFMPEG,file_input)
                    return self.file(Path(name),approved_body=b)
            if self.path=='/api/retime-audition':
                raw=json.loads(self.data(4096))
                if (type(raw) is not dict or set(raw)!={'assetId','fps','inFrame','frames','speedCurve'}
                    or not cleanid(raw['assetId']) or type(raw['fps']) is not int or raw['fps'] not in (24,25,30,50,60)
                    or type(raw['inFrame']) is not int or not 0<=raw['inFrame']<30*raw['fps']
                    or type(raw['frames']) is not int or not 8<=raw['frames']<=3*raw['fps']):
                    raise ValueError(curve_audio.ERROR)
                try:a,source=read_asset(raw['assetId'])
                except FileNotFoundError:raise ValueError(curve_audio.ERROR) from None
                if a.get('type')!='video' or not a.get('hasAudio'):raise ValueError(curve_audio.ERROR)
                fps,begin,count=raw['fps'],raw['inFrame'],raw['frames']
                clip_retime.validate_curve({'speedCurve':raw['speedCurve'],'curveAudio':True},
                    a,fps,0,begin,math.floor(a['duration']*fps+1e-6),'video',3*fps,count)
                if not curve_audio.AUDITION_GATE.acquire(blocking=False):
                    return self.payload(409,{'error':curve_audio.BUSY})
                try:
                    step=curve_audio.RATE//fps
                    cmd=curve_audio.decoder_args(FFMPEG,source,file_input(source.suffix.lower()),begin*step,count*step)
                    try:decoded=subprocess.run(cmd,capture_output=True,check=True,timeout=6)
                    except (subprocess.SubprocessError,OSError):raise ValueError(curve_audio.ERROR) from None
                    if decoded.stderr:raise ValueError(curve_audio.ERROR)
                    output=curve_audio.pitch_follow(decoded.stdout,count*step,clip_retime.curve_start(raw['speedCurve']))
                finally:curve_audio.AUDITION_GATE.release()
                self.send_response(200);self.safety();self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Length',str(len(output)));self.end_headers()
                try:self.wfile.write(output)
                except (BrokenPipeError,ConnectionResetError):pass
                return
            if self.path=='/api/source-clock-audit':
                import long_source_clock
                request=json.loads(self.data(1024))
                if type(request) is not dict or set(request)!={'assetId'} or not cleanid(request['assetId']):
                    raise ValueError(long_source_clock.ERROR)
                asset,path=read_asset(request['assetId'])
                return self.payload(200,long_source_clock.inspect(asset,path,FFPROBE,file_input))
            if self.path=='/api/exchange/aaf/export-offline':
                raw=json.loads(self.data(2*1024**2))
                if type(raw) is not dict or raw.get('acknowledgeOffline') is not True or not {'project','acknowledgeOffline'}<=raw.keys() or raw.keys()-{'project','acknowledgeOffline','pairedStereo','preserveReferences','audioOnly','audioOnlyGain'} or any(type(raw.get(k,False)) is not bool for k in ('pairedStereo','preserveReferences','audioOnly','audioOnlyGain')):
                    return self.payload(422,{'reason':'consent'})
                try:output=aaf_export.export(aaf_export.ready(raw['project'],validate,raw.get('pairedStereo',False),preserve_references=raw.get('preserveReferences',False),audio_only=raw.get('audioOnly',False),**({'audio_only_gain':True} if raw.get('audioOnlyGain') else {})))
                except aaf_export.ExportError as exc:return self.payload(422,{'reason':str(exc)})
                self.send_response(200);self.safety();self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Disposition','attachment; filename="cut-studio-offline-cuts.aaf"')
                self.send_header('Content-Length',str(len(output)));self.end_headers();self.wfile.write(output)
                return
            if self.path in ('/api/exchange/aaf/relink-check','/api/exchange/aaf/relink-plan'):
                if self.headers.get('Content-Type')!='application/octet-stream':
                    self.close_connection=True
                    return self.payload(415,{'reason':'format'})
                if not 0<int(self.headers.get('Content-Length','0'))<=aaf_inspect.MAX_BYTES:
                    self.close_connection=True
                    return self.payload(413,{'reason':'limit'})
                data=self.data(aaf_inspect.MAX_BYTES)
                gain_mode=self.headers.get('X-AAF-Audio-Only-Gain')
                if gain_mode not in (None,'1'):return self.payload(422,{'reason':'consent'})
                gain_options={'audio_only_gain':True} if gain_mode=='1' else {}
                try:
                    if self.path.endswith('/relink-check'):
                        return self.payload(200,aaf_relink.check(data,**gain_options))
                    if self.headers.get('X-AAF-Approve')!='1':return self.payload(422,{'reason':'consent'})
                    draft=aaf_relink.relink(data,self.headers.get('X-AAF-Video',''),self.headers.get('X-AAF-Audio',''),
                        self.headers.get('X-AAF-Size',''),self.headers.get('X-AAF-Revision',''),read_asset,validate,
                        source_map=self.headers.get('X-AAF-Sources'),**gain_options)
                    return self.payload(200,{'project':draft})
                except aaf_inspect.InspectorError as exc:return self.payload(422,{'reason':str(exc)})
            if self.path in ('/api/exchange/mogrt/inspect','/api/exchange/mogrt/inspect-localized'):
                import mogrt_inspect
                if self.headers.get('Content-Type')!='application/octet-stream':
                    self.close_connection=True
                    return self.payload(415,{'reason':'format'})
                if not 0<int(self.headers.get('Content-Length','0'))<=mogrt_inspect.MAX_BYTES:
                    self.close_connection=True
                    return self.payload(413,{'reason':'limit'})
                return self.payload(200,mogrt_inspect.inspect(self.data(mogrt_inspect.MAX_BYTES),
                    localized_values=self.path=='/api/exchange/mogrt/inspect-localized'))
            if self.path=='/api/exchange/aaf/inspect':
                if self.headers.get('Content-Type')!='application/octet-stream':
                    self.close_connection=True
                    return self.payload(415,{'reason':'format'})
                if not 0<int(self.headers.get('Content-Length','0'))<=aaf_inspect.MAX_BYTES:
                    self.close_connection=True
                    return self.payload(413,{'reason':'limit'})
                try:output=aaf_inspect.inspect(self.data(aaf_inspect.MAX_BYTES))
                except aaf_inspect.InspectorError as exc:return self.payload(422,{'reason':str(exc)})
                return self.payload(200,output)
            if self.path=='/api/native-tone-copy':
                value=json.loads(self.data(768))
                if (type(value) is not dict or set(value)!={'assetId','mode'} or not cleanid(value['assetId'])
                    or type(value['mode']) is not str or value['mode'] not in native_tone.MODES|{'invert0r'}):
                    return self.payload(422,{'reason':'mode'})
                original,source=read_asset(value['assetId'])
                mode=value['mode']
                video=(original.get('type')=='video' and mode=='invert0r' and source.suffix.lower() in ('.mp4','.m4v'))
                if not video and (original.get('type')!='image' or source.suffix.lower()!='.png'):
                    return self.payload(422,{'reason':'format'})
                asset_id=uuid.uuid4().hex
                label={'neutral':'Neutral','mono':'Mono','contrast':'Contrast','invert0r':'Frei0r Invert0r'}[mode]
                extension='.mp4' if video else '.png'
                with tempfile.TemporaryDirectory(prefix='.tone-copy-',dir=DATA) as t:
                    stage=Path(t);path=stage/('copy'+extension)
                    try:
                        if video:
                            frei0r_video.derive(source,path,DATA,FFPROBE,FFMPEG)
                        else:
                            encoded=(frei0r_local.derive(source,DATA) if mode=='invert0r' else native_tone.derive(source,mode,DATA))
                            path.write_bytes(encoded)
                    except native_tone.ToneError as error:return self.payload(422,{'reason':str(error)})
                    except OSError:return self.payload(422,{'reason':'engine'})
                    published=[]
                    try:
                        asset=store_media(path,asset_id,slug(Path(original['name']).stem)[:52]+' ['+label+']'+extension,media_dir=stage)
                        for ext in (extension,'.json'):
                            name=asset_id+ext; target=MEDIA/name
                            os.link(stage/name,target);published.append(target)
                    except (ValueError,OSError,subprocess.TimeoutExpired):
                        for saved in published:saved.unlink(missing_ok=True)
                        return self.payload(422,{'reason':'engine'})
                return self.payload(201,{'asset':asset})
            if self.path in ('/api/frame-bin-copy/preview','/api/frame-bin-copy/confirm','/api/frame-bin-copy/recover'):
                import frame_bin_copy
                try:
                    request=frame_bin_copy.decode(self.data(frame_bin_copy.MAX_PROJECT))
                    if self.path.endswith('/preview'):
                        result=frame_bin_copy.preview(request,PROJECTS,MEDIA,validate,nested_project_store.LOCK)
                    elif self.path.endswith('/confirm'):
                        result=frame_bin_copy.capture(request,PROJECTS,MEDIA,validate,write_json,nested_project_store.LOCK)
                    else:
                        result=frame_bin_copy.recover(request,PROJECTS,MEDIA)
                except frame_bin_copy.PublicationUncertain:
                    return self.payload(409,{'error':frame_bin_copy.UNCERTAIN,'outcome':'uncertain'})
                except (OSError,ValueError,KeyError,TypeError,IndexError,RecursionError,subprocess.SubprocessError):
                    return self.payload(400,{'error':frame_bin_copy.ERROR})
                return self.payload(201 if self.path.endswith('/confirm') else 200,result)
            if self.path=='/api/srgb16-linear-frame':
                from srgb16_linear_frame import compose
                request=json.loads(self.data(2*1024**2))
                if not isinstance(request,dict) or set(request)!={'project','frame'}:
                    raise ValueError('선형광 sRGB 프루프 프레임을 확인하세요.')
                data=compose(validate(request['project']),request['frame'],read_asset,FFMPEG)
                return self.file(Path('sRGB16-linear-light.png'),downloadable=True,approved_body=data)
            if self.path=='/api/srgb-frame':
                from srgb_still import compose
                request=json.loads(self.data(2*1024**2))
                if (not isinstance(request,dict) or set(request) not in ({'project','frame'},{'project','frame','transparent'})
                        or type(request.get('transparent',False)) is not bool):
                    raise ValueError('sRGB 프루프 프레임을 확인하세요.')
                payload=compose(validate(request['project']),request['frame'],read_asset,FFMPEG,
                                transparent=request.get('transparent',False))
                self.send_response(200);self.safety()
                self.send_header('Content-Type','image/png')
                self.send_header('Content-Length',str(len(payload)));self.end_headers()
                self.wfile.write(payload)
                return
            if self.path in ('/api/color-proof-cmyk','/api/color-proof-cmyk/import'):
                importing=self.path.endswith('/import')
                if self.headers.get('Content-Type')!='application/octet-stream':
                    self.close_connection=True
                    return self.payload(415,{'reason':'tiff'})
                if not 0<int(self.headers.get('Content-Length','0'))<=color_proof.MAX_BYTES:
                    self.close_connection=True
                    return self.payload(413,{'reason':'size'})
                data=self.data(color_proof.MAX_BYTES)
                revision=hashlib.sha256(data).hexdigest()
                if importing:
                    name=Path(unquote(self.headers.get('X-Filename','')))
                    if name.suffix.lower() not in ('.tiff','.tif'):
                        return self.payload(422,{'reason':'tiff'})
                    if self.headers.get('X-Cut-Revision')!=revision:
                        return self.payload(409,{'reason':'changed'})
                try:output=color_proof.render_cmyk(data,allow16=not importing)
                except color_proof.ProofError as exc:return self.payload(422,{'reason':str(exc)})
                if importing:
                    asset_id=uuid.uuid4().hex
                    # Stage a fresh asset before publishing; never copy the TIFF into the
                    # editable Media store or mutate its original filesystem entry.
                    with tempfile.TemporaryDirectory(prefix='.cmyk-edit-',dir=DATA) as t:
                        stage=Path(t); path=stage/'converted.png'; path.write_bytes(output)
                        try:
                            asset=store_media(path,asset_id,slug(name.stem)[:84]+' [sRGB].png',media_dir=stage)
                            (stage/(asset_id+'.png')).replace(MEDIA/(asset_id+'.png'))
                            (stage/(asset_id+'.json')).replace(MEDIA/(asset_id+'.json'))
                        except (ValueError,OSError,subprocess.TimeoutExpired):
                            (MEDIA/(asset_id+'.png')).unlink(missing_ok=True)
                            return self.payload(422,{'reason':'engine'})
                    return self.payload(201,{'asset':asset})
                self.send_response(200);self.safety()
                self.send_header('Content-Type','image/png')
                self.send_header('X-Cut-Revision',revision)
                self.send_header('X-Cut-PNG-Depth',str(output[24]))
                self.send_header('Content-Length',str(len(output)))
                self.end_headers();self.wfile.write(output)
                return
            if self.path in ('/api/project-migration/check','/api/project-migration/copy'):
                group_mode=self.headers.get('X-Cut-Group-Migration')
                permit=self.headers.get('X-Cut-Group-Permit')
                if group_mode not in (None,'preserve-v2'):raise ValueError(project_migration.INVALID)
                allow_grouped=group_mode=='preserve-v2'
                # Only an explicit preserve-v2 copy is a permit presentation:
                # burn a token before body read, raw SHA CAS, inspection, or
                # graph validation. Wrong-mode/check requests never publish
                # or take a token; malformed/missing/expired permits fail closed.
                taken=None
                if self.path.endswith('/copy') and allow_grouped:
                    taken=project_migration.GROUP_PERMITS.take(permit)
                elif permit is not None:raise ValueError(project_migration.INVALID)
                raw=self.data(project_migration.MAX_BYTES)
                report,ready=project_migration.review(raw,inspect_project,
                    lambda p:validate(p,allow_clip_groups=True) if allow_grouped and p.get('version')==clip_groups.VERSION else validate(p),
                    allow_grouped=allow_grouped)
                if self.path.endswith('/check'):
                    if allow_grouped and ready and report['targetVersion']==clip_groups.VERSION:
                        report['groupMigrationPermit']=project_migration.GROUP_PERMITS.issue(report,ready,PROJECTS)
                    return self.payload(200,report)
                expected=self.headers.get('X-Cut-Revision','')
                if not project_migration.REVISION.fullmatch(expected) or expected!=report['revision']:
                    return self.payload(409,{'error':project_migration.STALE})
                if not ready:return self.payload(409,{'error':project_migration.BLOCKED})
                if report['targetVersion']==clip_groups.VERSION:
                    if not allow_grouped or ready.get('version')!=clip_groups.VERSION:raise ValueError(project_migration.INVALID)
                    if taken is None:raise ValueError(project_migration.INVALID)
                    binding=project_migration.GROUP_PERMITS.verify_taken(taken,report,ready,PROJECTS)
                    return self.payload(201,project_migration.make_group_copy(ready,PROJECTS,binding))
                if taken is not None:raise ValueError(project_migration.INVALID)
                copy=project_migration.make_copy(ready,PROJECTS,write_json)
                return self.payload(201,{'project':copy})
            if self.path in ('/api/package/used-preview','/api/package/export-used'):
                import timeline_used_package as used_package
                if not PACKAGE_LOCK.acquire(blocking=False):raise ValueError('다른 패키지 작업이 진행 중이에요.')
                try:
                    check=lambda p:project_package.dependencies(nested_project_store.reject(p),title_typography.DEFAULT_FONT,title_typography.available_fonts(),SUPPORTED_EFFECTS)
                    raw=used_package.decode(self.data(used_package.MAX_BODY))
                    candidate=raw if self.path.endswith('/used-preview') else raw.get('project') if isinstance(raw,dict) else None
                    if isinstance(candidate,dict) and (candidate.get('version')==clip_groups.VERSION or clip_groups.KEY in candidate):raise ValueError(clip_groups.UNSUPPORTED)
                    if isinstance(candidate,dict) and (candidate.get('version')==subclips.VERSION or subclips.KEY in candidate):raise ValueError(subclips.UNSUPPORTED)
                    if self.path.endswith('/used-preview'):
                        return self.payload(200,used_package.preview(raw,MEDIA,validate,check))
                    with tempfile.TemporaryDirectory(prefix='.package-used-',dir=DATA) as temp:
                        target=Path(temp)/'Cut Studio 사용 미디어.zip'
                        used_package.export(target,raw,MEDIA,validate,check)
                        return self.file(target,downloadable=True)
                finally:PACKAGE_LOCK.release()
            if self.path in ('/api/package/export','/api/package/export-rgb16','/api/package/export-hdr10','/api/package/import'):
                import asset_references
                if not PACKAGE_LOCK.acquire(blocking=False):raise ValueError('다른 패키지 작업이 진행 중이에요.')
                try:
                    def check(p):
                        if isinstance(p,dict) and (p.get('version')==clip_groups.VERSION or clip_groups.KEY in p):raise ValueError(clip_groups.UNSUPPORTED)
                        if isinstance(p,dict) and (p.get('version')==subclips.VERSION or subclips.KEY in p):raise ValueError(subclips.UNSUPPORTED)
                        return project_package.dependencies(nested_project_store.reject(p),title_typography.DEFAULT_FONT,title_typography.available_fonts(),{*SUPPORTED_EFFECTS,*FEATURES.effects})
                    with tempfile.TemporaryDirectory(prefix='.package-',dir=DATA) as temp:
                        stage=Path(temp)
                        target=stage/'Cut Studio 프로젝트.zip'
                        if self.path!='/api/package/import':
                            raw=json.loads(self.data(2*1024**2))
                            if not isinstance(raw,dict):raise ValueError(project_package.BAD)
                            check(raw)
                            normalized=validate(raw)
                            original=None; native_hdr=None
                            if self.path.endswith('/export-rgb16'):
                                import psd_rgb16_source
                                try:original=psd_rgb16_source.original_for(normalized,validate,read_asset,MEDIA)
                                except (OSError,KeyError,StopIteration,TypeError,ValueError,struct.error):
                                    raise ValueError(psd_rgb16_source.DENIED) from None
                            elif self.path.endswith('/export-hdr10'):
                                native_hdr=hdr10_package.select(normalized,read_asset,MEDIA,FFPROBE,file_input)
                            project_package.export(target,normalized,read_asset,SAFE_EXT,rgb16_original=original,hdr10_original=native_hdr)
                            return self.file(target,downloadable=True)
                        project_package.receive(self,target)
                        p=project_package.read_package(target,stage,SAFE_EXT,
                            lambda source,aid,name,ext:store_media(source,aid,name,media_dir=stage,source_ext=ext,preview_timeout=90),
                            validate,check,PROJECTS,MEDIA,write_json,hdr_tools=(FFMPEG,FFPROBE,file_input),
                            remap=lambda project,mapping:asset_references.remap_project(FEATURES,project,mapping))
                        left=project_package.omitted(target,SAFE_EXT)
                        return self.payload(201,{'project':p,**({'omitted':left} if left else {})})
                finally:PACKAGE_LOCK.release()
            if self.path=='/api/marker-range/plan':
                import marker_range
                if self.headers.get('Content-Type')!='application/json':raise ValueError(marker_range.ERROR)
                return self.payload(200,marker_range.plan(marker_range.decode(self.data(marker_range.MAX_BODY))))
            if self.path in ('/api/private-copy-envelope/preview','/api/private-copy-envelope/confirm'):
                import private_copy_editor_transport as transport
                if self.headers.get('Content-Type')!='application/json':
                    raise ValueError(transport.ERROR)
                # Only an internally generated fixed UUID name is checked;
                # no reservation or project file read/write occurs here.
                return self.payload(200,transport.dispatch(self.data(transport.MAX_REQUEST),validate,
                    lambda ident:not os.path.lexists(PROJECTS/(ident+'.cutstudio.json')),
                    confirmed=self.path.endswith('/confirm')))
            if self.path=='/api/project-notes/plan':
                import project_notes
                if self.headers.get('Content-Type')!='application/json':
                    raise ValueError(project_notes.ERROR)
                request=project_notes.decode_request(self.data(project_notes.MAX_BODY))
                return self.payload(200,project_notes.plan(request,marker_name=slug))
            if self.path=='/api/kdenlive/effect-stack/export':
                import kdenlive_effect_stack
                return self.payload(200,{'xml':kdenlive_effect_stack.write(json.loads(self.data(16384)))})
            if self.path=='/api/kdenlive/effect-stack':
                import kdenlive_effect_stack
                return self.payload(200,kdenlive_effect_stack.parse(json.loads(self.data(kdenlive_effect_stack.MAX_BODY))))
            if self.path in ('/api/preset/export','/api/preset/check','/api/preset/apply'):
                request=json.loads(self.data(visual_presets.MAX_PAYLOAD))
                if self.path=='/api/preset/export':
                    return self.payload(200,{'preset':visual_presets.export_preset(request,DATA,normalize_effects)})
                if self.path=='/api/preset/check':
                    return self.payload(200,{'summary':visual_presets.check_summary(request,normalize_effects)})
                return self.payload(200,{'patch':visual_presets.apply_preset(request,DATA,normalize_effects)})
            if self.path=='/api/render-cancel':
                return self.payload(200,cancel_render(json.loads(self.data(1024))))
            if self.path=='/api/psd/positioned-mask':
                import psd_positioned_mask
                return psd_positioned_mask.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-positioned-mask':
                import psd_positioned_mask
                return psd_positioned_mask.dispatch_export(self,validate,read_asset)
            if self.path=='/api/psb/positioned-mask':
                import psb_positioned_mask
                return psb_positioned_mask.dispatch_import(self,MEDIA)
            if self.path=='/api/psb/export-positioned-mask':
                import psb_positioned_mask
                return psb_positioned_mask.dispatch_export(self,validate,MEDIA)
            if self.path=='/api/psd/bottom-first-pair':
                import psd_bottom_first_pair
                return psd_bottom_first_pair.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-bottom-first-pair':
                import psd_bottom_first_pair
                return psd_bottom_first_pair.dispatch_export(self,read_relink_asset_metadata,MEDIA)
            if self.path=='/api/psd/import-bottom-first-raster-stack-visibility':
                import psd_bottom_first_stack_visibility
                return psd_bottom_first_stack_visibility.dispatch_import(self,MEDIA)
            if self.path=='/api/psd/export-bottom-first-raster-stack-visibility':
                import psd_bottom_first_stack_visibility
                return psd_bottom_first_stack_visibility.dispatch_export(self,read_relink_asset_metadata,MEDIA)
            if self.path=='/api/psd/import-bottom-first-raster-stack':
                import psd_bottom_first_stack_import
                return psd_bottom_first_stack_import.dispatch_import(self,MEDIA)
            if self.path=='/api/psd/export-bottom-first-raster-stack':
                import psd_bottom_first_stack
                return psd_bottom_first_stack.dispatch_export(self,read_relink_asset_metadata,MEDIA)
            if self.path=='/api/psd/export-bottom-first-raster-stack-opacity':
                import psd_bottom_first_stack_opacity
                return psd_bottom_first_stack_opacity.dispatch_export(self,read_relink_asset_metadata,MEDIA)
            if self.path=='/api/psd/smart-exact':
                import psd_smart_exact
                return psd_smart_exact.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-smart-exact':
                import psd_smart_exact
                return psd_smart_exact.dispatch_export(self,validate,read_asset)
            if self.path=='/api/psb/ordinary-bottom-first':
                import psb_ordinary_exact
                return psb_ordinary_exact.dispatch_import(self,store_media,MEDIA,bottom_first=True)
            if self.path=='/api/psb/export-ordinary-bottom-first':
                import psb_ordinary_exact
                return psb_ordinary_exact.dispatch_export(self,validate,read_relink_asset_metadata,MEDIA,bottom_first=True)
            if self.path=='/api/psb/ordinary-exact':
                import psb_ordinary_exact
                return psb_ordinary_exact.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psb/export-ordinary-exact':
                import psb_ordinary_exact
                return psb_ordinary_exact.dispatch_export(self,validate,read_relink_asset_metadata,MEDIA)
            if self.path=='/api/psd/ordinary-exact':
                import psd_ordinary_exact
                return psd_ordinary_exact.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-ordinary-exact':
                import psd_ordinary_exact
                return psd_ordinary_exact.dispatch_export(self,validate,read_asset)
            if self.path=='/api/psb/nested-folders':
                import psd_nested_folders
                return psd_nested_folders.dispatch_import(self,store_media,MEDIA,version=2)
            if self.path=='/api/psb/export-nested-folders':
                import psd_nested_folders
                return psd_nested_folders.dispatch_export(self,validate,read_asset,version=2)
            if self.path=='/api/psd/nested-folders':
                import psd_nested_folders
                return psd_nested_folders.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-nested-folders':
                import psd_nested_folders
                return psd_nested_folders.dispatch_export(self,validate,read_asset)
            if self.path=='/api/psd/normal-matte':
                import psd_normal_matte
                return psd_normal_matte.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-normal-matte':
                import psd_normal_matte
                return psd_normal_matte.dispatch_export(self,validate,read_asset)
            if self.path=='/api/psd/masked-blend':
                import psd_masked_blend
                return psd_masked_blend.dispatch_import(self,store_media,MEDIA)
            if self.path=='/api/psd/export-folders':
                import psd_group_export
                return psd_group_export.dispatch(self,validate,read_asset,FFMPEG)
            if self.path=='/api/psd/export-invert':
                import psd_invert_export
                return psd_invert_export.dispatch(self,validate,read_asset,FFMPEG)
            if self.path=='/api/psd/export-masked-blend':
                import psd_masked_blend
                return psd_masked_blend.dispatch_export(self,validate,read_asset,FFMPEG)
            if self.path in ('/api/psd/export-vector-mask/preview','/api/psd/export-vector-mask/confirm'):
                import psd_vector_mask_export
                return psd_vector_mask_export.dispatch(self,PROJECTS,MEDIA,validate,nested_project_store.LOCK,confirmed=self.path.endswith('/confirm'))

            if self.path=='/api/psd/export-raster-mask':
                import psd_matte_export
                return psd_matte_export.dispatch(self,validate,read_asset,FFMPEG)
            if self.path=='/api/psd/export-hidden-layers':
                import psd_hidden_export
                return psd_hidden_export.dispatch(self,MEDIA)
            if self.path=='/api/psd/export-layers':
                return psd_export_layers.dispatch(self)
            if self.path=='/api/multicam/timecode-sync':
                return self.payload(200,multicam_timecode.suggest(json.loads(self.data(4096)),read_asset,FFPROBE,file_input))
            if self.path=='/api/multicam/audio-sync':
                return self.payload(200,multicam_sync.suggest(json.loads(self.data(16*1024)),read_asset,FFMPEG,file_input))
            if self.path=='/api/psd/invert':
                import psd_invert_import
                return psd_invert_import.dispatch(self,store_media)
            if self.path=='/api/psd/styled-title-copy':
                import psd_styled_title_copy
                return psd_styled_title_copy.dispatch(self,store_media,MEDIA)
            if self.path=='/api/psd/visible-title-copy':
                import psd_visible_title_copy
                return psd_visible_title_copy.dispatch(self,store_media)
            if self.path=='/api/psd/vector-rectangle':
                import psd_vector_rectangle
                return psd_vector_rectangle.dispatch(self,store_media,MEDIA)
            if self.path=='/api/psd/smart-raster':
                import psd_smart_raster
                return psd_smart_raster.dispatch(self,store_media,FFMPEG)
            if self.path=='/api/psd/folder-children':
                import psd_group_import
                return psd_group_import.dispatch(self,store_media)
            if self.path=='/api/psd/blend-pair':
                import psd_blend_import
                return psd_blend_import.dispatch(self,store_media,MEDIA)
            if self.path=='/api/psd/float-edit':
                import psd_float_edit
                return psd_float_edit.dispatch(self)
            if self.path=='/api/psd/float-layer-proof':
                import psd_float_proof
                return psd_float_proof.dispatch(self)
            if self.path=='/api/psd/rgb16-layer-proof':
                import psd_rgb16_layer_proof
                return psd_rgb16_layer_proof.dispatch(self,validate,read_asset,MEDIA)
            if self.path=='/api/psd/rgb16-edit-export':
                import psd_rgb16_edit_export
                return psd_rgb16_edit_export.dispatch(self,validate,read_asset,MEDIA)
            if self.path=='/api/psd/rgb16-source':
                import psd_rgb16_source
                return psd_rgb16_source.dispatch(self,validate,read_asset,MEDIA)
            if self.path=='/api/psd/rgb16-copy':
                import psd_rgb16_copy
                return psd_rgb16_copy.dispatch(self,store_media,MEDIA)
            if self.path=='/api/psd/masked-layers':
                return psd_layers.dispatch(self,store_media,allow_mask=True)
            if self.path=='/api/psd/layers':
                return psd_layers.dispatch(self,store_media)
            if self.path=='/api/psb/export-layers':
                import psb_export
                return psb_export.dispatch(self,validate,read_asset,FFMPEG)
            if self.path=='/api/psb/editable-layers':
                import psb_layers
                return psb_layers.dispatch(self,store_media,MEDIA)
            if self.path=='/api/psb/header-preflight':
                from psb_composite import header_report
                raw_size=self.headers.get('X-PSB-Size','')
                size=int(raw_size) if re.fullmatch(r'[0-9]{1,16}',raw_size) else None
                return self.payload(200,{'report':header_report(self.data(26),size)})
            if self.path in ('/api/psd/import','/api/psd/export'):
                return psd_io.dispatch(self,store_media,FFMPEG)
            if self.path=='/api/effect-packages/batch':
                request=json.loads(self.data(effect_packages.BATCH_BODY))
                return self.payload(200,effect_packages.batch(request,DATA,write_effect_registry))
            if self.path=='/api/effect-packages':
                request=json.loads(self.data(6*effect_packages.LIMIT))
                return self.payload(200,effect_packages.handle(request,DATA,write_effect_registry,normalize_effects))
            if self.path=='/api/exchange/vst3-preset-envelope':
                import vst3_preset_envelope
                return vst3_preset_envelope.dispatch(self)
            if self.path=='/api/exchange/preflight':
                return self.payload(200,exchange_preflight.check(json.loads(self.data(2*1024**2)),run_exchange_export,
                    lambda raw,paired,**opts:aaf_export.preflight(raw,validate,paired,**opts)))
            if self.path=='/api/exchange/fcpxml/export-static-opacity':
                import fcpxml_opacity
                return self.payload(200,fcpxml_opacity.export_registered(json.loads(self.data(2*1024**2)),MEDIA,FFPROBE,validate))
            if self.path=='/api/exchange/fcpxml/import-static-opacity':
                import fcpxml_opacity
                return self.payload(200,fcpxml_opacity.import_registered(json.loads(self.data(6*1024**2)),MEDIA,FFPROBE,validate))
            if self.path=='/api/exchange/fcpxml/export-origin':
                return self.payload(200,run_exchange_export('fcpxml-origin',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/fcpxml/export-origin-with-wav':
                return self.payload(200,run_exchange_export('fcpxml-origin-with-wav',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/fcpxml/export-with-wav':
                return self.payload(200,run_exchange_export('fcpxml-with-wav',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/fcpxml/export':
                return self.payload(200,run_exchange_export('fcpxml',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/fcpxml/import':
                return self.payload(200,fcpxml_import.import_fcpxml(json.loads(self.data(6*1024**2)),read_asset,validate))
            if self.path=='/api/exchange/premiere-cuts/export':
                deadline=time.monotonic()+15
                return self.payload(200,premiere_cut_export.export(exchange_project(json.loads(self.data(2*1024**2))),
                    read_asset,lambda path:premiere_cut_import.stream_probe(path,FFPROBE,deadline),
                    lambda path:premiere_cut_import.packet_probe(path,FFPROBE,deadline)))
            if self.path=='/api/exchange/premiere-cuts/inspect':
                request=json.loads(self.data(2*premiere_cut_import.MAX_JSON))
                if type(request) is not dict or request.keys()!={'manifest'}:raise ValueError(premiere_cut_import.FORMAT)
                return self.payload(200,premiere_cut_import.summarize(request['manifest']))
            if self.path in ('/api/exchange/premiere-declared-export/preview','/api/exchange/premiere-declared-export/confirm'):
                import premiere_declared_export as declared_export
                return self.payload(200,declared_export.export(self.data(declared_export.MAX_REQUEST),MEDIA,FFPROBE,validate,confirmed=self.path.endswith('/confirm')))
            if self.path=='/api/exchange/premiere-declared-clock-multitrack/native-draft-describe':
                import premiere_declared_clock_draft as native_draft
                return self.payload(200,native_draft.describe(self.data(native_draft.MAX_REQUEST),multitrack=True))
            if self.path in ('/api/exchange/premiere-declared-clock-multitrack/native-draft-preview','/api/exchange/premiere-declared-clock-multitrack/native-draft-confirm'):
                import premiere_declared_clock_draft as native_draft
                return self.payload(200,native_draft.draft(self.data(native_draft.MAX_REQUEST),MEDIA,FFPROBE,validate,
                    confirmed=self.path.endswith('-confirm'),multitrack=True))
            if self.path=='/api/exchange/premiere-declared-clock-multitrack/preview':
                import premiere_declared_clock_plan
                return self.payload(200,premiere_declared_clock_plan.preview_request(self.data(premiere_declared_clock_plan.MAX_REQUEST),multitrack=True))
            if self.path=='/api/exchange/premiere-declared-clock/native-draft-describe':
                import premiere_declared_clock_draft as native_draft
                return self.payload(200,native_draft.describe(self.data(native_draft.MAX_REQUEST)))
            if self.path in ('/api/exchange/premiere-declared-clock/native-draft-preview','/api/exchange/premiere-declared-clock/native-draft-confirm'):
                import premiere_declared_clock_draft as native_draft
                return self.payload(200,native_draft.draft(self.data(native_draft.MAX_REQUEST),MEDIA,FFPROBE,validate,
                    confirmed=self.path.endswith('-confirm')))
            if self.path=='/api/exchange/premiere-declared-clock/preview':
                import premiere_declared_clock_plan
                return self.payload(200,premiere_declared_clock_plan.preview_request(self.data(premiere_declared_clock_plan.MAX_REQUEST)))
            if self.path=='/api/exchange/premiere-cuts/preview':
                deadline=time.monotonic()+15
                return self.payload(200,premiere_cut_import.preview(json.loads(self.data(2*premiere_cut_import.MAX_JSON)),
                    read_asset,lambda path:premiere_cut_import.stream_probe(path,FFPROBE,deadline),
                    lambda path:premiere_cut_import.packet_probe(path,FFPROBE,deadline),validate))
            if self.path=='/api/exchange/mlt-elementary/export':
                import mlt_elementary_import as mlt
                import mlt_elementary_export as writer
                deadline=time.monotonic()+15
                return self.payload(200,writer.export(self.data(writer.MAX_REQUEST),read_asset,
                    lambda path:mlt.stream_probe(path,FFPROBE,deadline),
                    lambda path:mlt.packet_probe(path,FFPROBE,deadline)))
            if self.path=='/api/exchange/mlt-elementary/inspect':
                import mlt_elementary_import as mlt
                return self.payload(200,mlt.inspect(self.data(mlt.MAX_REQUEST)))
            if self.path=='/api/exchange/mlt-elementary/preview':
                import mlt_elementary_import as mlt
                deadline=time.monotonic()+15
                return self.payload(200,mlt.preview(self.data(mlt.MAX_REQUEST),read_asset,
                    lambda path:mlt.stream_probe(path,FFPROBE,deadline),
                    lambda path:mlt.packet_probe(path,FFPROBE,deadline),validate))
            if self.path=='/api/exchange/otio/import-preview':
                deadline=time.monotonic()+15
                return self.payload(200,otio_import.preview(json.loads(self.data(5*1024**2)),read_asset,
                    lambda path:inspect_fcpxml_asset(path,deadline),validate))
            if self.path=='/api/exchange/otio/export':
                return self.payload(200,run_exchange_export('otio',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/premiere-uxp/assess':
                import premiere_uxp_manifest as uxp
                return self.payload(200,uxp.assess(self.data(uxp.MAX_BYTES)))
            if self.path=='/api/exchange/photoshop-uxp/assess':
                import photoshop_uxp_manifest as uxp
                return self.payload(200,uxp.assess(self.data(uxp.MAX_BYTES)))
            if self.path=='/api/exchange/edl/export':
                return self.payload(200,run_exchange_export('edl',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/edl/inspect-df':
                return self.payload(200,edl.inspect_drop_frame(json.loads(self.data(1400000))))
            if self.path=='/api/exchange/edl/inspect-reels':
                return self.payload(200,edl.inspect_reels(json.loads(self.data(1400000))))
            if self.path=='/api/exchange/edl/import':
                return self.payload(200,edl.import_edl(json.loads(self.data(1400000)),read_asset,validate,df_source=edl_df_source_verifier()))
            if self.path=='/api/exchange/export-linked':
                return self.payload(200,run_exchange_export('xml-linked',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/export':
                return self.payload(200,run_exchange_export('xml',json.loads(self.data(2*1024**2))))
            if self.path=='/api/exchange/import':
                return self.payload(200,exchange.import_xml(json.loads(self.data(2*1024**2)),read_asset,validate,linked_xml_source_verifier()))
            if self.path=='/api/lut-library':
                return self.payload(200,lut_library.handle(DATA,json.loads(self.data(2*1024**2))))
            if self.path=='/api/lut':
                result=lut_library.upload(DATA,json.loads(self.data(2*1024**2)))
                return self.payload(201,result['item']|{'duplicate':result['duplicate']})
            if self.path=='/api/stabilize':
                q=json.loads(self.data(2048))
                if not isinstance(q,dict) or type(q.get('fps')) is not int or q['fps'] not in stabilization.RATES:
                    raise ValueError(stabilization.INVALID)
                a,p=read_asset(q.get('assetId'))
                if a.get('type')!='video' or q.get('speedCurve') or q.get('ratePercent',100)!=100 or q.get('freezeAt') is not None or q.get('reverseVideo'):
                    raise ValueError(stabilization.INVALID)
                src=number(q.get('sourceIn'),0,0,a['duration'])
                d=number(q.get('duration'),0,0,3)
                if src+d>a['duration']+1e-5:raise ValueError(stabilization.INVALID)
                options=file_input(p.suffix.lower())
                stabilization.require_frame_rate(FFPROBE,p,options,q['fps'])
                shifts=stabilization.analyze(FFMPEG,p,options,src,d,q['fps'])
                return self.payload(200,{'stabilization':{'assetId':a['id'],'sourceIn':src,'fps':q['fps'],'offsets':shifts}})
            if self.path=='/api/mask-track':
                q=json.loads(self.data(4096))
                if not isinstance(q,dict):raise ValueError('미디어 ID가 잘못됐어요.')
                if q.get('speedCurve') or q.get('reverseVideo') or q.get('ratePercent',100)!=100 or q.get('freezeAt') is not None:raise ValueError(clip_retime.INVALID)
                a,p=read_asset(q.get('assetId'))
                if a['type']!='video':raise ValueError('영상만 추적할 수 있어요.')
                cycle_mode=q.get('mode')=='multiPatchCycle'
                if cycle_mode:
                    import mask_multipatch
                    src,d=mask_multipatch.cycle_span(q.get('sourceIn'),q.get('duration'),a['duration'])
                else:
                    src=number(q.get('sourceIn'),0,0,a['duration'])
                    d=min(a['duration']-src,number(q.get('duration'),0,0,1800))
                try:
                    if q.get('mode')=='multiPatchSimilarity':
                        import mask_multipatch
                        if q.get('maskShape') not in ('rectangle','ellipse') or not a.get('height'):
                            raise ValueError(mask_multipatch.INVALID)
                        keys,similarity=mask_multipatch.track(FFMPEG,p,file_input(p.suffix.lower()),src,d,
                            number(q.get('maskX'),.5,0,1),number(q.get('maskY'),.5,0,1),
                            number(q.get('maskWidth'),.7,.05,1),number(q.get('maskHeight'),.7,.05,1),a['width']/a['height'],
                            source_size=(a['width'],a['height']))
                        motion=normalize_motion(keys);pose=mask_similarity.normalize(similarity)
                        if not motion or not pose:raise mask_tracking.TrackingFailure(mask_multipatch.FAIL,0,'weakMatch')
                        return self.payload(200,{'keys':motion,'similarity':pose})
                    if q.get('mode')=='multiPatchCycle':
                        import mask_multipatch
                        if q.get('maskShape') not in ('rectangle','ellipse') or not a.get('height'):
                            raise ValueError(mask_multipatch.CYCLE_INVALID)
                        keys,similarity=mask_multipatch.track(FFMPEG,p,file_input(p.suffix.lower()),src,d,
                            number(q.get('maskX'),.5,0,1),number(q.get('maskY'),.5,0,1),
                            number(q.get('maskWidth'),.7,.05,1),number(q.get('maskHeight'),.7,.05,1),a['width']/a['height'],
                            source_size=(a['width'],a['height']),cycle_check=True)
                        motion=normalize_motion(keys);pose=mask_similarity.normalize(similarity)
                        if not motion or not pose:raise mask_tracking.TrackingFailure(mask_multipatch.FAIL,0,'weakMatch')
                        return self.payload(200,{'keys':motion,'similarity':pose})
                    if q.get('mode')=='similarity':
                        if q.get('maskShape') not in ('rectangle','ellipse') or not a.get('height'):
                            raise ValueError(mask_similarity.FAIL)
                        keys,similarity=mask_similarity.track(FFMPEG,p,file_input(p.suffix.lower()),src,d,
                            number(q.get('maskX'),.5,0,1),number(q.get('maskY'),.5,0,1),
                            number(q.get('maskWidth'),.7,.05,1),number(q.get('maskHeight'),.7,.05,1),a['width']/a['height'],
                            source_size=(a['width'],a['height']))
                        return self.payload(200,{'keys':normalize_motion(keys),'similarity':mask_similarity.normalize(similarity)})
                    if q.get('maskShape')=='polygon':
                        seed=mask_tracking.polygon_seed(q.get('maskPath'))
                        keys=mask_tracking.track(FFMPEG,p,file_input(p.suffix.lower()),src,d,*seed,first_frame=True)
                        return self.payload(200,{'keys':normalize_motion(keys)})
                    keys=mask_tracking.track(FFMPEG,p,file_input(p.suffix.lower()),src,d,number(q.get('maskX'),.5,0,1),number(q.get('maskY'),.5,0,1),number(q.get('maskWidth'),.7,.05,1),number(q.get('maskHeight'),.7,.05,1))
                    return self.payload(200,{'keys':normalize_motion(keys)})
                except mask_tracking.TrackingFailure as e:
                    return self.payload(400,e.payload())
            if self.path=='/api/recovery':
                return self.payload(200,{'draft':draft_save(json.loads(self.data(2*1024**2)))})
            if self.path=='/api/recovery/discard':
                req=json.loads(self.data(1024))
                if not isinstance(req,dict):raise ValueError('복구 사본을 읽지 못했어요.')
                path=draft_path(req.get('id') if isinstance(req.get('id'),str) else '')
                with DRAFT_LOCK:
                    if path.is_symlink():raise ValueError('복구 사본을 읽지 못했어요.')
                    path.unlink(missing_ok=True)
                return self.payload(200,{'ok':True})
            if self.path=='/api/relink':
                return self.payload(200,{'project':relink_copy(json.loads(self.data(128*1024)))})
            if self.path=='/api/image-sequence':
                return image_sequence_import.dispatch(self,store_media,FFMPEG,FFPROBE,MEDIA,uuid.uuid4().hex)
            if self.path=='/api/source-df':
                request=json.loads(self.data(4096))
                if not isinstance(request,dict) or not cleanid(request.get('assetId')):
                    raise ValueError(source_df.UNAVAILABLE)
                a,path=read_asset(request['assetId'])
                if (a.get('previewFilename') and not a.get('originalClockPreview')) or a.get('type')!='video':
                    raise ValueError(source_df.UNAVAILABLE)
                return self.payload(200,{'clock':source_df.verify(path,FFPROBE,file_input)})
            if self.path=='/api/audio/apple-au-self-check':
                import apple_au_runtime_probe
                req=json.loads(self.data(512))
                if (type(req) is not dict or req.keys()!={'effect','approve'} or req['approve'] is not True
                        or type(req['effect']) is not str or req['effect'] not in apple_au_runtime_probe.PLANS):
                    raise ValueError('실행할 내장 Apple 필터를 선택하고 테스트 실행에 동의하세요.')
                return self.payload(200,apple_au_runtime_probe.inspect(req['effect']))
            if self.path=='/api/assets/fixed-vst3-parameter-gain':
                import fixed_vst3_parameter_local
                req=json.loads(self.data(1024))
                if (type(req) is not dict or req.keys() not in ({'assetId','approve','stepIndex'},{'assetId','approve','stepIndex','previousAssetId'})
                        or req['approve'] is not True or not cleanid(req['assetId'])
                        or type(req['stepIndex']) is not int or not 0<=req['stepIndex']<=3
                        or 'previousAssetId' in req and not cleanid(req['previousAssetId'])):
                    raise ValueError('선택형 VST3 시험 사본의 원본과 게인을 확인하고 생성에 동의하세요.')
                if not fixed_vst3_parameter_local.available():raise ValueError(fixed_vst3_parameter_local.UNAVAILABLE)
                source,source_path=read_asset(req['assetId'])
                previous=read_asset(req['previousAssetId']) if 'previousAssetId' in req else None
                aid=uuid.uuid4().hex
                with tempfile.TemporaryDirectory(prefix='.fixed-vst3-parameter-media-',dir=MEDIA) as d:
                    temp=Path(d);output_wave=temp/'derived.wav'
                    recipe=fixed_vst3_parameter_local.derive(source,source_path,output_wave,temp,req['stepIndex'],previous=previous)
                    result=store_media(output_wave,aid,'VST3 parameter gain · '+Path(source['name']).stem[:40]+'.wav',
                                       media_dir=temp,source_ext='.wav')
                    if result.get('appleEqPcmSource')!={'frames':fixed_vst3_parameter_local.FRAMES,'bits':24}:
                        raise ValueError(fixed_vst3_parameter_local.FAILED)
                    item=temp/(aid+'.json');metadata=load(item);metadata['fixedVst3Gain']=recipe
                    write_json(item,metadata)
                    output=MEDIA/(aid+'.wav')
                    os.link(temp/(aid+'.wav'),output)
                    try:os.link(item,MEDIA/item.name)
                    except OSError:
                        output.unlink(missing_ok=True);raise ValueError(fixed_vst3_parameter_local.FAILED) from None
                return self.payload(201,{'asset':{**result,'fixedVst3Gain':recipe}})
            if self.path=='/api/assets/fixed-vst3-parameter-gain-extended':
                import fixed_vst3_parameter_extended as native
                import vst3_copy_publish as publication
                req=json.loads(self.data(1024))
                required={'assetId','approve','stepIndex','operationId'}
                if (type(req) is not dict or not required<=req.keys()<=required|{'previousAssetId'}
                        or req['approve'] is not True or not cleanid(req['assetId'])
                        or type(req['stepIndex']) is not int or not 0<=req['stepIndex']<=3
                        or 'previousAssetId' in req and not cleanid(req['previousAssetId'])
                        or 'operationId' in req and (type(req['operationId']) is not str or not publication.ID.fullmatch(req['operationId']))):
                    raise ValueError('선택형 VST3 시험 사본의 원본과 게인을 확인하고 생성에 동의하세요.')
                if not native.available():raise ValueError(native.UNAVAILABLE)
                source,source_path=read_asset(req['assetId'])
                previous=read_asset(req['previousAssetId']) if 'previousAssetId' in req else None
                frames=native.source_frames(source)
                operation=req['operationId']
                publication_deadline=time.monotonic()+native.MAX_TRANSACTION_WALL
                def witness(asset_id,path):
                    side_path=MEDIA/(asset_id+'.json')
                    raw=path.lstat();side=side_path.lstat()
                    if not publication.ordinary(raw) or not publication.ordinary(side):raise ValueError(native.FAILED)
                    wav_sha=native.fixed.sha(native.fixed._read(path,cap=native.MAX_WAV))
                    side_sha=native.fixed.sha(native.fixed._read(side_path,cap=publication.MAX_META))
                    if publication.stamp(raw)!=publication.stamp(path.lstat()) or publication.stamp(side)!=publication.stamp(side_path.lstat()):
                        raise ValueError(native.FAILED)
                    return publication.stamp(raw),publication.stamp(side),wav_sha,side_sha
                before=witness(req['assetId'],source_path)
                prior_before=witness(req['previousAssetId'],previous[1]) if previous else None
                aid=uuid.uuid4().hex;did_create=False
                try:
                    with publication.HTTP_APPROVALS.reserve(operation) as approval_consume,publication.open_directory(MEDIA) as (media_fd,verify_dir):
                        def consume():
                            nonlocal did_create
                            did_create=True;approval_consume()
                        with publication.private_stage(MEDIA,{'derived.wav',aid+'.wav',aid+'.json'}) as stage:
                            temp=stage.path;output_wave=temp/'derived.wav'
                            recipe=native.derive(source,source_path,output_wave,temp,req['stepIndex'],previous=previous)
                            result=store_media(output_wave,aid,'VST3 parameter gain · '+Path(source['name']).stem[:40]+'.wav',
                                               media_dir=temp,source_ext='.wav',preview_timeout=8,private_wav_import=True)
                            if (result.get('type')!='audio' or result.get('hasAudio') is not True
                                or result.get('appleEqPcmSource')!={'frames':frames,'bits':24}
                                or result.get('nativeWavSamples')!=frames or result.get('duration')!=round(frames/48000,6)):
                                raise ValueError(native.FAILED)
                            wav_body,meta_body=native.captured_registration(temp,aid,result,recipe)
                            def check_inputs():
                                if (read_asset(req['assetId'])!=(source,source_path) or witness(req['assetId'],source_path)!=before
                                    or previous and (read_asset(req['previousAssetId'])!=previous or witness(req['previousAssetId'],previous[1])!=prior_before)):
                                    raise ValueError(native.FAILED)
                                native.require_enabled();native.checked_artifacts()
                                native.verify_inputs(source,source_path,recipe,previous)
                                if (witness(req['assetId'],source_path)!=before or previous and witness(req['previousAssetId'],previous[1])!=prior_before
                                    or time.monotonic()>=publication_deadline):raise ValueError(native.FAILED)
                            publication.publish_pair(media_fd,aid,wav_body,meta_body,check_inputs=check_inputs,consume=consume,verify_dir=verify_dir)
                except publication.RetentionBlocked as e:
                    return self.payload(409,{'error':'비공개 VST 작업 보관함을 확인해 주세요. 자동으로 삭제하지 않아요.','code':str(e),'retention':e.summary})
                except publication.PublishUncertain:
                    return self.payload(409,{'error':'일부 비공개 사본 파일이 남았을 수 있어요. 같은 승인을 재시도하지 마세요.','code':publication.UNCERTAIN,'assetId':aid})
                except publication.StageUncertain:
                    if did_create:return self.payload(409,{'error':'일부 비공개 사본 파일이 남았을 수 있어요. 같은 승인을 재시도하지 마세요.','code':publication.UNCERTAIN,'assetId':aid})
                    return self.payload(409,{'error':'임시 사본 검증에 실패했어요. 비공개 임시 파일이 남았을 수 있어요. 같은 승인을 재시도하지 마세요.','code':publication.STAGE_UNCERTAIN})
                except (OSError,ValueError,RuntimeError,TypeError,KeyError):
                    if did_create:return self.payload(409,{'error':'일부 비공개 사본 파일이 남았을 수 있어요. 같은 승인을 재시도하지 마세요.','code':publication.UNCERTAIN,'assetId':aid})
                    raise
                return self.payload(201,{'asset':{**result,'fixedVst3Gain':recipe},'retention':stage.report})
            if self.path=='/api/assets/fixed-vst3-gain':
                import fixed_vst3_local
                req=json.loads(self.data(1024))
                if (type(req) is not dict or req.keys() not in ({'assetId','approve'},{'assetId','approve','previousAssetId'})
                        or req['approve'] is not True or not cleanid(req['assetId'])
                        or 'previousAssetId' in req and not cleanid(req['previousAssetId'])):
                    raise ValueError('고정 VST3 시험 사본의 원본을 확인하고 생성에 동의하세요.')
                source,source_path=read_asset(req['assetId'])
                previous=read_asset(req['previousAssetId']) if 'previousAssetId' in req else None
                aid=uuid.uuid4().hex
                with tempfile.TemporaryDirectory(prefix='.fixed-vst3-media-',dir=MEDIA) as d:
                    temp=Path(d);output_wave=temp/'derived.wav'
                    recipe=fixed_vst3_local.derive(source,source_path,output_wave,temp,previous=previous)
                    result=store_media(output_wave,aid,'Fixed VST3 gain · '+Path(source['name']).stem[:40]+'.wav',
                                       media_dir=temp,source_ext='.wav')
                    if result.get('appleEqPcmSource')!={'frames':fixed_vst3_local.FRAMES,'bits':24}:
                        raise ValueError(fixed_vst3_local.FAILED)
                    item=temp/(aid+'.json');metadata=load(item);metadata['fixedVst3Gain']=recipe
                    write_json(item,metadata)
                    output=MEDIA/(aid+'.wav')
                    os.link(temp/(aid+'.wav'),output)
                    try:os.link(item,MEDIA/item.name)
                    except OSError:
                        output.unlink(missing_ok=True);raise ValueError(fixed_vst3_local.FAILED) from None
                return self.payload(201,{'asset':{**result,'fixedVst3Gain':recipe}})
            if self.path in ('/api/assets/apple-eq','/api/assets/apple-highpass','/api/assets/apple-dynamics'):
                highpass=self.path.endswith('highpass')
                dynamics=self.path.endswith('dynamics')
                separate_filter=highpass or dynamics
                selection='thresholdDb' if dynamics else 'cutoffHz'
                req=json.loads(self.data(2048))
                fields={'assetId','approve'} if separate_filter else {'assetId','approve','gainDb'}
                extra={selection,'previousAssetId'} if separate_filter else {'centerHz','previousAssetId'}
                if (type(req) is not dict or not fields<=req.keys() or req.keys()-fields-extra
                        or req['approve'] is not True or not cleanid(req['assetId'])
                        or (separate_filter and not {selection,'previousAssetId'} & req.keys())
                        or ('previousAssetId' in req and not cleanid(req['previousAssetId']))):
                    raise ValueError('원본과 Apple 오디오 필터 설정을 확인한 뒤 사본 생성에 동의하세요.' if separate_filter else
                                     'Apple EQ 사본의 원본과 설정을 확인한 뒤 동의하세요.')
                source,source_path=read_asset(req['assetId'])
                prior_pcm_digest=None
                center=req.get('centerHz',1000)
                cutoff=req.get(selection)
                if 'previousAssetId' in req:
                    prior,prior_path=read_asset(req['previousAssetId'])
                    if dynamics:
                        prior_pcm_digest=apple_eq_local.dynamics_replay_settings(prior,prior_path,source)
                        cutoff=req.get(selection,prior['appleDynamics'][selection])
                    elif highpass:
                        prior_pcm_digest=apple_eq_local.highpass_replay_settings(prior,prior_path,source)
                        cutoff=req.get('cutoffHz',prior['appleHighpass']['cutoffHz'])
                    else:
                        prior_pcm_digest=apple_eq_local.replay_settings(prior,prior_path,source)
                        center=req.get('centerHz',prior['appleEq']['centerHz'])
                aid=uuid.uuid4().hex
                with tempfile.TemporaryDirectory(prefix='.apple-eq-media-',dir=MEDIA) as d:
                    temp=Path(d)
                    wave=temp/'derived.wav'
                    if dynamics:
                        proof=apple_eq_local.derive_dynamics(source,source_path,cutoff,wave,prior_pcm_digest=prior_pcm_digest)
                        label=f"Apple Compressor {proof['thresholdDb']} dB"
                        key='appleDynamics'
                    elif highpass:
                        proof=apple_eq_local.derive_highpass(source,source_path,cutoff,wave,prior_pcm_digest=prior_pcm_digest)
                        label=f"Apple HiPass {proof['cutoffHz']} Hz"
                        key='appleHighpass'
                    else:
                        proof=apple_eq_local.derive(source,source_path,req['gainDb'],wave,center=center,prior_pcm_digest=prior_pcm_digest)
                        label=f"Apple EQ {proof['centerHz']} Hz {proof['gainDb']:+d} dB"
                        key='appleEq'
                    name=label+' · '+Path(source['name']).stem[:40]+'.wav'
                    result=store_media(wave,aid,name,media_dir=temp,source_ext='.wav')
                    # Independent FFprobe registration read-back must agree with the
                    # worker's PCM contract before publishing either half of the asset.
                    if result.get('appleEqPcmSource')!={'frames':proof['frames'],'bits':24}:
                        raise ValueError('Apple 오디오 필터 사본의 샘플 수 또는 PCM 형식을 확인하지 못했어요.')
                    item=temp/(aid+'.json')
                    metadata=load(item)
                    metadata[key]={'sourceId':source['id'],**proof}
                    write_json(item,metadata)
                    output=MEDIA/(aid+'.wav')
                    os.link(temp/(aid+'.wav'),output)
                    try:os.link(item,MEDIA/item.name)
                    except OSError:
                        output.unlink(missing_ok=True)
                        raise ValueError('Apple 오디오 필터 사본을 저장하지 못했어요.' if separate_filter else apple_eq_local.FAILED) from None
                return self.payload(201,{'asset':{**result,key:metadata[key]}})
            if self.path=='/api/assets/attach-approved-image':
                request=json.loads(self.data(1000))
                ident=request.get('assetId') if type(request) is dict and set(request)=={'assetId'} else None
                if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{32}',ident):
                    return self.payload(400,{'error':'승인된 이미지 ID 형식이 맞지 않아요.'})
                try:
                    asset,_=read_asset(ident)
                    if asset.get('mcpApprovedImageImport') is not True or asset.get('type')!='image':
                        raise ValueError('not approved')
                except (OSError,ValueError,KeyError,TypeError):
                    return self.payload(404,{'error':'승인된 등록 이미지을 찾지 못했어요.'})
                return self.payload(200,{'asset':asset_public(asset)})
            if self.path=='/api/assets/attach-approved-video':
                request=json.loads(self.data(1000))
                ident=request.get('assetId') if type(request) is dict and set(request)=={'assetId'} else None
                if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{32}',ident):
                    return self.payload(400,{'error':'승인된 영상 ID 형식이 맞지 않아요.'})
                try:
                    asset,_=read_asset(ident)
                    if (asset.get('mcpApprovedVideoImport') is not True and asset.get('mcpApprovedPngSequence') is not True
                        or asset.get('type')!='video'):
                        raise ValueError('not approved')
                except (OSError,ValueError,KeyError,TypeError):
                    return self.payload(404,{'error':'승인된 등록 영상을 찾지 못했어요.'})
                return self.payload(200,{'asset':asset_public(asset)})
            if self.path=='/api/assets/attach-extracted-audio':
                import bin_audio_extract
                req=json.loads(self.data(512),object_pairs_hook=bin_audio_extract.unique)
                return self.payload(200,{'asset':bin_audio_extract.recover(req,MEDIA)})
            if self.path in ('/api/assets/extract-audio-plan','/api/assets/extract-audio'):
                import bin_audio_extract
                req=json.loads(self.data(1024),object_pairs_hook=bin_audio_extract.unique)
                confirmed=self.path=='/api/assets/extract-audio'
                try:result=bin_audio_extract.extract(req,MEDIA,FFMPEG,FFPROBE,confirm=confirmed)
                except bin_audio_extract.PublicationUncertain as exc:
                    return self.payload(409,{'error':str(exc),'code':'BIN_AUDIO_EXTRACT_UNCERTAIN','assetId':exc.asset_id})
                return self.payload(201 if confirmed else 200,{'asset':result} if confirmed else result)
            if self.path=='/api/subclips/source-proof':
                req=json.loads(self.data(512),object_pairs_hook=subclips.held.reader_unique)
                return self.payload(200,subclips.source_proof(req,MEDIA,FFPROBE,validate))
            if self.path=='/api/assets/source-profile-suggestion':
                import source_profile_suggestion
                try:
                    req=json.loads(self.data(512))
                    return self.payload(200,source_profile_suggestion.suggest(req,MEDIA,FFPROBE,validate))
                except (ValueError,TypeError):
                    return self.payload(400,{'error':source_profile_suggestion.ERROR})
            if self.path=='/api/export/portrait-profile-plan':
                import portrait_output_plan
                req=json.loads(self.data(512))
                if type(req) is not dict or req.keys()!={'width','height','projectFps','ticks','format','outputFps'}:
                    raise ValueError('Invalid portrait profile metadata.')
                return self.payload(200,portrait_output_plan.plan(req['width'],req['height'],req['projectFps'],
                    req['ticks'],req['format'],req['outputFps']))
            if self.path=='/api/assets/attach-approved-audio':
                request=json.loads(self.data(1000))
                ident=request.get('assetId') if type(request) is dict and set(request)=={'assetId'} else None
                if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{32}',ident):
                    return self.payload(400,{'error':'승인된 오디오 ID 형식이 맞지 않아요.'})
                try:
                    asset,source=read_asset(ident)
                    if (asset.get('mcpApprovedAudioImport') is not True or asset.get('type')!='audio'
                        or source.suffix!='.wav' or not source.is_file()):
                        raise ValueError('not approved')
                except (OSError,ValueError,KeyError,TypeError):
                    return self.payload(404,{'error':'승인된 등록 오디오를 찾지 못했어요.'})
                return self.payload(200,{'asset':asset_public(asset)})
            if self.path=='/api/assets':
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=MAX_FILE:raise ValueError('한 파일은 최대 4GiB까지 가져올 수 있어요.')
                name=unquote(self.headers.get('X-Filename',''))
                ext=Path(name).suffix.lower()
                if ext not in SAFE_EXT:raise ValueError('이 미디어 확장자는 아직 지원하지 않아요.')
                mode=self.headers.get('X-Color-Conversion')
                retain_hdr10=mode==hdr10_copy.MODE
                if retain_hdr10 and (ext!='.mp4' or n>hdr10_copy.MAX_SIZE):
                    raise ValueError(hdr10_copy.SOURCE)
                if mode is not None and mode not in hdr_color.MODES and not retain_hdr10:
                    raise ValueError('알 수 없는 색상 변환 방식이에요.')
                if mode and n>256*1024**2:
                    raise ValueError('HDR → SDR 사본은 최대 256MiB까지 지원해요.')
                id_=uuid.uuid4().hex
                with tempfile.TemporaryDirectory(prefix='cut-import-',dir=DATA if retain_hdr10 else None) as d:
                    filepath=Path(d)/('source'+ext)
                    remaining=n
                    with filepath.open('xb') as f:
                        while remaining:
                            chunk=self.rfile.read(min(1024**2,remaining))
                            if not chunk:raise ValueError('파일 전송이 끊겼어요.')
                            f.write(chunk);remaining-=len(chunk)
                    if mode is None:
                        asset=store_media(filepath,id_,name)
                    elif retain_hdr10:
                        if not hdr10_copy.LOCK.acquire(blocking=False):raise ValueError(hdr10_copy.SOURCE)
                        try:
                            root=DATA/hdr10_copy.ROOT
                            root.mkdir(mode=0o700,exist_ok=True)
                            if root.is_symlink() or sum(p.lstat().st_size for p in root.glob('*.mp4'))+n>hdr10_copy.MAX_ARCHIVE:
                                raise ValueError(hdr10_copy.SOURCE)
                            native=hdr10_copy.inspect(filepath,FFPROBE,file_input)
                            copy=Path(d)/'sdr.mp4'
                            conversion=hdr_color.convert(filepath,copy,ext,FFMPEG,FFPROBE,file_input,hdr_color.MODE)
                            stage=Path(d)/'staged';stage.mkdir()
                            asset=store_media(copy,id_,Path(name).stem+' [SDR].mp4',media_dir=stage,color_conversion=conversion)
                            metadata=load(stage/(id_+'.json'))
                            proof={'frameCount':native['frames'],'digest':hdr10_copy.digest(filepath),'trimStartFrames':hdr10_trim.starts(native,allow_audio=True)}
                            metadata['nativeHdr10']=proof
                            asset={**asset,'nativeHdr10':proof}
                            write_json(stage/(id_+'.json'),metadata)
                            links=[]
                            try:
                                for origin,target in [(filepath,root/(id_+'.mp4')),
                                                      (stage/(id_+'.mp4'),MEDIA/(id_+'.mp4')),
                                                      (stage/(id_+'.json'),MEDIA/(id_+'.json'))]:
                                    os.link(origin,target);links.append(target)
                            except OSError:
                                for target in reversed(links):target.unlink(missing_ok=True)
                                raise ValueError(hdr10_copy.SOURCE) from None
                        finally:hdr10_copy.LOCK.release()
                    else:
                        copy=Path(d)/'sdr.mp4'
                        conversion=hdr_color.convert(filepath,copy,ext,FFMPEG,FFPROBE,file_input,mode)
                        asset=store_media(copy,id_,Path(name).stem+' [SDR].mp4',color_conversion=conversion)
                return self.payload(201,{'asset':asset})
            if self.path=='/api/hardware-proxy':
                return self.payload(200,make_hardware_proxy(json.loads(self.data(2048))))
            if self.path=='/api/proxy-batch':
                return self.payload(202,queue_proxy_batch(json.loads(self.data(4096))))
            if self.path=='/api/proxy-batch-cancel':
                return self.payload(200,cancel_proxy_batch(json.loads(self.data(1024))))
            if self.path=='/api/proxy':
                d=json.loads(self.data(2048))
                if not isinstance(d,dict):raise ValueError('미디어 ID가 잘못됐어요.')
                return self.payload(200,queue_proxy(d.get('assetId')))
            if self.path=='/api/shutdown':
                with LOCK:
                    if PROXY_TASKS or HARDWARE_PROXY_ACTIVE:raise ValueError('프록시 생성이 끝난 뒤 종료하세요.')
                    if any(x['state'] in ('queued','rendering') and not x.get('preview') for x in TASKS.values()):
                        raise ValueError('내보내기가 끝난 뒤 종료하세요.')
                self.payload(200,{'ok':True})
                threading.Thread(target=self.server.shutdown,daemon=True).start()
                return
            if self.path=='/api/nested-edit':
                request=nested_preview.read_request(self.data(nested_preview.nested_sequences.MAX_BYTES))
                recipe,snapshot,revision=nested_preview.edit_recipe(request,read_asset)
                return self.payload(200,{'recipe':recipe,'project':validate(snapshot),'graphRevision':revision,'previewOnly':True})
            if self.path=='/api/nested-preview':
                request=nested_preview.read_request(self.data(nested_preview.nested_sequences.MAX_BYTES))
                snapshot,revision=nested_preview.project(request,read_asset)
                return self.payload(200,{'project':validate(snapshot),'graphRevision':revision,'previewOnly':True})
            if self.path=='/api/nested-native/save':
                request=nested_preview.read_request(self.data(nested_preview.nested_sequences.MAX_BYTES))
                return self.payload(200,nested_project_store.save(PROJECTS,request,validate,read_asset,write_json))
            if self.path=='/api/subclips/ordinary-copy':
                request=json.loads(self.data(2*1024**2),object_pairs_hook=subclips.held.reader_unique)
                if type(request)is not dict or set(request)!={'project','acknowledged'} or request['acknowledged'] is not True:
                    raise ValueError(subclips.UNSUPPORTED)
                d=validate(request['project'],allow_subclips=True)
                if d.get('version')!=subclips.VERSION or d[subclips.KEY]:raise ValueError(subclips.UNSUPPORTED)
                ordinary_request={k:v for k,v in d.items() if k!=subclips.KEY};ordinary_request['version']=1
                ordinary=validate(ordinary_request)
                if subclips.canonical(ordinary)!=subclips.canonical(ordinary_request):raise ValueError(subclips.UNSUPPORTED)
                with nested_project_store.LOCK:
                    copy=project_migration.make_copy(ordinary,PROJECTS,write_json)
                return self.payload(201,{'project':copy})
            if self.path=='/api/clip-groups/ordinary-copy':
                request=json.loads(self.data(2*1024**2))
                if type(request) is not dict or set(request)!={'project','acknowledged'} or request['acknowledged'] is not True:
                    raise ValueError(clip_groups.UNSUPPORTED)
                d=validate(request['project'],allow_clip_groups=True)
                if d.get('version')!=clip_groups.VERSION or d[clip_groups.KEY]:raise ValueError(clip_groups.UNSUPPORTED)
                ordinary_request={**d,'version':1};del ordinary_request[clip_groups.KEY]
                ordinary=validate(ordinary_request)
                if json.dumps(ordinary,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)!=json.dumps(ordinary_request,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False):
                    raise ValueError(clip_groups.INVALID)
                with nested_project_store.LOCK:
                    copy=project_migration.make_copy(ordinary,PROJECTS,write_json)
                return self.payload(201,{'project':copy})
            if self.path in ('/api/save','/api/render','/api/render-range','/api/nested-native/render'):
                if self.path=='/api/nested-native/render':
                    selector=nested_preview.read_request(self.data(4096))
                    if type(selector) is not dict or set(selector)!={'id','expectedRevision'}:raise ValueError(nested_project_store.BAD)
                    saved,d=nested_project_store.open_project(PROJECTS,selector['id'],validate,read_asset)
                    if selector['expectedRevision']!=saved['revision']:raise ValueError(nested_project_store.STALE)
                    request={'exportFormat':'mp4'}
                else:
                    request=json.loads(self.data(2*1024**2))
                    native_request=clip_groups.render_project(request) if self.path!='/api/save' and type(request)is dict and request.get('version')==clip_groups.VERSION else request
                    if type(native_request)is dict and native_request.get('version')==subclips.VERSION:
                        if self.path=='/api/save':
                            d=validate(native_request,allow_subclips=True)
                        else:
                            if request.get('exportFormat','mp4') not in clip_groups.FLAT_FORMATS or any(k in request for k in ('measureProgramLoudness','measureTrackLoudness','stemsMasterReference')):
                                raise ValueError(subclips.UNSUPPORTED)
                            core={k:v for k,v in native_request.items() if k not in clip_groups.RENDER_OPTIONS}
                            validated=validate(core,allow_subclips=True)
                            d={k:v for k,v in validated.items() if k!=subclips.KEY};d['version']=1
                    else:d=validate(native_request,allow_clip_groups=True)

                if self.path=='/api/save':
                    path=PROJECTS/(d['id']+'.cutstudio.json')
                    group_revision=clip_groups.revision(d) if d.get('version')==clip_groups.VERSION else None
                    subclip_revision=subclips.revision(d) if d.get('version')==subclips.VERSION else None
                    with nested_project_store.LOCK:
                        if path.exists() or path.is_symlink():
                            previous=nested_project_store.reject(load(path))
                            if type(previous)is dict and previous.get('version')==subclips.VERSION:
                                if d.get('version')!=subclips.VERSION or self.headers.get('X-Cut-Subclip-Revision')!=subclips.revision(previous):raise ValueError(subclips.UNSUPPORTED)
                            elif d.get('version')==subclips.VERSION or self.headers.get('X-Cut-Subclip-Revision') is not None:raise ValueError(subclips.UNSUPPORTED)
                            if type(previous) is dict and previous.get('version')==clip_groups.VERSION:
                                # With several sequences the format follows the open one; groups stay in the stored ones.
                                if d.get('version')!=clip_groups.VERSION and sequences.KEY not in d:raise ValueError(clip_groups.UNSUPPORTED)
                                if self.headers.get('X-Cut-Group-Revision')!=clip_groups.revision(previous):raise ValueError(clip_groups.STALE)
                            elif self.headers.get('X-Cut-Group-Revision') is not None:raise ValueError(clip_groups.STALE)
                        elif self.headers.get('X-Cut-Group-Revision') is not None or self.headers.get('X-Cut-Subclip-Revision') is not None:raise ValueError(clip_groups.STALE)
                        write_json(path,d)
                    info={'project':d,**FEATURES.saved(d)}
                    if group_revision is not None:info['groupRevision']=group_revision
                    if subclip_revision is not None:info['subclipRevision']=subclip_revision
                    return self.payload(200,info)
                export_format=request.get('exportFormat','mp4')
                if self.path=='/api/nested-native/render':project_authored_metadata.require_standard(d,special=True)
                # Special preset lanes below never reinterpret an explicit H.264 hardware request.
                if request.get('encodeAcceleration')==encode_policy.H264_POLICY and (
                        export_format!='mp4' or self.path not in ('/api/render','/api/render-range')):
                    raise ValueError(encode_policy.ERRORS['h264HardwareOnlyMp4'])
                measure_program=request.get('measureProgramLoudness',False)
                measure_track=request.get('measureTrackLoudness')
                if measure_track is not None and (not cleanid(measure_track) or export_format!=audio_stems.PRESET or
                                                  measure_program is not False or request.get('stemsMasterReference',False) is not False):
                    raise ValueError(audio_stems.TRACK_OPTION)
                if type(measure_program) is not bool or measure_program and export_format!=WAV_EXPORT:
                    raise ValueError(program_loudness.OPTION)
                audio_only=export_format in (WAV_EXPORT,audio_stems.PRESET,flac_export.PRESET)
                muted_tracks={t['id'] for t in d['tracks'] if t['muted']}
                if not audio_only and any(c['kind']=='text' and c['trackId'] not in muted_tracks and not title_typography.resolve_font(c['fontFamily']) for c in d['clips']):
                    raise ValueError('내보내기 전에 누락 글꼴을 선택해 교체하세요.')
                if export_format in (rec709_trim_crop.PRESET,rec709_export.PRESET,rec709_hard_cuts.PRESET,hdr10_copy.PRESET,hdr10_trim.PRESET,hdr10_cuts.PRESET,hdr10_crop.PRESET):
                    project_authored_metadata.require_standard(d,special=True)
                    lane={rec709_trim_crop.PRESET:rec709_trim_crop,rec709_export.PRESET:rec709_export,rec709_hard_cuts.PRESET:rec709_hard_cuts,hdr10_copy.PRESET:hdr10_copy,hdr10_trim.PRESET:hdr10_trim,hdr10_cuts.PRESET:hdr10_cuts,hdr10_crop.PRESET:hdr10_crop}[export_format]
                    FEATURES.require_plain(d,'원본 화질 복사 출력')
                    spec=lane.choose(d,request,self.path,read_asset)
                    with LOCK:
                        if sum(x['state'] in ('queued','rendering') and not x.get('preview') for x in TASKS.values())>=2:raise ValueError('다른 렌더 작업이 끝난 뒤 다시 시도하세요.')
                        token=uuid.uuid4().hex
                        TASKS[token]={'state':'queued','percent':0,'renderFormat':export_format}
                    if lane is hdr10_trim:
                        POOL.submit(render_hdr10_copy,d,spec,token,trim=True)
                    else:
                        POOL.submit({rec709_trim_crop:render_rec709_trim_crop,rec709_export:render_rec709_copy,rec709_hard_cuts:render_rec709_hard_cuts,hdr10_copy:render_hdr10_copy,hdr10_cuts:render_hdr10_cuts,hdr10_crop:render_hdr10_crop}[lane],d,spec,token)
                    FEATURES.tell_render('admitted',token,self.path,request,d)
                    return self.payload(202,{'id':token,'encodingRoute':None})
                if not isinstance(export_format,str) or export_format not in EXPORT_PROFILES and export_format not in png_sequence.PRESETS:
                    raise ValueError('지원하지 않는 내보내기 형식이에요.')
                region=None
                if self.path=='/api/render-range':
                    bounds=d['exportRange']
                    fps=d['fps']
                    end=round(track_matte.end_time(d)*fps)
                    if 'in' not in bounds or 'out' not in bounds:
                        raise ValueError('내보낼 구간의 시작과 끝을 지정하세요.')
                    region=(round(bounds['in']*fps),round(bounds['out']*fps))
                    if not 0<=region[0]<region[1]<=end:
                        raise ValueError('시작과 끝은 타임라인 안에 있고 시작이 끝보다 빨라야 해요.')
                project_fps=d['fps']
                whole_frames=round(track_matte.end_time(d)*project_fps)
                length=region[1]-region[0] if region else whole_frames
                if measure_program:program_loudness.bounds(d,whole_frames,region)
                stems_master_reference=request.get('stemsMasterReference',False)
                if type(stems_master_reference) is not bool or stems_master_reference and export_format!=audio_stems.PRESET:
                    raise ValueError(audio_stems.MASTER_OPTION)
                if export_format==audio_stems.PRESET:
                    stem_plan=audio_stems.plan(d,region,whole_frames,stems_master_reference)
                    if measure_track is not None:audio_stems.selected(stem_plan,measure_track)
                output_fps=output_cadence.choice(request.get('outputFps'),export_format,project_fps,length)
                if not audio_only and any(c.get("frameInterpolation") for c in d["clips"]):
                    clip_retime.validate_interpolation_output(export_format,output_fps,project_fps)
                    if not clip_retime.have_motion_interpolation(FFMPEG):raise ValueError(clip_retime.INTERPOLATION_ENGINE)
                output_dimensions=output_size.choice(request.get('outputSize'),export_format,(d['width'],d['height']))
                if not audio_only:
                    layer_style_output.plans(d,region,read_asset,track_matte.sources(d)[0],png_sequence.PRESET if export_format in png_sequence.PRESETS else export_format,output_dimensions)
                    rgb_video_adjustment.plan(d,region,track_matte.sources(d)[0])
                elif any(request.get(k) is not None for k in ('loudnessTarget','loudnessPeak')):
                    raise ValueError(audio_stems.LOUDNESS if export_format==audio_stems.PRESET else flac_export.LOUDNESS if export_format==flac_export.PRESET else
                                     'WAV는 편집 믹스를 그대로 저장하므로 별도 음량 정상화를 지원하지 않아요.')
                rates=export_bitrate.configuration(export_format,request.get('videoBitrateKbps'),request.get('audioBitrateKbps'))
                try:target=loudness_export.target(request.get('loudnessTarget'),export_format in png_sequence.PRESETS)
                except ValueError as exc:raise ValueError(png_sequence.msg(export_format,str(exc))) from exc
                peak=loudness_export.peak_limit(request.get('loudnessPeak'),target)
                policy=encode_policy.check_policy(request.get('encodeAcceleration','auto'))
                encode_policy.require_h264_scope(d,policy,export_format,output_fps=output_fps,
                    output_dimensions=output_dimensions,loudness_target=target)
                plan=None
                if export_format in png_sequence.PRESETS:png_sequence.plan(region,d['width'],d['height'],export_format)
                elif export_format==flac_export.PRESET:
                    listed=hardware_diagnostics.build_audio_encoders(FFMPEG)
                    if listed is None or 'flac' not in listed:raise ValueError(flac_export.UNAVAILABLE)
                elif not audio_only:
                    listed=hardware_diagnostics.build_encoders(FFMPEG)
                    plan=encode_policy.choose(export_format,policy,EXPORT_PROFILES[export_format][2],listed).require()
                route_info=plan.public() if plan else None
                with LOCK:
                    if sum(x['state'] in ('queued','rendering') and not x.get('preview') for x in TASKS.values())>=2:raise ValueError('다른 렌더 작업이 끝난 뒤 다시 시도하세요.')
                    token=uuid.uuid4().hex
                    TASKS[token]={'state':'queued','percent':0,'renderFormat':export_format}
                    if route_info:
                        TASKS[token].update(encodeAcceleration=policy,encoderCodec=route_info['encoder'],encoderPath=route_info['path'])
                POOL.submit(render,d,token,region,export_format,encoding_plan=plan,loudness_target=target,loudness_peak=peak,rates=rates,output_fps=output_fps,output_dimensions=output_dimensions,stems_master_reference=stems_master_reference,measure_program=measure_program,measure_track=measure_track)
                FEATURES.tell_render('admitted',token,self.path,request,d)
                return self.payload(202,{'id':token,'encodingRoute':route_info})
            self.close_connection=True
            return self.payload(404,{'error':'요청을 찾지 못했어요.'})
        except (BrokenPipeError,ConnectionResetError):return
        except (ValueError,OSError,subprocess.SubprocessError) as e:
            self.close_connection=True
            return self.payload(400,{'error':str(e)})

FEATURES = studio_features.load(globals())

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8768)
    parser.add_argument('--seed',action='store_true')
    args=parser.parse_args()
    with LocalServer(('127.0.0.1',args.port),Handler) as server:
        seed()
        print(f'http://127.0.0.1:{server.server_port}/',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass

if __name__=='__main__':main()
