"""Display-referred SDR grade shared by the renderer's bounded RGB LUT."""
from __future__ import annotations

import math
from pathlib import Path

TYPE = 'sdrGrade'
SIZE = 33
MAX_VARIANTS = 64
LUMA = (.2126,.7152,.0722)


def active(settings):
    return settings.get('type') == TYPE and settings.get('enabled') is not False and any(key(settings))


def key(settings):
    return tuple(settings.get(name,0) for name in ('exposure','temperature','tint','highlights'))


def to_linear(v):
    return v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4


def to_code(v):
    v=max(0,min(1,v))
    return 12.92*v if v <= .0031308 else 1.055*v**(1/2.4)-.055


def _finite(v,lo,hi):
    if type(v) not in (int,float) or (type(v) is float and not math.isfinite(v)):
        return 0
    return max(lo,min(hi,v))


class Grade:
    def __init__(self, exposure=0, temperature=0, tint=0, highlights=0):
        exp=2**_finite(exposure,-3,3)
        temp=.6*_finite(temperature,-100,100)/100
        magenta=_finite(tint,-100,100)/100
        rgb=(2**(temp+.4*magenta),2**(-.35*magenta),2**(-temp+.4*magenta))
        norm=sum(c*w for c,w in zip(rgb,LUMA))
        self.gain=tuple(exp*c/norm for c in rgb)
        self.high=1.25*_finite(highlights,-100,100)/100

    def grade_linear(self,r,g,b):
        r*=self.gain[0];g*=self.gain[1];b*=self.gain[2]
        if self.high:
            l=.2126*r+.7152*g+.0722*b
            x=max(0,min(1,(l-.18)/.70))
            amount=2**(self.high*x*x*(3-2*x))
            r*=amount;g*=amount;b*=amount
        return (to_code(r),to_code(g),to_code(b))

    def rgb(self,r,g,b):
        return self.grade_linear(to_linear(r),to_linear(g),to_linear(b))


def write_cube(path: Path, values):
    grade=Grade(*values)
    levels=[to_linear(i/(SIZE-1)) for i in range(SIZE)]
    with path.open('x',encoding='ascii') as out:
        out.write(f'LUT_3D_SIZE {SIZE}\n')
        # .cube red changes fastest; this is required by FFmpeg's lut3d reader.
        for b in levels:
            for g in levels:
                out.writelines(f'{r_out:.7f} {g_out:.7f} {b_out:.7f}\n'
                               for r_out,g_out,b_out in (grade.grade_linear(r,g,b) for r in levels))


def get_cube(settings, temporary: Path, cache: dict):
    settings_key=key(settings)
    if settings_key not in cache:
        if len(cache)>=MAX_VARIANTS:
            raise ValueError('색 보정 설정 조합이 너무 많아요. 여러 클립에 같은 설정을 쓰거나 나눠 내보내세요.')
        path=temporary/f'sdr-grade-{len(cache)}.cube'
        write_cube(path,settings_key)
        cache[settings_key]=path
    return cache[settings_key]
