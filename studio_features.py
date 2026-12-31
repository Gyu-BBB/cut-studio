"""Registry that lets self-contained feature modules extend the local server.

``server.py`` owns the HTTP boundary, the project validator and the renderer.
Feature modules add routes, optional project fields, effects and render stages
through this registry.  They must never ``import server``: when the app runs,
``server.py`` is ``__main__``, so importing it again would create a second copy
of its task table, locks and worker pools.  Use the live ``app`` view instead.

A feature module defines ``register(registry)``.  Every hook is optional.
"""
from __future__ import annotations
import importlib
import json
import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

PREFIX='/api/x/'
NAME=re.compile(r'[a-z][a-z0-9-]{0,40}(?:/[a-z0-9][a-z0-9-]{0,60}){0,3}\Z')
FIELD=re.compile(r'[a-z][A-Za-z0-9]{1,40}\Z')
TAIL=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
COMPANION=re.compile(r'(?:\.[A-Za-z0-9-]{1,40}){0,2}\.(?:srt|vtt|sbv|ass)\Z')
INVALID_BODY='요청 형식이 올바르지 않아요.'

# Loaded in this order.  Render stages run by their own ``order`` value.
MODULES=(
    'video_effects_key','video_effects_color','video_effects_detail','video_effects_geometry',
    'video_effects_overlay','audio_effects','audio_ducking','effect_keyframes',
    'effect_scopes','tracker_links','track_composite','luma_wipes',
    'caption_tracks','title_templates','sequences','edit_targets',
    'bin_metadata','marker_details','asset_relink','project_versions',
    'preview_cache','cache_manager','render_manifest','output_profiles',
    'media_thumbnails','scene_detect','media_transcode','media_generators',
    'stream_mapping','audio_recording','speech_captions','clip_library',
    'kdenlive_project','audio_scrub',
    'marker_exchange','waveform_channels','timeline_telemetry',
)


class App:
    """Read-only live view of the server module's globals."""
    __slots__=('_names',)

    def __init__(self,names):
        object.__setattr__(self,'_names',names)

    def __getattr__(self,name):
        try:return self._names[name]
        except KeyError:raise AttributeError(name) from None

    def __setattr__(self,name,value):
        raise AttributeError('The server view is read-only.')


def unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError(INVALID_BODY)
        out[key]=value
    return out


def reject_constant(_):
    raise ValueError(INVALID_BODY)


class Request:
    """One authorised loopback request handed to a feature route."""
    def __init__(self,handler,app,method,query,tail):
        self.handler,self.app,self.method,self.query,self.tail=handler,app,method,query,tail

    def arg(self,name,default=None):
        return self.query.get(name,[default])[0]

    def body(self,limit=64*1024):
        return self.handler.data(limit)

    def json(self,limit=64*1024,*,keys=None,optional=()):
        """Strict JSON object: no duplicate keys, NaN or unexpected fields."""
        try:value=json.loads(self.body(limit),object_pairs_hook=unique,parse_constant=reject_constant)
        except (UnicodeDecodeError,json.JSONDecodeError,RecursionError):raise ValueError(INVALID_BODY) from None
        if type(value) is not dict:raise ValueError(INVALID_BODY)
        if keys is not None and not set(keys)<=set(value)<=set(keys)|set(optional):raise ValueError(INVALID_BODY)
        return value

    def reply(self,status,value):
        return self.handler.payload(status,value)

    def file(self,path,*,download=False,body=None):
        return self.handler.file(Path(path),downloadable=download,approved_body=body)


class Registry:
    def __init__(self,app):
        self.app=app
        self.routes={'GET':{},'POST':{}}
        self.root={};self.track={};self.clip={};self.marker={}
        self.effects={}
        self._prepare=[];self._video_tail=[];self._audio_tail=[];self._clip_audio=[];self._remap=[];self._in_use=[];self._after_save=[]
        self._companions=[];self._render=[];self._track_layer=[]

    # -- HTTP ---------------------------------------------------------------
    def _route(self,method,name,fn):
        base=name.removesuffix('/*')
        if not NAME.match(base) or name in self.routes[method]:raise ValueError('invalid feature route '+name)
        self.routes[method][name]=fn

    def get(self,name,fn):
        """``fn(request)`` returns a JSON value, ``(status, value)`` or None when it already replied.

        A name ending in ``/*`` accepts one more path piece, available as ``request.tail``.
        """
        self._route('GET',name,fn)

    def post(self,name,fn):
        self._route('POST',name,fn)

    def find(self,method,route):
        if not route.startswith(PREFIX):return None
        name=route[len(PREFIX):]
        table=self.routes['GET' if method=='HEAD' else method]
        if name in table:return table[name],None
        head,_,tail=name.rpartition('/')
        if head+'/*' in table and TAIL.match(tail):return table[head+'/*'],tail
        return None

    def dispatch(self,handler,method,route,query):
        """Serve a feature route.  Returns False when no feature owns it."""
        found=self.find(method,route)
        if found is None:return False
        fn,tail=found
        result=fn(Request(handler,self.app,method,query,tail))
        if result is None:return True
        status,value=result if type(result) is tuple else (200,result)
        handler.payload(status,value)
        return True

    # -- Project fields -----------------------------------------------------
    def _field(self,table,key,fn):
        if not FIELD.match(key) or key in table:raise ValueError('invalid feature field '+key)
        table[key]=fn

    def root_field(self,key,fn):
        """``fn(value, context)`` returns the normalised value, or None to leave the field out."""
        self._field(self.root,key,fn)

    def track_field(self,key,fn):
        """``fn(value, track, context)``; ``track`` is the already validated track."""
        self._field(self.track,key,fn)

    def clip_field(self,key,fn):
        """``fn(value, clip, context)``; ``clip`` is the already validated clip."""
        self._field(self.clip,key,fn)

    def marker_field(self,key,fn):
        """``fn(value, marker, context)``; ``marker`` is the already validated marker."""
        self._field(self.marker,key,fn)

    def normalize(self,raw,result):
        """Copy the registered optional fields from ``raw`` into the validated ``result``."""
        context=SimpleNamespace(app=self.app,raw=raw,result=result,fps=result['fps'],
            width=result['width'],height=result['height'],
            tracks={t['id']:t for t in result['tracks']},clips={c['id']:c for c in result['clips']},
            markers={m['id']:m for m in result.get('markers',[])},assets={a['id']:a for a in result['assets']})
        for table,name in ((self.track,'tracks'),(self.clip,'clips'),(self.marker,'markers')):
            if not table or type(raw.get(name)) is not list:continue
            rows=getattr(context,name)
            for item in raw[name]:
                target=rows.get(item.get('id')) if type(item) is dict else None
                if target is None:continue
                for key,fn in table.items():
                    if key not in item:continue
                    value=fn(item[key],target,context)
                    if value is not None:target[key]=value
        for key,fn in self.root.items():
            if key not in raw:continue
            value=fn(raw[key],context)
            if value is not None:result[key]=value
        return result

    def remap_assets(self,fn):
        """``fn(project, mapping)`` rewrites asset IDs held in a feature's own fields."""
        self._remap.append(fn)

    def apply_remap(self,project,mapping):
        for fn in self._remap:fn(project,mapping)
        return project

    def in_use(self,fn):
        """``fn(project)`` returns a Korean feature name when the project uses something that
        only this renderer reproduces, otherwise None.  Copy and exchange exports then refuse
        instead of dropping it silently.  Effect types are covered automatically."""
        self._in_use.append(fn)

    def on_render(self,*,admitted=None,encoded=None):
        """Watch renders without changing them.

        ``admitted(token, route, request, project)`` runs after the server accepted a render.
        ``encoded(token, args, log, code)`` runs when its FFmpeg process has ended and the
        working folder, with the ``log`` file, still exists.
        """
        self._render.append({'admitted':admitted,'encoded':encoded})

    def tell_render(self,event,*details):
        """An observer that fails must never break the render it watches."""
        for row in self._render:
            if row[event] is None:continue
            try:row[event](*details)
            except Exception as error:print(f'render observer: {error!r}',file=sys.stderr,flush=True)

    def used(self,project):
        names=[]
        for clip in project['clips']:
            for effect in clip.get('effects') or []:
                spec=self.effects.get(effect['type'])
                if spec is not None and effect['enabled'] and spec.label not in names:names.append(spec.label)
        for fn in self._in_use:
            name=fn(project)
            if name and name not in names:names.append(name)
        return names

    def require_plain(self,project,target):
        names=self.used(project)
        if names:raise ValueError(f"{', '.join(names[:4])} 기능은 {target}에서 보존할 수 없어요. MP4 같은 합성 출력이나 컷 스튜디오 프로젝트를 사용하세요.")

    def after_save(self,fn):
        """``fn(project)`` runs after an ordinary save wrote the project file.

        It may return extra reply fields.  It must not raise: the save has already succeeded."""
        self._after_save.append(fn)

    def saved(self,project):
        extra={}
        for fn in self._after_save:extra.update(fn(project) or {})
        return extra

    # -- Rendering ----------------------------------------------------------
    @staticmethod
    def _add(rows,fn,order):
        rows.append((order,len(rows),fn));rows.sort(key=lambda row:row[:2])

    def prepare(self,fn,order=100):
        """``fn(project, options)`` returns the project to render.  Never mutate the input."""
        self._add(self._prepare,fn,order)

    def video_tail(self,fn,order=100):
        """``fn(project, label, stage)`` appends to ``stage.graph`` and returns the new video label."""
        self._add(self._video_tail,fn,order)

    def audio_tail(self,fn,order=100):
        """``fn(project)`` returns FFmpeg audio filters for the programme mix, before the limiter."""
        self._add(self._audio_tail,fn,order)

    def clip_audio(self,fn,order=100):
        """``fn(clip)`` returns FFmpeg audio filters applied to one clip before its fades.

        A negative ``order`` runs before the clip's own ``audioFX``, the others run after it."""
        self._add(self._clip_audio,fn,order)

    def companions(self,fn):
        """``fn(project, options)`` returns ``[(ending, text)]`` text files to save beside the finished
        export, for example ``('.ko.srt', '...')``.  ``project`` is the one before any ``prepare``."""
        self._companions.append(fn)

    def companion_files(self,project,**options):
        options=SimpleNamespace(**options)
        files=[row for fn in self._companions for row in fn(project,options)]
        if any(not COMPANION.match(ending) for ending,_ in files):raise ValueError('invalid companion file')
        return files

    def publish_companions(self,output,files):
        """Task fields for the files saved beside ``output``.  The export itself stays complete when this fails."""
        saved=[]
        try:
            for ending,text in files:
                target=output.with_name(output.stem+ending);part=target.with_name(target.name+'.part')
                try:
                    part.write_text(text,encoding='utf-8',newline='\n');os.replace(part,target);saved.append(target)
                finally:part.unlink(missing_ok=True)
        except OSError:
            for target in saved:
                try:target.unlink()
                except OSError:pass
            return {'companionError':'영상은 저장했지만 자막 파일을 저장하지 못했어요. 저장 공간을 확인하세요.'}
        if not saved:return {}
        return {'companions':[{'filename':target.name,'url':'/exports/'+quote(target.name)} for target in saved]}

    def track_layer(self,fn):
        """``fn(track, stage)`` returns keyword arguments for ``track_layers.Rule``, or None.

        A track with a rule is composited on transparent layers of its own.  The finished layers are
        processed and then merged over the lower tracks.  Later hooks override earlier ones."""
        self._track_layer.append(fn)

    def effect(self,kind,normalize,render,*,temporal=False,label=None):
        """Add a visual effect type.

        ``normalize(item)`` returns the effect's own parameters.  ``render(chain, effect, stage)``
        returns the next filter chain (a list whose first item starts with an input label).
        ``temporal`` effects read neighbouring frames or change over time, so a still image
        carrying one is not collapsed to a single processed frame.
        """
        if not FIELD.match(kind) or kind in self.effects:raise ValueError('invalid feature effect '+kind)
        self.effects[kind]=SimpleNamespace(kind=kind,normalize=normalize,render=render,temporal=temporal,label=label or kind)

    def is_static_effect(self,effect):
        spec=self.effects.get(effect['type'])
        return spec is not None and effect['enabled'] and not spec.temporal

    def prepare_render(self,project,**options):
        options=SimpleNamespace(**options)
        for _,_,fn in self._prepare:project=fn(project,options)
        return project

    def apply_effect(self,chain,effect,stage):
        return self.effects[effect['type']].render(chain,effect,stage)

    def finish_video(self,project,label,stage):
        for _,_,fn in self._video_tail:label=fn(project,label,stage)
        return label

    def track_rules(self,project,stage):
        """The ``track_layers.Rule`` of every track that asked for a layer of its own."""
        from track_layers import Rule
        rules={}
        for track in project['tracks']:
            parts={}
            for fn in self._track_layer:parts.update(fn(track,stage) or {})
            if parts:rules[track['id']]=Rule(**parts)
        return rules

    def _filters(self,rows,value):
        found=[]
        for _,_,fn in rows:
            part=fn(value)
            if part:found.extend([part] if isinstance(part,str) else part)
        return found

    def finish_audio(self,project):
        """Filters for the programme mix, each followed by a comma so they precede the limiter."""
        return ''.join(part+',' for part in self._filters(self._audio_tail,project))

    def clip_audio_prefix(self,clip):
        return ''.join(','+part for part in self._filters([row for row in self._clip_audio if row[0]<0],clip))

    def clip_audio_suffix(self,clip):
        return ''.join(','+part for part in self._filters([row for row in self._clip_audio if row[0]>=0],clip))


def load(names):
    """Create the registry and register every available feature module."""
    registry=Registry(App(names))
    for name in MODULES:
        module=importlib.import_module(name)
        module.register(registry)
    import native_project_effects
    native_project_effects.EXTRA_EFFECTS.update(registry.effects)
    import subclips
    subclips.EXTRA_ROOT.update(registry.root)
    return registry
