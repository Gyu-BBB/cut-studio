"""Transparent full-canvas layers for whole tracks in the render graph.

A track that needs a picture of its own, because an effect stack or a blend rule
applies to the track as a whole, is not composited straight onto the programme.
Its clips are drawn onto transparent layers first.  Each finished layer is then
processed and merged over the tracks below.

A layer is straight-alpha RGBA on the constant programme clock that starts at
frame 0, so frame numbers and timestamps are timeline frames.  A clip with its own
blend mode has to meet the lower tracks after the track stack, so it cannot share a
layer with the clips it overlaps; ``group`` finds the smallest set of layers.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
import graphic_blend
from transitions import MATCH, SPATIAL, wrap_motion_match, wrap_spatial_transition, wrap_transition

NORMAL='normal'
EPS=1e-4
PARTNER='트랙 효과가 있는 트랙에서는 혼합 모드를 쓰는 클립과 푸시·슬라이드·모션 연결 전환을 이어 쓸 수 없어요. 혼합을 보통으로 바꾸거나 다른 전환을 선택하세요.'


@dataclass(frozen=True)
class Rule:
    """What happens to a finished layer of one track.

    ``process(layer)`` appends filters to the graph and returns the new label.  ``mode`` and
    ``opacity`` apply when the layer is merged; a clip's own blend mode wins over ``mode``.
    ``blend`` builds the merge of a mode other than normal, with the signature of
    ``graphic_blend.render_filters``.
    """
    process: object = None
    mode: str = NORMAL
    opacity: float = 1
    blend: object = graphic_blend.render_filters


@dataclass
class Layer:
    tag: str
    rule: Rule
    mode: str
    windows: list
    label: str | None = None


def overlap(a,b):
    return a['start']<b['start']+b['duration']-EPS and b['start']<a['start']+a['duration']-EPS


def group(clips):
    """Split the clips of one track, given from bottom to top, into ``[mode, clips]`` layers."""
    layers=[]
    for clip in clips:
        mode=clip.get('blendMode') or NORMAL
        home=None
        for layer in reversed(layers):
            busy=any(overlap(clip,other) for other in layer[1])
            if layer[0]==mode and (mode==NORMAL or not busy):home=layer
            if busy:break
        if home is None:
            home=[mode,[]];layers.append(home)
        home[1].append(clip)
    return layers


def windows(clips,fps,frames,region=None):
    """Merged half-open frame ranges in which one of the clips is visible."""
    low,high=region or (0,frames)
    found=[]
    for clip in clips:
        first=max(low,math.ceil(clip['start']*fps-EPS))
        last=min(high,math.ceil((clip['start']+clip['duration'])*fps-EPS))
        if first<last:found.append((first,last))
    merged=[]
    for first,last in sorted(found):
        if merged and first<=merged[-1][1]:merged[-1]=(merged[-1][0],max(merged[-1][1],last))
        else:merged.append((first,last))
    return merged


def during(ranges):
    """FFmpeg expression that is true on the frames of ``ranges``."""
    return '+'.join(f'gte(n,{first})*lt(n,{last})' for first,last in ranges)


def canvas(stage,label):
    """An empty transparent picture for every programme frame."""
    return f'color=c=black@0:s={stage.width}x{stage.height}:r={stage.fps}:d={stage.duration:.6f},format=rgba[{label}]'


def merge(stage,below,front,tag,ranges,*,mode=NORMAL,opacity=1,blend=graphic_blend.render_filters):
    """Composite one finished layer over the lower tracks and return the new programme label.

    ``front`` needs no frames outside ``ranges``.  ``stage`` provides graph, width, height,
    fps, duration and transparent.
    """
    if not 0<=opacity<=1:raise ValueError('invalid layer opacity')
    if opacity!=1:
        stage.graph.append(f'[{front}]colorchannelmixer=aa={opacity:.6f}[{tag}_fade]');front=f'{tag}_fade'
    # The programme below may lack its first frames (cached preview), so this window is given in time.
    shown='+'.join(f'gte(t,{(first-.5)/stage.fps:.9f})*lt(t,{(last-.5)/stage.fps:.9f})' for first,last in ranges)
    place=f"overlay=x=0:y=0:enable='{shown}':eof_action=pass:repeatlast=0:format=auto"
    if mode==NORMAL:
        straight=':alpha=straight' if stage.transparent else ''
        stage.graph.append(f'[{below}][{front}]{place}{straight}[{tag}_over]')
        return f'{tag}_over'
    # A blend reads the foreground on every frame, so fill the gaps with clear frames.
    stage.graph.append(canvas(stage,f'{tag}_clear'))
    stage.graph.append(f'[{tag}_clear][{front}]{place}:alpha=straight[gbfront{tag}]')
    first,last=ranges[0][0]/stage.fps-1e-6,ranges[-1][1]/stage.fps+1e-6
    stage.graph.extend(blend(below,tag,mode,first,last-first,stage.transparent))
    return f'v{tag}'


def dip(stage,label,index,transition,start):
    """Cover the layer with black or white and uncover it again.  Returns the new label."""
    first,last=(math.ceil(at*stage.fps-1e-6) for at in (start,start+transition['duration']))
    level=0 if transition['kind']=='dipBlack' else 255
    half=transition['duration']/2
    passed=f'(T-{start:.12f})/{half:.12f}'
    # One flat colour per frame: calculate 16x16 pixels and enlarge them.
    stage.graph.append(f'color=c=black:s=16x16:r={stage.fps},trim=end_frame={max(1,last-first)},settb=1/{stage.fps},setpts=N+{first},format=gbrap,'
        f"geq=r={level}:g={level}:b={level}:a='floor(255*clip(if(lt({passed},1),{passed},2-{passed}),0,1)+.5)':interpolation=nearest,"
        f'scale={stage.width}:{stage.height}:flags=neighbor,format=rgba[dip{index}]')
    shown=during([(first,last)])
    stage.graph.append(f"[{label}][dip{index}]overlay=x=0:y=0:enable='{shown}':eof_action=pass:repeatlast=0:"
                       f'format=auto:alpha=straight[dipped{index}]')
    return f'dipped{index}'


class TrackLayers:
    """Owns the layers of one render.  ``rules`` maps a track ID to its ``Rule``.

    The renderer calls ``advance`` before every clip and once more with None.  It draws a clip
    for which ``holds`` is true through ``place`` or ``over``, and every other clip as before.
    """
    def __init__(self,stage,clips,rules):
        self.stage=stage
        self.open=None
        self.tracks={}
        self.home={}
        for number,(track,rule) in enumerate(rules.items()):
            rows=[]
            members=[c for c in clips if c['trackId']==track and c['kind']!='audio']
            for mode,part in group(members):
                shown=windows(part,stage.fps,stage.frames,stage.region)
                if not shown:continue
                layer=Layer(f'layer{number}x{len(rows)}',rule,rule.mode if mode==NORMAL else mode,shown)
                rows.append(layer)
                self.home.update((clip['id'],layer) for clip in part)
            if rows:self.tracks[track]=rows

    def holds(self,clip):
        return clip['id'] in self.home

    def advance(self,track,below):
        """Merge the open track when the next clip belongs to another one.  Returns the programme label."""
        if track==self.open:return below
        for layer in self.tracks.pop(self.open,()):
            if layer.label is None:continue
            front=layer.rule.process(layer) if layer.rule.process else layer.label
            below=merge(self.stage,below,front,layer.tag,layer.windows,mode=layer.mode,
                        opacity=layer.rule.opacity,blend=layer.rule.blend)
        self.open=track
        return below

    def _base(self,clip):
        layer=self.home[clip['id']]
        if layer.label is None:
            layer.label=layer.tag
            self.stage.graph.append(canvas(self.stage,layer.tag))
        return layer

    def over(self,clip,front,overlay,out):
        """Draw a full-canvas foreground with a ready overlay filter."""
        layer=self._base(clip)
        self.stage.graph.append(f'[{layer.label}][{front}]{overlay}[{out}]')
        layer.label=out

    def place(self,index,clip,transition,x,y,visibility):
        """Draw ``[clip{index}]`` with its transition.  ``x``, ``y`` and ``visibility`` are expressions."""
        layer=self._base(clip);graph=self.stage.graph;start=clip['start']
        out=f'v{index}'
        def draw(front,shown):
            return (f"[{layer.label}][{front}]overlay=x='{x}':y='{y}':enable='{shown}':"
                    f'eof_action=pass:repeatlast=0:format=auto:alpha=straight[{out}]')
        kind=transition['kind'] if transition else None
        if kind in SPATIAL or kind==MATCH:
            if self.home.get(transition['fromId']) is not layer:raise ValueError(PARTNER)
        if kind is None:
            graph.append(draw(f'clip{index}',visibility))
        elif kind.startswith('wipe') or self.stage.transparent:
            parts,out=wrap_transition(layer.label,draw(f'clip{index}',visibility),index,transition,start,transparent=True)
            graph.extend(parts)
        elif kind in SPATIAL:
            parts,out=wrap_spatial_transition(layer.label,index,clip,transition,x,y,layer=True)
            graph.extend(parts)
        elif kind==MATCH:
            parts,out=wrap_motion_match(layer.label,draw(f'clip{index}',visibility),index,transition,start,layer=True)
            graph.extend(parts)
        elif kind=='dissolve':
            # On an empty layer this fade is the same mix as blending the two whole pictures.
            graph.append(f"[clip{index}]fade=t=in:st={max(0,start-1e-6):.9f}:d={transition['duration']:.9f}:alpha=1[clipin{index}]")
            graph.append(draw(f'clipin{index}',visibility))
        else:
            middle=math.ceil((start+transition['duration']/2)*self.stage.fps-1e-6)
            graph.append(draw(f'clip{index}',f'({visibility})*gte(n,{middle})'))
            out=dip(self.stage,out,index,transition,start)
        layer.label=out
