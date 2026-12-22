"""Narrow AMWA AS-01 §12.17 constant Mono Audio Gain clip operation.

https://static.amwa.tv/as-01-aaf-edit-protocol-spec.pdf#page=45
This is an offline, mono PCM16 clip only. Values use the native renderer's
six-decimal precision; no track gain, keyframes, fades or plug-in state.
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


def unwrap(group,check):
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
    check(value.denominator==1 and 0<=value<=2*SCALE)
    clip=next(iter(group.segments))
    check(type(clip) is c.SourceClip and clip.length==group.length)
    return clip,value.numerator
