"""Bounded native extraction of a registered MOV's zero-origin PCM16 audio."""
import hashlib,json,os,re,selectors,stat,struct,subprocess,tempfile,threading,time,uuid
from contextlib import ExitStack
from pathlib import Path
from premiere_declared_clock_draft import captured,stamp,canonical
from fcpxml_opacity import rehash

RATE=48000
MAX_SAMPLES=RATE*10
MAX_SOURCE=64*1024**2
MAX_JSON=512*1024
LOCK=threading.Lock()
ERROR='지원되는 MOV PCM16 오디오 구간을 확인하지 못했어요.'
HEX=re.compile('[0-9a-f]{64}')
ID=re.compile('[0-9a-f]{32}')

def need(ok):
    if not ok:raise ValueError(ERROR)

def unique(rows):
    out=dict(rows);need(len(out)==len(rows));return out

def decode(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:need(False))

def request(raw,confirm):
    base={'assetId','fps','startFrame','frameCount'}
    need(type(raw)is dict and set(raw)==(base|{'approve','digest'} if confirm else base))
    need(type(raw['assetId'])is str and ID.fullmatch(raw['assetId']))
    fps,start,count=(raw[k] for k in ('fps','startFrame','frameCount'))
    need(type(fps)is int and fps in (24,25,30,50,60) and type(start)is int and type(count)is int)
    need(0<=start and 1<=count and (start+count)*(RATE//fps)<=MAX_SAMPLES)
    if confirm:need(raw['approve'] is True and type(raw['digest'])is str and HEX.fullmatch(raw['digest']))
    return start*(RATE//fps),count*(RATE//fps)

def stream_count(info,asset):
    streams=info['streams'];fmt=info['format']
    need(type(streams)is list and len(streams)==2 and all(type(s)is dict for s in streams))
    videos=[s for s in streams if s.get('codec_type')=='video']
    audio=[s for s in streams if s.get('codec_type')=='audio']
    need(len(videos)==len(audio)==1 and fmt.get('tags',{}).get('major_brand')=='qt  ')
    a=audio[0];n=a.get('duration_ts');ch=a.get('channels')
    need(a.get('codec_name')=='pcm_s16le' and a.get('sample_rate')=='48000' and a.get('time_base')=='1/48000'
         and a.get('start_pts')==0 and type(n)is int and 0<n<=MAX_SAMPLES and type(ch)is int and ch in (1,2)
         and type(a.get('index'))is int and a['index'] in (0,1) and a.get('bits_per_sample')==16
         and not a.get('side_data_list') and (videos[0].get('width'),videos[0].get('height'))==(asset['width'],asset['height']))
    return n,ch,a['index']

def packet_clock(info,n):
    packets=info['packets'];need(type(packets)is list and 0<len(packets)<=4096)
    end=0
    for packet in packets:
        need(type(packet)is dict and set(packet)=={'pts','duration'} and type(packet['pts'])is int and packet['pts']==end
             and type(packet['duration'])is int and packet['duration']>0)
        end+=packet['duration'];need(end<=n)
    need(end==n)

def wav(pcm,ch):
    need(type(pcm)is bytes and type(ch)is int and ch in (1,2) and 0<len(pcm)<=4*MAX_SAMPLES and len(pcm)%(2*ch)==0)
    return struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+len(pcm),b'WAVE',b'fmt ',16,1,ch,RATE,RATE*2*ch,2*ch,16,b'data',len(pcm))+pcm

def bounded(fd,program,args,deadline,cap):
    limit=min(deadline,time.monotonic()+5)
    need(time.monotonic()<limit)
    os.lseek(fd,0,os.SEEK_SET)
    with subprocess.Popen([program,*args],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          pass_fds=(fd,),close_fds=True) as proc:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ);sel.register(proc.stderr,selectors.EVENT_READ)
                data=bytearray()
                while sel.get_map():
                    left=limit-time.monotonic();need(left>0)
                    for key,_ in sel.select(left):
                        chunk=os.read(key.fileobj.fileno(),65536)
                        if not chunk:sel.unregister(key.fileobj);continue
                        need(key.fileobj is proc.stdout and len(data)+len(chunk)<=cap)
                        data.extend(chunk)
                need(proc.wait(timeout=max(.001,limit-time.monotonic()))==0)
            return bytes(data)
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=2)

def extract(raw,media,ffmpeg,ffprobe,store_media,*,confirm):
    start,count=request(raw,confirm)
    need(LOCK.acquire(blocking=False))
    published=[];rollback_fd=None
    try:
        root=Path(media);owner=root.lstat()
        need(root.resolve(strict=True)==root and stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
        deadline=time.monotonic()+15
        aid=raw['assetId']
        with ExitStack() as stack:
            directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,directory)
            def root_check():
                f=os.fstat(directory);r=root.lstat()
                need((owner.st_dev,owner.st_ino,owner.st_uid,owner.st_mode)==(f.st_dev,f.st_ino,f.st_uid,f.st_mode)==(r.st_dev,r.st_ino,r.st_uid,r.st_mode))
            root_check();rollback_fd=os.dup(directory)
            mfd,mhash,msize,meta,mcheck=stack.enter_context(captured(directory,aid+'.json',2*1024**2,deadline,contents=True))
            asset=decode(meta)
            need(type(asset)is dict and asset.get('id')==aid and asset.get('filename')==aid+'.mov'
                 and asset.get('url')=='/media/'+aid and asset.get('type')=='video' and asset.get('hasAudio') is True
                 and type(asset.get('name'))is str and 0<len(asset['name'])<=160)
            fd,digest,size,_,check=stack.enter_context(captured(directory,aid+'.mov',MAX_SOURCE,deadline))
            opts=['-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
            source=f'/dev/fd/{fd}'
            info=decode(bounded(fd,ffprobe,['-v','error',*opts,'-show_streams','-show_format','-of','json',source],deadline,MAX_JSON))
            n,ch,index=stream_count(info,asset)
            need(start+count<=n)
            pkt=decode(bounded(fd,ffprobe,['-v','error',*opts,'-select_streams','a:0','-show_packets','-show_entries','packet=pts,duration','-of','json',source],deadline,MAX_JSON))
            packet_clock(pkt,n)
            plan={'assetId':aid,'startSample':start,'sampleCount':count,'sampleRate':RATE,'channels':ch}
            binding=hashlib.sha256(canonical({'plan':plan,'sourceSha':digest,'metadataSha':mhash,'sourceSamples':n,'index':index})).hexdigest()
            if confirm:
                need(raw['digest']==binding)
                pcm=bounded(fd,ffmpeg,['-v','error','-nostdin',*opts,'-i',source,'-map',f'0:{index}','-vn','-sn','-dn','-threads','1','-c:a','pcm_s16le','-f','s16le','pipe:1'],deadline,n*2*ch)
                need(len(pcm)==n*2*ch)
                body=wav(pcm[start*2*ch:(start+count)*2*ch],ch)
                ident=uuid.uuid4().hex
                with tempfile.TemporaryDirectory(prefix='.bin-audio-extract-',dir=root) as tmp:
                    temp=Path(tmp);path=temp/'source.wav';path.write_bytes(body)
                    result=store_media(path,ident,Path(asset['name']).stem[:64]+' · audio.wav',media_dir=temp,source_ext='.wav',private_wav_import=True)
                    need(result.get('id')==ident and result.get('type')=='audio' and result.get('nativeWavSamples')==count
                         and (temp/(ident+'.wav')).read_bytes()==body)
                    rehash(mfd,msize,mhash,mcheck,deadline);rehash(fd,size,digest,check,deadline);root_check()
                    for suffix in ('.wav','.json'):
                        name=ident+suffix
                        identity=stamp((temp/name).stat());os.link(temp/name,name,dst_dir_fd=directory)
                        published.append((name,identity[:2]))
                    # Keep captured input checks through publication and rollback if
                    # any check fails; retain an independent directory FD for cleanup.
                    mcheck();check();root_check()
                # No project write happens here; caller adds one bin row explicitly.
            else:
                rehash(mfd,msize,mhash,mcheck,deadline);rehash(fd,size,digest,check,deadline)
                result={**plan,'digest':binding}
        return result
    except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError,RecursionError):
        # The private generated identifiers are ours; publish both or neither.
        for name,identity in reversed(published):
            try:
                st=os.stat(name,dir_fd=rollback_fd,follow_symlinks=False)
                if (st.st_dev,st.st_ino)==identity:os.unlink(name,dir_fd=rollback_fd)
            except OSError:pass
        raise ValueError(ERROR) from None
    finally:
        if rollback_fd is not None:os.close(rollback_fd)
        LOCK.release()
