"""Explicit inert VST3 v1 component-preset envelope inspection/comparison."""
import hashlib,re,struct,threading

PROFILE='vst3-preset-envelope-v1'
CAP=2*1024*1024
MAX_REQUEST=12+2*CAP
CLASS=re.compile(r'[0-9A-F]{32}\Z')
HEADER=struct.Struct('<4si32sq')
LIST=struct.Struct('<4si')
ENTRY=struct.Struct('<4sqq')
REQUEST=struct.Struct('<4sII')
KINDS=(b'Comp',b'Cont',b'Info')
ERROR='Unsupported VST3 preset envelope.'
GATE=threading.BoundedSemaphore(1)

def need(ok):
    if not ok:raise ValueError(ERROR)

def digest(raw):return hashlib.sha256(raw).hexdigest()

def class_id(value):
    need(type(value)is str and CLASS.fullmatch(value) is not None and value!='0'*32)
    return value

def inspect(raw,expected=None):
    need(type(raw)is bytes and HEADER.size+LIST.size+ENTRY.size+1<=len(raw)<=CAP)
    magic,version,cid,offset=HEADER.unpack_from(raw)
    need(magic==b'VST3' and version==1 and HEADER.size<offset<=len(raw)-LIST.size-ENTRY.size)
    try:cid=class_id(cid.decode('ascii','strict'))
    except UnicodeError:raise ValueError(ERROR) from None
    if expected is not None:class_id(expected)
    tag,count=LIST.unpack_from(raw,offset)
    need(tag==b'List' and 1<=count<=3 and offset+LIST.size+count*ENTRY.size==len(raw))
    cursor=HEADER.size;seen=[];chunks=[];views={}
    for i in range(count):
        tag,start,size=ENTRY.unpack_from(raw,offset+LIST.size+i*ENTRY.size)
        need(tag in KINDS and tag not in seen and (not seen or KINDS.index(tag)>KINDS.index(seen[-1])))
        # SDK permits empty controller state. Other admitted kinds must be nonempty.
        need(start==cursor and (size>0 or tag==b'Cont' and size==0) and size<=offset-start)
        body=raw[start:start+size];name=tag.decode('ascii')
        views[name]=body;chunks.append({'kind':name,'bytes':size,'sha256':digest(body)})
        seen.append(tag);cursor+=size
    need(seen[0]==b'Comp' and cursor==offset)
    return {'processorClassId':cid,'expectedProcessorMatches':None if expected is None else cid==expected,
            'fileBytes':len(raw),'sha256':digest(raw),'containerVersion':1,'chunks':chunks},views

def analyze(body,expected=None):
    need(type(body)is bytes and REQUEST.size<len(body)<=MAX_REQUEST)
    if expected is not None:class_id(expected)
    tag,a,b=REQUEST.unpack_from(body)
    need(tag==b'V3P1' and 1<=a<=CAP and 0<=b<=CAP and len(body)==REQUEST.size+a+b)
    first,av=inspect(body[REQUEST.size:REQUEST.size+a],expected)
    second=bv=None;comparison=None
    if b:
        second,bv=inspect(body[REQUEST.size+a:],expected)
        same=first['processorClassId']==second['processorClassId']
        # Exact bytes, not digest equality, decide comparison; cross-class
        # state is explicitly incomparable even when its bytes coincide.
        changes=[]
        for kind in ('Comp','Cont','Info'):
            if kind not in av and kind not in bv:continue
            state=('different-processor' if not same else 'only-a' if kind not in bv else 'only-b' if kind not in av
                   else 'identical' if av[kind]==bv[kind] else 'different')
            changes.append({'kind':kind,'status':state})
        comparison={'sameProcessorClassDeclaration':same,'sameFileBytes':body[REQUEST.size:REQUEST.size+a]==body[REQUEST.size+a:],
                    'chunks':changes,'opaqueStateBytesMatch':None if not same else all(c['status']=='identical' for c in changes if c['kind']!='Info')}
    return {'profile':PROFILE,'a':first,'b':second,'comparison':comparison,'stateDecoded':False,
            'pluginLoaded':False,'hostCompatibilityVerified':False,'processorIdentityVerified':False,
            'grantsApproval':False,'projectWritten':False}

def dispatch(handler):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            need(handler.headers.get('Content-Type')=='application/octet-stream' and not handler.headers.get('Range'))
            expected=handler.headers.get('X-VST3-Expected-Processor')
            result=analyze(handler.data(MAX_REQUEST),expected)
            return handler.payload(200,result)
        except (ValueError,OSError,TypeError,KeyError,ArithmeticError,struct.error):
            return handler.payload(422,{'error':ERROR})
    finally:GATE.release()
