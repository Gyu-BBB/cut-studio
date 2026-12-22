"""Narrow static HDR10 compatibility for two explicit fixed-peak PQ recipes."""
from fractions import Fraction

MASTERING='Mastering display metadata'
LIGHT='Content light level metadata'
PEAKS=(1000,4000)
LEGACY_SIDE={'H.264 User Data Unregistered SEI message','H.265 User Data Unregistered SEI message',
             'H.26[45] User Data Unregistered SEI message'}
FIELDS=('red_x','red_y','green_x','green_y','blue_x','blue_y','white_point_x','white_point_y',
        'min_luminance','max_luminance','max_content','max_average')
SIDEDATA_QUERY=':frame_side_data=side_data_type,'+','.join(FIELDS)
UNSUPPORTED=('PQ의 HDR10 표시 정보는 D65 기반 P3 또는 BT.2020, 기준 최대 1000 또는 4000니트, 유효한 밝기값이 '
             '모든 프레임에 일치하는 정적 HEVC 태그만 지원해요.')
RGBW={
    'P3-D65':(34000,16000,13250,34500,7500,3000,15635,16450),
    'BT.2020-D65':(35400,14600,8500,39850,6550,2300,15635,16450),
}


def _entry(row):
    try:
        raw=[row[k] for k in FIELDS[:10]]
        if any(type(x) is not str or len(x)>24 for x in raw):raise ValueError(UNSUPPORTED)
        values=tuple(map(Fraction,raw))
        gamut=next((name for name,values_i in RGBW.items()
                    if values[:8]==tuple(Fraction(i,50000) for i in values_i)),None)
        black,peak=values[8:]
        if not gamut or peak not in PEAKS or not 0<=black<=Fraction(5,100):
            raise ValueError(UNSUPPORTED)
        return {'primaries':gamut,'minimumNits':float(black),'peakNits':int(peak)}
    except (KeyError,TypeError,ZeroDivisionError,ValueError) as exc:
        raise ValueError(UNSUPPORTED) from exc


def _light(row,allow_unknown=False):
    a,b=row.get('max_content'),row.get('max_average')
    if type(a) is not int or type(b) is not int or not (0<b<=a<=max(PEAKS) or allow_unknown and a==b==0):
        raise ValueError(UNSUPPORTED)
    return {'maxContentNits':a,'maxAverageNits':b}


def _metadata(items,*,is_frame,allow_unknown=False):
    result={}
    found=set()
    for row in items:
        kind=row.get('side_data_type')
        if is_frame and kind in LEGACY_SIDE:continue
        if kind in found or kind not in (MASTERING,LIGHT):raise ValueError(UNSUPPORTED)
        found.add(kind)
        result.update(_entry(row) if kind==MASTERING else _light(row,allow_unknown))
    if is_frame and found and found!={MASTERING,LIGHT}:raise ValueError(UNSUPPORTED)
    return result


def verify(stream,frames,*,allow_unknown=False):
    stream_tags=stream.get('side_data_list',[])
    observed=_metadata(stream_tags,is_frame=False,allow_unknown=allow_unknown)
    per_frame=[_metadata(f.get('side_data_list',[]),is_frame=True,allow_unknown=allow_unknown) for f in frames]
    if not observed and not any(per_frame):return None  # previous plain PQ path
    reference=per_frame[0]
    if (not reference or reference['maxContentNits']>reference['peakNits']
            or any(t!=reference for t in per_frame)
            or any(reference.get(k)!=v for k,v in observed.items())
            or stream.get('codec_name')!='hevc' or stream.get('codec_tag_string') not in ('hev1','hvc1')
            or stream.get('profile')!='Main 10' or stream.get('field_order','progressive') not in ('progressive','unknown')
            or stream.get('sample_aspect_ratio','1:1') not in ('1:1','N/A')
            or any(f.get('interlaced_frame')!=0 for f in frames)):
        raise ValueError(UNSUPPORTED)
    return reference
