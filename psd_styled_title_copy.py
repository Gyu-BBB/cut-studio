"""Explicit declared-style PSD text -> native editable title conversion.

Only the independently authored one-run profile, not a Photoshop font/render
or visible-literal equivalence claim. The exact cached raster stays visible
and the separate native title initially stays muted. No legacy/MCP expansion.
"""
from decimal import Decimal,InvalidOperation
import base64,hashlib,math,os,re,stat,struct,tempfile,threading
from pathlib import Path

import psd_icc
from psd_io import HEADER
from psd_layers import Reader,image
from psd_smart_raster import descriptor,obj,same_value
from psd_smart_exact import register
from title_typography import resolve_font

DIMS=(1280,720)
LIMIT=8*1024**2
ENGINE_CAP=8192
PREVIEW_CAP=64*1024
ERROR='Unsupported declared PSD styled-title profile. Original typography and pixel parity are not guaranteed.'
GATE=threading.BoundedSemaphore(1)
TEXT=re.compile(r'[A-Za-z0-9][A-Za-z0-9 .!?:,-]{0,47}')
KEY=re.compile(rb'/[A-Za-z][A-Za-z0-9_]{0,31}')
NUMBER=re.compile(rb'-?(?:(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,8})?|\.[0-9]{1,8})')

def require(ok):
    if not ok:raise ValueError(ERROR)

class Engine:
    """Bounded independent parser for a closed subset of EngineData tokens."""
    def __init__(self,data):
        require(type(data) is bytes and 0<len(data)<=ENGINE_CAP)
        self.data=data;self.i=0;self.tokens=0
    def skip(self):
        while self.i<len(self.data) and self.data[self.i] in b' \t\r\n':self.i+=1
    def token(self):
        self.skip();self.tokens+=1;require(self.tokens<=256 and self.i<len(self.data))
        d=self.data;start=self.i
        for t in (b'<<',b'>>',b'[',b']'):
            if d.startswith(t,start):self.i+=len(t);return t
        if d.startswith(b'(\xfe\xff',start):
            # Only this unescaped ASCII UTF-16BE vocabulary, plus terminal
            # CR, is admitted. No arbitrary escaped strings or NULs.
            i=start+3
            while i<len(d) and d[i]!=41:
                require(i+1<len(d) and d[i]==0 and d[i+1] in b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .!?:,-\r')
                i+=2;require(i-start<=130)
            require(i<len(d));self.i=i+1
            return d[start:self.i]
        # Read one bounded bare token, never an arbitrary PostScript command.
        while self.i<len(d) and d[self.i] not in b' \t\r\n<>[]()':
            self.i+=1;require(self.i-start<=40)
        require(self.i>start)
        return d[start:self.i]
    def value(self,token,depth=0):
        require(depth<=10)
        if token==b'<<':
            out={}
            while True:
                k=self.token()
                if k==b'>>':return out
                require(KEY.fullmatch(k) is not None and k not in out and len(out)<24)
                out[k]=self.value(self.token(),depth+1)
        if token==b'[':
            out=[]
            while True:
                t=self.token()
                if t==b']':return out
                require(len(out)<16);out.append(self.value(t,depth+1))
        if token in (b'true',b'false'):return token==b'true'
        if token.startswith(b'(\xfe\xff'):return token[3:-1].decode('utf-16-be')
        require(NUMBER.fullmatch(token) is not None)
        return Decimal(token.decode('ascii')) if b'.' in token else int(token)
    def read(self):
        data=self.value(self.token());self.skip();require(self.i==len(self.data));return data

def dictionary(value,keys):
    require(type(value) is dict and set(value)==set(keys));return value
def singleton(value):
    require(type(value) is list and len(value)==1);return value[0]
def exact_integer(value,n):
    require(type(value) is int and value==n)
def neutral_number(value,n):
    require(type(value) in (int,Decimal) and value==n)
def color(value):
    d=dictionary(value,(b'/Type',b'/Values'));exact_integer(d[b'/Type'],1)
    a=d[b'/Values'];require(type(a) is list and len(a)==4);neutral_number(a[0],1)
    rgb=[]
    for v in a[1:]:
        require(type(v) in (int,Decimal) and 0<=v<=1)
        q=Decimal(v)*255;require(q==q.to_integral_value());rgb.append(int(q))
    return '#'+bytes(rgb).hex()

STYLE_KEYS=(b'/Font',b'/FontSize',b'/FillColor',b'/FillFlag',b'/StrokeFlag',b'/FauxBold',b'/FauxItalic',
            b'/Underline',b'/Strikethrough',b'/FontCaps',b'/FontBaseline',b'/Tracking',b'/AutoKern',
            b'/Kerning',b'/BaselineShift',b'/HorizontalScale',b'/VerticalScale',b'/Ligatures')
PARA_KEYS=(b'/Justification',b'/FirstLineIndent',b'/StartIndent',b'/EndIndent',b'/SpaceBefore',b'/SpaceAfter')
def style(data,title):
    root=dictionary(Engine(data).read(),(b'/EngineDict',b'/ResourceDict'))
    engine=dictionary(root[b'/EngineDict'],(b'/Editor',b'/StyleRun',b'/ParagraphRun'))
    resources=dictionary(root[b'/ResourceDict'],(b'/FontSet',))
    font=dictionary(singleton(resources[b'/FontSet']),(b'/Name',b'/Synthetic'))
    require(font[b'/Name']=='ArialMT' and font[b'/Synthetic'] is False)
    editor=dictionary(engine[b'/Editor'],(b'/Text',))
    # This authored single paragraph dialect carries one terminal CR only
    # in the engine string; it is not part of the editable title literal.
    require(editor[b'/Text']==title+'\r')
    def run(key,group,item):
        run=dictionary(engine[key],(b'/RunLengthArray',b'/RunArray'))
        exact_integer(singleton(run[b'/RunLengthArray']),len(title)+1)
        row=dictionary(singleton(run[b'/RunArray']),(group,))
        return dictionary(row[group],(item,))[item]
    sheet=dictionary(run(b'/StyleRun',b'/StyleSheet',b'/StyleSheetData'),STYLE_KEYS)
    para=dictionary(run(b'/ParagraphRun',b'/ParagraphSheet',b'/Properties'),PARA_KEYS)
    exact_integer(sheet[b'/Font'],0)
    size=sheet[b'/FontSize'];require(type(size) in (int,Decimal) and 24<=size<=96 and int(size)==size)
    for k in (b'/FontCaps',b'/FontBaseline',b'/Tracking',b'/Kerning'):exact_integer(sheet[k],0)
    for k in (b'/BaselineShift',):neutral_number(sheet[k],0)
    for k in (b'/HorizontalScale',b'/VerticalScale'):neutral_number(sheet[k],1)
    for k in (b'/StrokeFlag',b'/FauxBold',b'/FauxItalic',b'/Underline',b'/Strikethrough'):require(sheet[k] is False)
    for k in (b'/FillFlag',b'/AutoKern',b'/Ligatures'):require(sheet[k] is True)
    alignment=para[b'/Justification']
    require(type(alignment) is int and alignment in (0,1,2))
    for k in PARA_KEYS[1:]:neutral_number(para[k],0)
    return dict(text=title,fontFamily='Arial',fontSize=int(size),color=color(sheet[b'/FillColor']),textAlign={0:'left',1:'right',2:'center'}[alignment])

def literal(tag):
    r=Reader(tag)
    version,xx,xy,yx,yy,tx,ty,tv,dv=r.unpack('H6dHI')
    require((version,xx,xy,yx,yy,tv,dv)==(1,1.,0.,0.,1.,50,16)
            and all(math.isfinite(v) and v==int(v) for v in (tx,ty)))
    require(r.n('I')==0 and r.n('I')==0 and bytes(r.take(4))==b'TxLr' and r.n('I')==2)
    require(r.n('I')==0 and bytes(r.take(8))==b'Txt TEXT')
    n=r.n('I');require(1<=n<=48)
    title=bytes(r.take(2*n)).decode('utf-16-be')
    require(TEXT.fullmatch(title) is not None and title==title.strip())
    require(r.n('I')==10 and bytes(r.take(10))==b'EngineData' and bytes(r.take(4))==b'tdta')
    size=r.n('I');require(0<size<=ENGINE_CAP)
    native=style(bytes(r.take(size)),title)
    require(r.unpack('HI')==(1,16))
    warp=obj(b'warp',{b'warpStyle':(b'warpStyle',b'warpNone'),b'warpValue':0.,
                      b'warpPerspective':0.,b'warpPerspectiveOther':0.,b'warpRotate':(b'Ornt',b'Hrzn')})
    require(same_value(descriptor(r,exact=True),warp,exact=True))
    left,top,right,bottom=r.unpack('4d')
    require(not r.remaining() and all(math.isfinite(v) and v==int(v) for v in (left,top,right,bottom)))
    w,h=DIMS;size=native['fontSize']
    # Admit only exact anchor-relative point-text rectangles. The cache
    # stays independent of the native typography; no wrapping or inferred
    # glyph bounds, rotation, scaling, skew or additional layout offsets.
    require(top==-size and bottom==0 and 0<right-left<=w//2)
    align=native['textAlign']
    require((align=='left' and left==0) or (align=='right' and right==0)
            or (align=='center' and left==-right))
    bounds=(int(tx+left),int(ty+top),int(tx+right),int(ty+bottom))
    require(0<=bounds[0]<bounds[2]<=w and 0<=bounds[1]<bounds[3]<=h)
    native.update(x=tx/w,y=(ty-size*.32)/h)
    require(0<=native['x']<=1 and 0<=native['y']<=1)
    return native,bounds

def resources():
    profile=psd_icc.srgb();require(profile)
    # 72 pixels/inch in both dimensions, displayed inches.
    res=struct.pack('>IHHIHH',72<<16,1,1,72<<16,1,1)
    return b'8BIM'+struct.pack('>HBBI',1005,0,0,len(res))+res+psd_icc.resource_bytes(profile)

def read(data,project_size):
    require(type(data) is bytes and 0<len(data)<=LIMIT and project_size==DIMS)
    w,h=DIMS;p=w*h
    root=Reader(data);require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),4,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==resources())
    layer=root.section();info=layer.section()
    require(not layer.section().remaining() and not layer.remaining() and info.n('h')==-1)
    require(info.unpack('iiiiH')==(0,0,h,w,4))
    channels=[info.unpack('hI') for _ in range(4)]
    require(channels==[(k,p+2) for k in (0,1,2,-1)])
    require(info.unpack('4s4sBBBB')==(b'8BIM',b'norm',255,0,0,0))
    extra=info.section();require(not extra.section().remaining() and not extra.section().remaining())
    n=extra.n('B');require(0<n<=64);extra.take(n);require(not any(extra.take((-(n+1))%4)))
    sig,key,tag_size=extra.unpack('4s4sI')
    require((sig,key)==(b'8BIM',b'TySh') and 0<tag_size<=ENGINE_CAP+512)
    title,bounds=literal(bytes(extra.take(tag_size)))
    require(not any(extra.take(tag_size%2)) and not extra.remaining())
    planes={}
    for k,length in channels:
        require(info.n('H')==0);planes[k]=bytes(info.take(length-2))
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    require(root.n('H')==0 and root.remaining()==4*p)
    require(all(bytes(root.take(p))==planes[k] for k in (0,1,2,-1)))
    # Validate the visible cached source envelope and exact declared fill.
    # This is not font recognition: title metadata and source pixels are
    # previewed separately; original glyph/font parity is not asserted.
    fill=tuple(bytes.fromhex(title['color'][1:]));left,top,right,bottom=bounds
    visible=0
    for idx,(r,g,b,a) in enumerate(zip(*(planes[k] for k in (0,1,2,-1)),strict=True)):
        if a:
            x,y=idx%w,idx//w;require(left<=x<right and top<=y<bottom and (r,g,b)==fill);visible+=1
        elif r or g or b:raise ValueError(ERROR)
    require(visible>0)
    return title,planes

def postscript_names(data):
    # Read only the bounded, known local TrueType name table. Do not install
    # fonts or resolve a path provided by the PSD.
    require(type(data) is bytes and 12<=len(data)<=2*1024**2 and data[:4]==b"\0\1\0\0")
    count=struct.unpack_from(">H",data,4)[0];require(1<=count<=128 and 12+16*count<=len(data))
    tables=[]
    for i in range(count):
        k,_,offset,length=struct.unpack_from(">4sIII",data,12+16*i)
        require(offset<=len(data) and length<=len(data)-offset)
        if k==b"name":tables.append(data[offset:offset+length])
    require(len(tables)==1 and len(tables[0])>=6)
    table=tables[0];fmt,count,start=struct.unpack_from(">HHH",table)
    require(fmt==0 and 1<=count<=512 and 6+12*count<=start<=len(table))
    names=set()
    for i in range(count):
        platform,encoding,language,kind,length,offset=struct.unpack_from(">6H",table,6+12*i)
        require(start+offset<=len(table) and length<=len(table)-start-offset)
        if kind!=6:continue
        raw=table[start+offset:start+offset+length]
        if platform in (0,3):name=raw.decode("utf-16-be","strict")
        elif platform==1 and encoding==0:name=raw.decode("mac_roman","strict")
        else:raise ValueError(ERROR)
        require(0<len(name)<=80);names.add(name)
    require(names);return names

def verified_font():
    expected=Path("/System/Library/Fonts/Supplemental/Arial.ttf")
    path=resolve_font("Arial")
    if path!=str(expected):return False
    try:
        fd=os.open(expected,os.O_RDONLY|os.O_NOFOLLOW)
        with os.fdopen(fd,"rb") as file:
            before=os.fstat(file.fileno())
            require(stat.S_ISREG(before.st_mode) and before.st_uid==0 and not before.st_mode&0o022 and 0<before.st_size<=2*1024**2)
            data=file.read(2*1024**2+1);after=os.fstat(file.fileno())
            require(len(data)==before.st_size and (before.st_dev,before.st_ino,before.st_mtime_ns,before.st_size)==(after.st_dev,after.st_ino,after.st_mtime_ns,after.st_size))
        return postscript_names(data)=={"ArialMT"}
    except (OSError,ValueError,struct.error):return False

def dispatch(handler,store_media,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            require(int(handler.headers.get('X-PSD-Max-Layers','0'))>=2 and not handler.headers.get('Range'))
            size=(int(handler.headers.get('X-PSD-Project-Width','0')),int(handler.headers.get('X-PSD-Project-Height','0')))
            body=handler.data(LIMIT);title,planes=read(body,size)
            require(verified_font())
            digest=hashlib.sha256(body).hexdigest();consent=handler.headers.get('X-PSD-Confirm-Loss')
            require(consent in (None,'1'))
            if consent:require(handler.headers.get('X-PSD-Styled-Title-Digest')==digest)
            with tempfile.TemporaryDirectory(prefix='cut-styled-title-',dir=media.parent) as tmp:
                folder=Path(tmp);src=folder/'source.png'
                image(src,*DIMS,{'bounds':(0,0,*DIMS),'opacity':255},planes,psd_icc.srgb())
                if not consent:
                    preview=base64.b64encode(src.read_bytes()).decode('ascii');require(len(preview)<PREVIEW_CAP)
                    return handler.payload(409,{'digest':digest,'report':{'mode':'RGB','depth':8,'width':DIMS[0],'height':DIMS[1],
                        'layerCount':1,'styledTitleCandidate':title,'titlePreview':preview,
                        'issues':[{'code':'styled_title_ready','level':'notice'}]}})
                stage=folder/'stage';stage.mkdir(mode=0o700)
                asset=register(src,*DIMS,'Visible source raster',store_media,media,stage)
            return handler.payload(201,{'layers':[{'name':'Visible source raster','visible':True,'opacity':1,'asset':asset,'nativeStyledTitle':title}],'mode':'styled-title-copy'})
        except (ValueError,TypeError,KeyError,struct.error,OSError,ArithmeticError,InvalidOperation):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'styled_title_block','level':'block'}]}})
    finally:GATE.release()
