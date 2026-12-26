"""Narrow AMWA AS-01 §12.17 constant Mono Audio Gain clip operation.

https://static.amwa.tv/as-01-aaf-edit-protocol-spec.pdf#page=45
Offline mono PCM16. Stacking requires exact native product. Values use native renderer
six-decimal precision; no keyframes, fades or plug-in state.
"""
from fractions import Fraction
import math

OP='9d2ea894-0968-11d3-8a38-0050040ef7d2'
AMP='e4962321-2267-11d3-8a4c-0050040ef7d2'
RATIONAL='03010100-0000-0000-060e-2b3401040101'
SCALE=1_000_000


def ppm(value):
    if type(value) not in (int,float) or not 0<=value<=2 or not math.isfinite(value) or float(f'{value:.6f}')!=value:
        raise ValueError('unsupported')
    return round(value*SCALE)


def track_ppm(tenths):
    # The native render uses volume={value:.6f}. Frames on this track have
    # unity clip volume, so this is the exact scalar it passes to FFmpeg.
    return round(float(f'{10**(tenths/200):.6f}')*SCALE)


TRACK_GAINS={track_ppm(n):n for n in range(-360,121)}
assert len(TRACK_GAINS)==481


def exact_stack(track,clip):
    # AS-01 §12.17.4 multiplies both declared factors before saturation.
    # Compare that rational product, not a rounded approximation, with the
    # native mixer's single six-decimal coefficient calculated from dB.
    tenths=TRACK_GAINS[track]
    native=round(float(f'{(clip/SCALE)*10**((tenths/10)/20):.6f}')*SCALE)
    return track*clip==native*SCALE


def wrap(f,clip,value):
    from aaf2.auid import AUID
    op=f.dictionary.lookup_operationdef(AUID(OP))
    if op is None:
        param=f.create.ParameterDef(AUID(AMP),'Amplitude multiplier',typedef='Rational')
        f.dictionary.register_def(param)
        op=f.create.OperationDef(AUID(OP),'Mono Audio Gain')
        op.media_kind='Sound'
        op.number_inputs=1
        op['IsTimeWarp'].value=False
        op['Bypass'].value=1
        op.parameters.append(param)
        f.dictionary.register_def(op)
    group=f.create.OperationGroup(AUID(OP),clip.length,'Sound')
    group.segments.append(clip)
    group.parameters.append(f.create.ConstantValue(AUID(AMP),Fraction(value,SCALE)))
    return group


def unwrap(group,check,*,track=False):
    from aaf2 import components as c, misc
    op=group.operation
    check(str(op.auid)==OP and op.media_kind=='Sound' and op.number_inputs==1 and
          op['IsTimeWarp'].value is False and op['Bypass'].value==1 and len(op.parameters)==1 and
          len(group.segments)==1 and len(group.parameters)==1)
    # Optional private effect metadata, alternate effects, or rendering are not interpreted.
    check(all(group.get(k,allkeys=False) is None for k in ('Rendering','BypassOverride')) and
          op.get('DegradeTo',allkeys=False) is None)
    decl=next(iter(op.parameters))
    parameter=next(iter(group.parameters))
    check(str(decl.auid)==AMP and str(decl.typedef.auid)==RATIONAL and type(parameter) is misc.ConstantValue and
          str(parameter.parameterdef.auid)==AMP and str(parameter.parameterdef.typedef.auid)==RATIONAL)
    prop=parameter['Value']
    check(len(prop.data)==25 and str(prop.typedef.decode_typedef(prop.data).auid)==RATIONAL)
    value=parameter.value*SCALE
    check(value.denominator==1)
    check(value.numerator in TRACK_GAINS if track else 0<=value<=2*SCALE)
    clip=next(iter(group.segments))
    check(type(clip) is (c.Sequence if track else c.SourceClip) and clip.length==group.length and clip.media_kind=='Sound')
    return clip,value.numerator


def unwrap_audio_only_clip(group,check):
    """Exact app-supported AS-01 constant mono effect, not a general plug-in."""
    # Pinned pyaaf2 model/classdefs.py OperationGroup, OperationDefinition,
    # ParameterDefinition and ConstantValue property names. Do not drop
    # optional component comments, KLV, attributes or extra effect state.
    check(set(group.keys())<={'ObjClass','DataDefinition','Length','Operation','InputSegments','Parameters'})
    clip,value=unwrap(group,check)
    op=group.operation;decl=next(iter(op.parameters));parameter=next(iter(group.parameters))
    check(set(op.keys())<={'ObjClass','Identification','Name','DataDefinition','IsTimeWarp','NumberInputs','Bypass','ParametersDefined'}
          and op.name=='Mono Audio Gain')
    for definition in (decl,parameter.parameterdef):
        check(set(definition.keys())<={'ObjClass','Identification','Name','Type'}
              and definition.name=='Amplitude multiplier')
    check(set(parameter.keys())<={'ObjClass','Definition','Value'} and value!=SCALE)
    return clip,value


# AS-01 §12.19: omitted Level means the canonical linear 0→1 ramp.
DISSOLVE='0c3bea41-fc05-11d2-8a29-0050040ef7d2'
LEVEL='e4962320-2267-11d3-8a4c-0050040ef7d2'


def dissolve(f,span):
    from aaf2.auid import AUID
    # The paired stereo writer emits a mono dissolve for each physical lane.
    op=f.dictionary.lookup_operationdef(AUID(DISSOLVE))
    if op is None:
        level=f.create.ParameterDef(AUID(LEVEL),'Level',typedef='Rational')
        f.dictionary.register_def(level)
        op=f.create.OperationDef(AUID(DISSOLVE),'Mono Audio Dissolve')
        op.media_kind='Sound'
        op.number_inputs=2
        op['IsTimeWarp'].value=False
        op.parameters.append(level)
        f.dictionary.register_def(op)
    transition=f.create.Transition('Sound',span)
    transition.cutpoint=span//2
    transition['OperationGroup'].value=f.create.OperationGroup(AUID(DISSOLVE),span,'Sound')
    return transition


def check_dissolve(transition,check):
    from aaf2.components import OperationGroup
    group=transition['OperationGroup'].value
    check(type(group) is OperationGroup and group.media_kind=='Sound' and group.length==transition.length and
          transition.cutpoint==transition.length//2 and all(group.get(k,allkeys=False) is None for k in
              ('InputSegments','Parameters','Rendering','BypassOverride')))
    op=group.operation
    check(str(op.auid)==DISSOLVE and op.media_kind=='Sound' and op.number_inputs==2 and
          op['IsTimeWarp'].value is False and op.get('Bypass',allkeys=False) is None and
          op.get('DegradeTo',allkeys=False) is None and len(op.parameters)==1)
    level=next(iter(op.parameters))
    check(str(level.auid)==LEVEL and str(level.typedef.auid)==RATIONAL)
