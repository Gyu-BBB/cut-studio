"""Isolated protected native shape-extent PNG rendering. Never modifies the source."""
from __future__ import annotations

from contextlib import contextmanager
from fractions import Fraction
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from zipfile import ZIP_STORED,ZipFile,ZipInfo

from native_tone import decode,encode

MAX_SOURCE_BYTES=16*1024**2
MAX_PNG_BYTES=1024*1024
MAX_ARCHIVE_BYTES=64*1024**2
FFMPEG='/opt/homebrew/bin/ffmpeg'
FFPROBE='/opt/homebrew/bin/ffprobe'
ERROR='Unsupported or changed protected mask extent source.'
OUTPUT_ERROR='Invalid or existing private mask extent output.'
INPUT=['-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0']

def _stamp(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

@contextmanager
def _snapshot(source,source_sha256=None):
    # The route supplies an already registered, approved, pinned source path.
    # Copy only that regular file to a private sandbox for the fixed decoder.
    source=Path(source)
    if source.suffix.lower() not in ('.png','.mp4','.mov'):raise ValueError(ERROR)
    try:
        st=source.stat(follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.geteuid() or not 0<st.st_size<=MAX_SOURCE_BYTES:
            raise ValueError(ERROR)
        with tempfile.TemporaryDirectory(prefix='cut-mask-extent-source-') as td:
            dest=Path(td)/('source'+source.suffix.lower())
            with os.fdopen(os.open(source,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC),'rb') as f:
                if _stamp(os.fstat(f.fileno()))!=_stamp(st):raise ValueError(ERROR)
                data=f.read(MAX_SOURCE_BYTES+1)
                if len(data)!=st.st_size or _stamp(os.fstat(f.fileno()))!=_stamp(st):raise ValueError(ERROR)
            if source_sha256 is not None and sha256(data).hexdigest()!=source_sha256:raise ValueError(ERROR)
            dest.write_bytes(data);os.chmod(dest,0o600)
            yield dest
            if _stamp(source.stat(follow_symlinks=False))!=_stamp(st):raise ValueError(ERROR)
    except (OSError,subprocess.SubprocessError,KeyError,TypeError,ZeroDivisionError) as e:
        raise ValueError(ERROR) from None

def _run(args,timeout=12):
    try:return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=timeout,check=True,
                              env={'PATH':'/usr/bin:/bin','LANG':'en_US.UTF-8'}).stdout
    except (OSError,subprocess.SubprocessError):raise ValueError(ERROR) from None

def _probe_video(source,asset,ffprobe):
    frames=asset['reverseSource']['frames'];width,height=asset['width'],asset['height']
    report=_run([ffprobe,'-v','error',*INPUT,'-max_streams','1','-max_pixels','262144','-threads','1','-read_intervals','%+#121','-show_streams','-show_frames',
        '-show_entries','stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,avg_frame_rate,time_base,start_pts,duration_ts,nb_frames,color_transfer:stream_side_data=rotation:frame=best_effort_timestamp,width,height,pix_fmt',
        '-of','json',str(source)])
    if not 0<len(report)<=262144:raise ValueError(ERROR)
    try:
        doc=json.loads(report);streams=doc['streams'];rows=doc['frames']
        if len(streams)!=1:raise ValueError(ERROR)
        s=streams[0];tb=Fraction(s['time_base'])
        if ((s.get('codec_type'),s.get('codec_name'),s.get('width'),s.get('height'),s.get('pix_fmt'))!=('video','h264',width,height,'yuv420p')
            or Fraction(s['avg_frame_rate'])!=30 or Fraction(s['r_frame_rate'])!=30 or s.get('start_pts')!=0
            or int(s['nb_frames'])!=frames or s['duration_ts']*tb!=Fraction(frames,30)
            or len(rows)!=frames or s.get('color_transfer') in ('smpte2084','arib-std-b67')
            or any(side.get('rotation',0)!=0 for side in s.get('side_data_list',[]))):
            raise ValueError(ERROR)
        for i,row in enumerate(rows):
            if (row.get('width'),row.get('height'),row.get('pix_fmt'))!=(width,height,'yuv420p') or row['best_effort_timestamp']*tb!=Fraction(i,30):
                raise ValueError(ERROR)
    except (ValueError,KeyError,TypeError,ZeroDivisionError,OverflowError):raise ValueError(ERROR) from None

def inspect_source(source,*,ffmpeg=FFMPEG,ffprobe=FFPROBE,source_sha256=None):
    """Inspect only a freshly approved private upload, never ordinary media.

    PNG uses the same exact bounded decoder as rendering. MP4 first proves a
    single bounded H.264 stream, then checks every frame's exact 30fps clock
    and decodes the first frame through the same renderer path.
    """
    from mask_extent_workbench import MAX_WIDTH,MAX_HEIGHT,MIN_DIMENSION,MAX_SOURCE_FRAMES
    with _snapshot(source,source_sha256) as snapshot:
        if snapshot.suffix=='.png':
            w,h,_,_=decode(snapshot.read_bytes(),max_edge=MAX_WIDTH,max_pixels=MAX_WIDTH*MAX_HEIGHT)
            asset=dict(type='image',width=w,height=h,hasAudio=False,duration=2.0)
        elif snapshot.suffix=='.mp4':
            report=_run([ffprobe,'-v','error',*INPUT,'-max_streams','1','-max_pixels','262144','-threads','1',
                         '-show_streams','-show_entries','stream=codec_type,codec_name,width,height,pix_fmt,nb_frames',
                         '-of','json',str(snapshot)])
            if not 0<len(report)<=65536:raise ValueError(ERROR)
            try:
                rows=json.loads(report)['streams']
                if len(rows)!=1:raise ValueError(ERROR)
                row=rows[0];w=row['width'];h=row['height'];frames=int(row['nb_frames'])
                if not (row['codec_type']=='video' and row['codec_name']=='h264' and row['pix_fmt']=='yuv420p'
                    and 2<=frames<=MAX_SOURCE_FRAMES):raise ValueError(ERROR)
            except (KeyError,ValueError,TypeError,OverflowError):raise ValueError(ERROR) from None
            asset=dict(type='video',width=w,height=h,hasAudio=False,duration=frames/30,
                       reverseSource=dict(fps=30,frames=frames))
        else:raise ValueError(ERROR)
        if not(type(w) is int and type(h) is int and MIN_DIMENSION<=w<=MAX_WIDTH and
               MIN_DIMENSION<=h<=MAX_HEIGHT and w%2==0 and h%2==0):raise ValueError(ERROR)
        if asset['type']=='video':
            # _selected validates all frame times/dimensions before decoding.
            _selected(snapshot,asset,0,1,ffmpeg,ffprobe)
        return asset


def _selected(source,asset,first,count,ffmpeg,ffprobe):
    if asset['type']=='image':
        if source.suffix!='.png':raise ValueError(ERROR)
        w,h,profile,rgba=decode(source.read_bytes(),max_edge=640,max_pixels=640*360)
        if (w,h)!=(asset['width'],asset['height']):raise ValueError(ERROR)
        return profile,[rgba]*count
    if source.suffix not in ('.mp4','.mov'):raise ValueError(ERROR)
    _probe_video(source,asset,ffprobe)
    w,h=asset['width'],asset['height'];stride=w*h*4
    raw=_run([ffmpeg,'-v','error','-nostdin','-threads','1','-noautorotate',*INPUT,'-max_streams','1','-max_pixels','262144','-i',str(source),
           '-map','0:v:0','-an','-sn','-dn','-filter_threads','1',
           '-vf',f'select=between(n\\,{first}\\,{first+count-1})',
           '-fps_mode','passthrough','-frames:v',str(count),'-threads','1','-pix_fmt','rgba','-f','rawvideo','pipe:1'])
    if len(raw)!=stride*count:raise ValueError(ERROR)
    return None,[raw[i:i+stride] for i in range(0,len(raw),stride)]

def mask_rgba(rgba,width,height,shape,box):
    """Binary coverage at normalized pixel centers; never reveals outside coverage."""
    if len(rgba)!=width*height*4 or shape not in ('rectangle','ellipse'):raise ValueError(ERROR)
    cx,cy,bw,bh=(box[k] for k in ('x','y','width','height'))
    output=bytearray(len(rgba))
    xnorm=[((x+.5)/width-cx)/(bw*.5) for x in range(width)]
    for y in range(height):
        dy=((y+.5)/height-cy)/(bh*.5)
        if abs(dy)>1:continue
        for x,dx in enumerate(xnorm):
            if abs(dx)<=1 and (shape=='rectangle' or dx*dx+dy*dy<=1):
                i=(y*width+x)*4
                output[i:i+4]=rgba[i:i+4]
    return bytes(output)

def _frames(doc,asset,source,first,count,ffmpeg,ffprobe,source_sha256):
    from mask_extent_workbench import sample
    with _snapshot(source,source_sha256) as snapshot:
        profile,raw=_selected(snapshot,asset,doc['sourceInFrame']+first,count,ffmpeg,ffprobe)
        result=[]
        for i,rgba in enumerate(raw):
            pixel=mask_rgba(rgba,doc['width'],doc['height'],doc['shape'],sample(doc,first+i))
            png=encode(doc['width'],doc['height'],profile,pixel)
            if not 0<len(png)<=MAX_PNG_BYTES:raise ValueError(OUTPUT_ERROR)
            result.append(png)
    return result

def preview_frame(raw,asset,source,frame,*,ffmpeg=FFMPEG,ffprobe=FFPROBE,source_sha256=None):
    """Original standalone approved source preview; never a masked timeline or layer."""
    from mask_extent_workbench import validate
    doc=validate(raw,asset)
    if type(frame) is not int or not 0<=frame<doc['durationFrames']:raise ValueError(ERROR)
    with _snapshot(source,source_sha256) as snapshot:
        profile,rgba=_selected(snapshot,asset,doc['sourceInFrame']+frame,1,ffmpeg,ffprobe)
        png=encode(doc['width'],doc['height'],profile,rgba[0])
        if not 0<len(png)<=MAX_PNG_BYTES:raise ValueError(OUTPUT_ERROR)
    return png

def render_frame(raw,asset,source,frame,*,ffmpeg=FFMPEG,ffprobe=FFPROBE,source_sha256=None):
    """Return one exact doc-relative RGBA PNG; no output path or persistent state."""
    from mask_extent_workbench import validate
    doc=validate(raw,asset)
    if type(frame) is not int or not 0<=frame<doc['durationFrames']:raise ValueError(ERROR)
    return _frames(doc,asset,source,frame,1,ffmpeg,ffprobe,source_sha256)[0]

def render(raw,asset,source,output,*,ffmpeg=FFMPEG,ffprobe=FFPROBE,source_sha256=None):
    """Produce a new owner-only PNG ZIP, atomically without replacing any file."""
    from mask_extent_workbench import validate
    doc=validate(raw,asset)
    output=Path(output);parent=output.parent
    fd=None
    try:
        fd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        st=os.fstat(fd)
        if (output.suffix!='.zip' or not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o700
            or output.exists() or output.is_symlink()):raise ValueError(OUTPUT_ERROR)
        frames=_frames(doc,asset,source,0,doc['durationFrames'],ffmpeg,ffprobe,source_sha256)
        if sum(map(len,frames))+len(frames)*512>MAX_ARCHIVE_BYTES:raise ValueError(OUTPUT_ERROR)
        with tempfile.NamedTemporaryFile(dir=parent,prefix='.mask-extent-',suffix='.pending') as tmp:
            with ZipFile(tmp,'w',compression=ZIP_STORED) as archive:
                for i,png in enumerate(frames):
                    entry=ZipInfo(f'frame_{i:08d}.png',(1980,1,1,0,0,0));entry.external_attr=0o600<<16
                    archive.writestr(entry,png)
            tmp.flush();os.fsync(tmp.fileno())
            size=os.fstat(tmp.fileno()).st_size
            if not 0<size<=MAX_ARCHIVE_BYTES or (parent.stat(follow_symlinks=False).st_dev,parent.stat(follow_symlinks=False).st_ino)!=(st.st_dev,st.st_ino):
                raise ValueError(OUTPUT_ERROR)
            os.link(Path(tmp.name).name,output.name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
    except OSError:raise ValueError(OUTPUT_ERROR) from None
    finally:
        if fd is not None:os.close(fd)
    return dict(width=doc['width'],height=doc['height'],frameCount=doc['durationFrames'],fps=30,
                sourceInFrame=doc['sourceInFrame'],format='pngSequence',sizeBytes=size)
