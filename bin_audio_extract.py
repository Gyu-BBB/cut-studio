"""Bounded native extraction of a registered MOV's zero-origin PCM16 or AAC-LC audio."""
import hashlib,json,os,re,selectors,stat,struct,subprocess,threading,time,uuid
from contextlib import ExitStack
from pathlib import Path
from premiere_declared_clock_draft import captured,stamp,canonical
from fcpxml_opacity import rehash
from vst3_copy_publish import HeldOutput,open_new,absent

RATE=48000
MAX_SAMPLES=RATE*10
MAX_SOURCE=64*1024**2
MAX_JSON=512*1024
LOCK=threading.Lock()
PENDING={};COMPLETE={}
MAX_PENDING=128
MAX_COMPLETE=4096
TTL=120
UNCERTAIN='WAV 등록 결과를 확인할 수 없어요. 같은 요청을 다시 실행하지 마세요.'
class PublicationUncertain(ValueError):
    def __init__(self,ident):
        super().__init__(UNCERTAIN);self.asset_id=ident

def offer(binding,*,now=None,create=None):
    now=time.monotonic() if now is None else now
    for key,(_,expires) in tuple(PENDING.items()):
        if expires<=now:del PENDING[key]
    need(len(PENDING)<MAX_PENDING and len(COMPLETE)<MAX_COMPLETE)
    ident=uuid.uuid4().hex if create is None else create()
    need(type(ident)is str and ID.fullmatch(ident) and ident not in PENDING and ident not in COMPLETE)
    PENDING[ident]=(binding,now+TTL)
    return ident

def consume(ident,binding,*,now=None):
    now=time.monotonic() if now is None else now
    record=PENDING.pop(ident,None)
    need(record is not None and record[0]==binding and record[1]>now and len(COMPLETE)<MAX_COMPLETE)

ERROR='지원되는 MOV PCM16 또는 AAC-LC 오디오 구간을 확인하지 못했어요.'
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
    need(type(raw)is dict and set(raw)==(base|{'approve','digest','operationId'} if confirm else base))
    need(type(raw['assetId'])is str and ID.fullmatch(raw['assetId']))
    fps,start,count=(raw[k] for k in ('fps','startFrame','frameCount'))
    need(type(fps)is int and fps in (24,25,30,50,60) and type(start)is int and type(count)is int)
    need(0<=start and 1<=count and (start+count)*(RATE//fps)<=MAX_SAMPLES)
    if confirm:need(raw['approve'] is True and type(raw['digest'])is str and HEX.fullmatch(raw['digest'])
                    and type(raw['operationId'])is str and ID.fullmatch(raw['operationId']))
    return start*(RATE//fps),count*(RATE//fps)

def stream_count(info,asset):
    streams=info['streams'];fmt=info['format']
    need(type(streams)is list and len(streams)==2 and all(type(s)is dict for s in streams))
    videos=[s for s in streams if s.get('codec_type')=='video']
    audio=[s for s in streams if s.get('codec_type')=='audio']
    need(len(videos)==len(audio)==1 and fmt.get('tags',{}).get('major_brand')=='qt  ')
    a=audio[0];n=a.get('duration_ts');ch=a.get('channels')
    codec=a.get('codec_name')
    need(codec in ('pcm_s16le','aac') and a.get('sample_rate')=='48000' and a.get('time_base')=='1/48000'
         and a.get('start_pts')==0 and type(n)is int and 0<n<=MAX_SAMPLES and type(ch)is int and ch in (1,2)
         and type(a.get('index'))is int and a['index'] in (0,1)
         and not a.get('side_data_list') and (videos[0].get('width'),videos[0].get('height'))==(asset['width'],asset['height']))
    if codec=='pcm_s16le':
        need(a.get('bits_per_sample')==16)
    else:
        # Only AAC-LC with ordinary channel layout and a zero-origin MOV edit.
        # No HE-AAC/SBR, resampling or channel remix is admitted.
        need(a.get('profile')=='LC' and a.get('sample_fmt')=='fltp' and a.get('bits_per_sample')==0
             and a.get('channel_layout')==('mono' if ch==1 else 'stereo'))
    return n,ch,a['index'],codec

def packet_clock(info,n):
    packets=info['packets'];need(type(packets)is list and 0<len(packets)<=4096)
    end=0
    for packet in packets:
        need(type(packet)is dict and set(packet)=={'pts','duration'} and type(packet['pts'])is int and packet['pts']==end
             and type(packet['duration'])is int and packet['duration']>0)
        end+=packet['duration'];need(end<=n)
    need(end==n)

def aac_packet_clock(info,n):
    # Exactly one 1024-sample priming packet with explicit complete skip.
    # Every following packet is a full AAC-LC frame except possibly the
    # final duration (container's declared end). No gaps, overlaps or other
    # side data; the decode cap never exceeds the original PCM sample cap.
    packets=info['packets'];need(type(packets)is list and 2<=len(packets)<=1+MAX_SAMPLES//1024)
    first={'pts':-1024,'duration':1024,'side_data_list':[{'side_data_type':'Skip Samples',
           'skip_samples':1024,'discard_padding':0,'skip_reason':0,'discard_reason':0}]}
    lead=packets[0]
    need(type(lead)is dict and lead==first and type(lead['pts'])is int and type(lead['duration'])is int
         and type(lead['side_data_list'])is list and type(lead['side_data_list'][0])is dict
         and all(type(lead['side_data_list'][0][k])is int for k in ('skip_samples','discard_padding','skip_reason','discard_reason')))
    end=0
    for i,packet in enumerate(packets[1:],1):
        need(type(packet)is dict and set(packet)=={'pts','duration'} and type(packet['pts'])is int
             and packet['pts']==end and type(packet['duration'])is int and 0<packet['duration']<=1024
             and (i==len(packets)-1 or packet['duration']==1024))
        end+=packet['duration'];need(end<=n)
    need(end==n)
    padded=(len(packets)-1)*1024
    need(n<=padded<=MAX_SAMPLES and padded-n<1024)
    return padded

def decoded_prefix(pcm,n,ch,padded):
    # FFmpeg may expose final AAC frame padding or already honor the
    # container end. Accept only these two exact lengths, then select the
    # declared prefix. Never add samples or trim an unknown leading delay.
    need(type(pcm)is bytes and len(pcm) in (n*2*ch,padded*2*ch))
    return pcm[:n*2*ch]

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

def extract(raw,media,ffmpeg,ffprobe,*,confirm):
    start,count=request(raw,confirm)
    need(LOCK.acquire(blocking=False))
    created=False;ident=None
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
            root_check()
            mfd,mhash,msize,meta,mcheck=stack.enter_context(captured(directory,aid+'.json',2*1024**2,deadline,contents=True))
            asset=decode(meta)
            need(type(asset)is dict and asset.get('id')==aid and asset.get('filename')==aid+'.mov'
                 and asset.get('url')=='/media/'+aid and asset.get('type')=='video' and asset.get('hasAudio') is True
                 and type(asset.get('name'))is str and 0<len(asset['name'])<=160)
            fd,digest,size,_,check=stack.enter_context(captured(directory,aid+'.mov',MAX_SOURCE,deadline))
            opts=['-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
            source=f'/dev/fd/{fd}'
            info=decode(bounded(fd,ffprobe,['-v','error',*opts,'-show_streams','-show_format','-of','json',source],deadline,MAX_JSON))
            n,ch,index,codec=stream_count(info,asset)
            need(start+count<=n)
            entries='packet=pts,duration'
            if codec=='aac':entries+=':packet_side_data=side_data_type,skip_samples,discard_padding,skip_reason,discard_reason'
            pkt=decode(bounded(fd,ffprobe,['-v','error',*opts,'-select_streams','a:0','-show_packets','-show_entries',entries,'-of','json',source],deadline,MAX_JSON))
            padded=n
            if codec=='aac':padded=aac_packet_clock(pkt,n)
            else:packet_clock(pkt,n)
            plan={'assetId':aid,'startSample':start,'sampleCount':count,'sampleRate':RATE,'channels':ch}
            bound={'plan':plan,'sourceSha':digest,'metadataSha':mhash,'sourceSamples':n,'index':index}
            if codec=='aac':bound.update({'codec':'aac-lc','decodedSampleCap':padded})
            binding=hashlib.sha256(canonical(bound)).hexdigest()
            if confirm:
                need(raw['digest']==binding)
                ident=raw['operationId'];consume(ident,binding)
                pcm=bounded(fd,ffmpeg,['-v','error','-nostdin',*opts,'-i',source,'-map',f'0:{index}','-vn','-sn','-dn','-threads','1','-c:a','pcm_s16le','-f','s16le','pipe:1'],deadline,padded*2*ch)
                pcm=decoded_prefix(pcm,n,ch,padded)
                body=wav(pcm[start*2*ch:(start+count)*2*ch],ch)
                # Canonical PCM16 WAV has no external metadata or references.
                # Register exactly these generated bytes, not a new decoder job.
                name=re.sub(r'[\x00-\x1f\x7f/\\:]','_',Path(asset['name']).stem[:64]).strip(' .') or 'source'
                record={'id':ident,'filename':ident+'.wav','name':name+' · audio.wav','type':'audio',
                        'duration':round(count/RATE,6),'width':0,'height':0,'hasAudio':True,
                        'url':'/media/'+ident,'nativeWavSamples':count}
                record['binAudioExtract']={'channels':ch,'sampleCount':count,'wavSha256':hashlib.sha256(body).hexdigest()}
                meta_body=json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')+b'\n'
                need(0<len(meta_body)<=16384)
                rehash(mfd,msize,mhash,mcheck,deadline);rehash(fd,size,digest,check,deadline);root_check()
                names=(ident+'.wav',ident+'.json')
                need(all(absent(directory,v) for v in names))
                with ExitStack() as outputs:
                    wf=open_new(directory,names[0]);created=True;outputs.callback(os.close,wf)
                    w=HeldOutput(directory,names[0],wf);w.write(body)
                    mcheck();check();root_check();w.verify(body)
                    mf=open_new(directory,names[1]);outputs.callback(os.close,mf)
                    m=HeldOutput(directory,names[1],mf);m.write(meta_body)
                    mcheck();check();root_check();w.verify(body);m.verify(meta_body)
                # No project write; metadata marker last. After any exclusive
                # creation, a failure is uncertain, never silently rolled back.
                result=public_record(record)
            else:
                rehash(mfd,msize,mhash,mcheck,deadline);rehash(fd,size,digest,check,deadline)
                result={**plan,'digest':binding,'operationId':offer(binding)}
        if confirm:
            # Mark success only after input contexts have exited successfully.
            # Process-local ledger intentionally cannot certify pre-restart or
            # uncertain results even if both pathnames happen to exist.
            COMPLETE[ident]=(hashlib.sha256(meta_body).hexdigest(),hashlib.sha256(body).hexdigest())
        return result
    except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError,RecursionError):
        if created:raise PublicationUncertain(ident) from None
        raise ValueError(ERROR) from None
    finally:LOCK.release()


def public_record(record):
    return {k:v for k,v in record.items() if k not in ('filename','binAudioExtract')}

def recover(raw,media):
    need(type(raw)is dict and set(raw)=={'assetId','approve'} and raw['approve'] is True
         and type(raw['assetId'])is str and ID.fullmatch(raw['assetId']))
    need(LOCK.acquire(blocking=False))
    try:
        aid=raw['assetId'];expected=COMPLETE.get(aid)
        need(expected is not None)
        root=Path(media);owner=root.lstat();deadline=time.monotonic()+5
        need(root.resolve(strict=True)==root and stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
        with ExitStack() as stack:
            directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);stack.callback(os.close,directory)
            need(stamp(owner)==stamp(os.fstat(directory))==stamp(root.lstat()))
            mfd,mhash,msize,meta,mcheck=stack.enter_context(captured(directory,aid+'.json',16384,deadline,contents=True))
            fd,whash,size,body,check=stack.enter_context(captured(directory,aid+'.wav',4*MAX_SAMPLES+44,deadline,contents=True))
            need((mhash,whash)==expected)
            record=decode(meta)
            need(type(record)is dict and set(record)=={'id','filename','name','type','duration','width','height','hasAudio','url','nativeWavSamples','binAudioExtract'})
            proof=record['binAudioExtract'];n=record['nativeWavSamples']
            need(record['id']==aid and record['filename']==aid+'.wav' and record['url']=='/media/'+aid and record['type']=='audio'
                 and record['hasAudio'] is True and record['width']==record['height']==0 and type(n)is int and 0<n<=MAX_SAMPLES
                 and record['duration']==round(n/RATE,6) and type(record['name'])is str and 0<len(record['name'])<=160
                 and type(proof)is dict and set(proof)=={'channels','sampleCount','wavSha256'} and proof['sampleCount']==n and proof['wavSha256']==whash)
            ch=proof['channels'];need(type(ch)is int and ch in (1,2) and size==44+n*ch*2 and body==wav(body[44:],ch))
            rehash(mfd,msize,mhash,mcheck,deadline);rehash(fd,size,whash,check,deadline)
            need(stamp(owner)==stamp(os.fstat(directory))==stamp(root.lstat()))
            return public_record(record)
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        raise ValueError('완료된 현재 실행의 WAV 등록 결과를 확인하지 못했어요. 재추출하지 마세요.') from None
    finally:LOCK.release()
