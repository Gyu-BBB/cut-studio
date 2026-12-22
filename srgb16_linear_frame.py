"""Narrow 16-bit SDR still proof in extended linear-light sRGB (D65)."""

from array import array
from functools import lru_cache
import subprocess
import sys
import threading

import colorsync_rgb16
import psd_icc
import srgb16_source
import srgb_still

ERROR=('선형광 sRGB 16비트 프루프는 가로 720p에 맞는 sRGB·Display P3 RGBA16 PNG를 네 장까지 지원해요. '
       '정수 위치, 레이어 불투명도와 일반 합성만 지원하며 효과가 있으면 저장하지 않아요.')
LOCK=threading.BoundedSemaphore(1)
MAX=65535
# W3C CSS Color 4 D65 reference matrices multiplied offline and rounded
# well below one 16-bit code unit. Keep negative and >1 components until
# the last display conversion, rather than clipping each source.
MAT=((1.2249401762805598,-.2249401762805599,0.0),
     (-.0420569547096882,1.0420569547096882,0.0),
     (-.0196375545903344,-.0786360455506319,1.0982736001409663))


@lru_cache(maxsize=1)
def linear_lut():
    return tuple((x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4)
                 for x in (i/MAX for i in range(MAX+1)))


def to_linear(data,off,wide,lut):
    r,g,b=lut[data[off]],lut[data[off+1]],lut[data[off+2]]
    if not wide:return r,g,b
    return (r*MAT[0][0]+g*MAT[0][1],
            r*MAT[1][0]+g*MAT[1][1],
            r*MAT[2][0]+g*MAT[2][1]+b*MAT[2][2])


def encode(value):
    x=min(1.0,max(0.0,value))
    return round(MAX*(x*12.92 if x<=.0031308 else 1.055*x**(1/2.4)-.055))


def to_words(raw):
    data=array('H')
    data.frombytes(raw)
    if sys.byteorder=='little':data.byteswap()
    return data


def from_words(words):
    if sys.byteorder=='little':words.byteswap()
    return words.tobytes()


def blend(w,h,layers):
    """Layer is (unsigned words, is P3, x offset, y offset)."""
    out=array('H',[0])*(w*h*4)
    lut=linear_lut()
    lower,wide0,x0,y0=layers[0]
    upper,wide1,x1,y1=layers[1] if len(layers)>1 else (None,False,0,0)
    for y in range(h):
        row0=y-y0
        row1=y-y1
        for x in range(w):
            p0=x-x0
            p1=x-x1
            i=(y*w+x)*4
            j=(row0*w+p0)*4 if 0<=row0<h and 0<=p0<w else None
            k=(row1*w+p1)*4 if upper is not None and 0<=row1<h and 0<=p1<w else None
            if j is None and k is None:continue
            if k is None:
                src,off,wide=lower,j,wide0
            elif j is None:
                src,off,wide=upper,k,wide1
            else:
                a0,a1=lower[j+3],upper[k+3]
                if not a1 and not a0:continue  # undefined overlap: canonical clear
                if not a1:
                    src,off,wide=lower,j,wide0
                elif not a0 or a1==MAX:
                    src,off,wide=upper,k,wide1
                else:
                    wb=a0*(MAX-a1);wf=a1*MAX;den=wb+wf
                    b=to_linear(lower,j,wide0,lut)
                    f=to_linear(upper,k,wide1,lut)
                    for channel in range(3):out[i+channel]=encode((b[channel]*wb+f[channel]*wf)/den)
                    out[i+3]=(den+MAX//2)//MAX
                    continue
            # Preserve hidden carry and identical sample words on sRGB
            # pixels with no other contributing layer.
            if not wide:out[i:i+4]=src[off:off+4]
            else:
                rgb=to_linear(src,off,wide,lut)
                for channel in range(3):out[i+channel]=encode(rgb[channel])
                out[i+3]=src[off+3]
    return from_words(out)


def blend_stack(w,h,layers):
    """Retain extended premultiplied RGB and alpha through the entire stack."""
    if len(layers)<=2 and all(opacity==1 for _,_,_,_,opacity in layers):
        return blend(w,h,[entry[:4] for entry in layers])
    out=array('H',[0])*(w*h*4)
    lut=linear_lut()
    for y in range(h):
        row=[(data,wide,dx,(y-dy)*w*4,opacity)
             for data,wide,dx,dy,opacity in layers if opacity>0 and 0<=y-dy<h]
        for x in range(w):
            pr=pg=pb=alpha=0.0
            first=None
            covered=0
            for data,wide,dx,offset,opacity in row:
                local=x-dx
                if not 0<=local<w:continue
                idx=offset+local*4
                covered+=1
                first=(data,wide,idx) if covered==1 else None
                a=data[idx+3]/MAX*opacity
                if not a:continue
                r,g,b=to_linear(data,idx,wide,lut)
                behind=1-a
                pr=r*a+pr*behind
                pg=g*a+pg*behind
                pb=b*a+pb*behind
                alpha=a+alpha*behind
            i=(y*w+x)*4
            if alpha:
                out[i:i+4]=array('H',(encode(pr/alpha),encode(pg/alpha),encode(pb/alpha),round(alpha*MAX)))
            elif first:
                # Keep straight hidden RGB only where spatially unambiguous.
                data,wide,idx=first
                out[i:i+3]=array('H',map(encode,to_linear(data,idx,wide,lut))) if wide else data[idx:idx+3]
    return from_words(out)


def compose(project,frame,read_asset,ffmpeg):
    if not LOCK.acquire(blocking=False):
        raise ValueError('다른 선형광 프루프가 처리 중이에요.')
    try:
        w,h,selected=srgb_still.plan(project,frame,transparent=True,linear16=True)
        dest=psd_icc.srgb()
        if not dest:raise ValueError(ERROR)
        layers=[]; decoded={}
        for ident,x,y,opacity in selected:
            if ident not in decoded:
                a,path=read_asset(ident)
                profile,sw,sh,ch,_,raw=srgb16_source.source_samples(a,path,ffmpeg)
                if (sw,sh,ch)!=(w,h,4):
                    raise ValueError(ERROR)
                decoded[ident]=(to_words(raw),profile==colorsync_rgb16.p3())
            layers.append((*decoded[ident],x,y,opacity))
        return srgb16_source.encode(blend_stack(w,h,layers),w,h,4,dest)
    except (OSError,subprocess.SubprocessError,ValueError,OverflowError) as exc:
        raise ValueError(ERROR) from exc
    finally:
        LOCK.release()
