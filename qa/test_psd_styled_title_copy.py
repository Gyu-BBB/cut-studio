"""Independent authored declared-style TySh, exact source and native title data."""
import hashlib,json,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch

import psd_icc
import psd_styled_title_copy as native
from qa.test_psd_overlay_pair import fake_store,Handler
from qa.test_psb_720_crop import png as decode_png

W,H=1280,720
TITLE='HIT'
def sec(value):return struct.pack('>I',len(value))+value
def key(value):return struct.pack('>I',0 if len(value)==4 else len(value))+value
def utext(value):
    return struct.pack('>I',len(value))+value.encode('utf-16-be')
def estr(value):return b'(\xfe\xff'+value.encode('utf-16-be')+b')'

def engine(title=TITLE,size=50,invalid=None,justify=0):
    # Independently author the concrete token dialect, not calling parser
    # or any product serializer. Explicit normal style and one paragraph.
    text=title+'\r';font='Arial-BoldMT' if invalid=='font' else 'ArialMT'
    editor=title+'X\r' if invalid=='literalMismatch' else text
    count=len(text)+(invalid=='length')
    style=(b'/Font 0 /FontSize '+str(size).encode()+b' /FillColor << /Type 1 /Values [ 1.0 1.0 .2 0.0 ] >>'
           b' /FillFlag true /StrokeFlag false /FauxBold '+(b'true' if invalid=='bold' else b'false')+
           b' /FauxItalic false /Underline false /Strikethrough false /FontCaps 0 /FontBaseline 0 /Tracking 0'
           b' /AutoKern true /Kerning 0 /BaselineShift 0.0 /HorizontalScale 1.0 /VerticalScale 1.0 /Ligatures true')
    if invalid=='duplicate':style+=b' /Font 0'
    if invalid=='unknown':style+=b' /StrokeColor << /Type 1 /Values [ 1 1 1 1 ] >>'
    if invalid=='fractionalColor':style=style.replace(b'.2',b'.1234')
    if invalid=='scale':style=style.replace(b'/HorizontalScale 1.0',b'/HorizontalScale 1.1')
    para=b'/Justification '+(b'3' if invalid=='align' else str(justify).encode())+b' /FirstLineIndent 0 /StartIndent 0 /EndIndent 0 /SpaceBefore 0 /SpaceAfter 0'
    run=b'<< /StyleSheet << /StyleSheetData << '+style+b' >> >> >>'
    if invalid=='multiRun':run+=b' '+run
    return (b'<< /EngineDict << /Editor << /Text '+estr(editor)+b' >> /StyleRun << /RunLengthArray [ '+str(count).encode()+
            b' ] /RunArray [ '+run+b' ] >> /ParagraphRun << /RunLengthArray [ '+str(len(text)).encode()+
            b' ] /RunArray [ << /ParagraphSheet << /Properties << '+para+b' >> >> >> ] >> >>'
            b' /ResourceDict << /FontSet [ << /Name '+estr(font)+b' /Synthetic false >> ] >> >>'+(b' extra' if invalid=='trailing' else b''))

def tag(*,title=TITLE,size=50,tx=320,ty=300,invalid=None,justify=0):
    data=engine(title,size,invalid,justify)
    left,right={0:(0.,120.),1:(-120.,0.),2:(-60.,60.)}[justify]
    if invalid=='anchor':
        if justify==1:right-=1
        else:left+=1
    def item(name,value):return key(name)+value
    def desc(cls,items):return bytes(4)+key(cls)+struct.pack('>I',len(items))+b''.join(item(k,v) for k,v in items)
    enum=lambda a,b:b'enum'+key(a)+key(b)
    doub=lambda x:b'doub'+struct.pack('>d',x)
    text=desc(b'TxLr',[(b'Txt ',b'TEXT'+utext(title)),(b'EngineData',b'tdta'+sec(data))])
    warp=desc(b'warp',[(b'warpStyle',enum(b'warpStyle',b'warpArc' if invalid=='warp' else b'warpNone')),
        (b'warpValue',doub(0)),(b'warpPerspective',doub(0)),(b'warpPerspectiveOther',doub(0)),(b'warpRotate',enum(b'Ornt',b'Hrzn'))])
    return struct.pack('>H6dHI',1,1.,.25 if invalid=='transform' else 0.,0.,1.,float(tx),float(ty),50,16)+text+struct.pack('>HI',1,16)+warp+struct.pack('>4d',left,-float(size),right,0.)

def fixture(*,title=TITLE,size=50,tx=320,ty=300,invalid=None,justify=0):
    # Independent recognizable synthetic bitmap for HIT; not Arial rendering
    # or a Photoshop glyph match. Exact cached original remains the layer.
    glyphs=('1000110001111111000110001','1111100100001000010011111','1111100100001000010000100')
    start=tx+{0:0,1:-120,2:-60}[justify]
    a=bytearray(W*H);r=bytearray(W*H);g=bytearray(W*H);b=bytearray(W*H)
    for j,shape in enumerate(glyphs):
        for i,bit in enumerate(shape):
            if bit!='1':continue
            y,x=divmod(i,5)
            for yy in range(5):
                for xx in range(5):
                    k=(ty-30+y*5+yy)*W+start+1+(j*6+x)*5+xx
                    a[k]=255;r[k]=255;g[k]=51
    if invalid=='hidden':r[0]=1
    if invalid=='outside':r[0]=255;g[0]=51;a[0]=255
    if invalid=='fill':g[next(i for i,v in enumerate(a) if v)]=52
    planes=(r,g,b,a);p=W*H
    literal=tag(title=title,size=size,tx=tx,ty=ty,invalid=invalid,justify=justify)
    name=b'Proof title';extra=bytes(8)+bytes([len(name)])+name+bytes((-(len(name)+1))%4)+b'8BIMTySh'+sec(literal)+bytes(len(literal)%2)
    info=struct.pack('>hiiiiH',-1,0,0,H,W,4)+b''.join(struct.pack('>hI',k,p+2) for k in (0,1,2,-1))
    info+=b'8BIMnorm\xff\0\0\0'+sec(extra)+b''.join(bytes(2)+x for x in planes);info+=bytes(len(info)%2)
    res=struct.pack('>IHHIHH',(96 if invalid=='dpi' else 72)<<16,1,1,72<<16,1,1)
    profile=psd_icc.srgb()
    resources=b'8BIM'+struct.pack('>HBBI',1005,0,0,len(res))+res
    resources+=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    merged=b''.join(planes)
    if invalid=='merged':merged=merged[:-1]+bytes([merged[-1]^1])
    raw=struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),4,H,W,8,3)+bytes(4)+sec(resources)+sec(sec(info)+bytes(4))+bytes(2)+merged
    return raw,bytes(v for pixel in zip(*planes) for v in pixel)

def request(raw,approval=None):
    h=Handler(raw,confirm=approval is not None)
    h.headers.update({'X-PSD-Max-Layers':'2','X-PSD-Project-Width':str(W),'X-PSD-Project-Height':str(H)})
    if approval is not None:h.headers['X-PSD-Styled-Title-Digest']=approval
    return h

@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class StyledTitle(unittest.TestCase):
    def test_independent_style_run_native_geometry_and_neutral_refusals(self):
        self.assertEqual(native.literal(tag()),(dict(text=TITLE,fontFamily='Arial',fontSize=50,color='#ff3300',textAlign='left',x=.25,y=(300-16)/720),(320,250,440,300)))
        style,_=native.literal(tag(size=75,tx=480,ty=420));self.assertEqual((style['fontSize'],style['x'],style['y']),(75,.375,(420-24)/720))
        for invalid in ('font','literalMismatch','length','bold','duplicate','unknown','fractionalColor','scale','align','multiRun','trailing','warp','transform'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):native.literal(tag(invalid=invalid))
    def test_right_center_exact_anchor_and_cached_source(self):
        for code,align,bounds in ((1,'right',(200,250,320,300)),(2,'center',(260,250,380,300))):
            with self.subTest(align=align):
                title,actual=native.literal(tag(justify=code));self.assertEqual(actual,bounds)
                self.assertEqual((title['textAlign'],title['x'],title['y']),(align,.25,284/720))
                raw,rgba=fixture(justify=code);sha=hashlib.sha256(raw).hexdigest()
                t,planes=native.read(raw,(W,H));self.assertEqual(t,title)
                self.assertEqual(bytes(v for pixel in zip(*(planes[k] for k in (0,1,2,-1)),strict=True) for v in pixel),rgba)
                with self.assertRaises(ValueError):native.literal(tag(justify=code,invalid='anchor'))
                with tempfile.TemporaryDirectory() as tmp,patch.object(native,'verified_font',return_value=True):
                    media=Path(tmp)/'media';media.mkdir();store=Mock()
                    status,preview=native.dispatch(request(raw),store,media)
                    self.assertEqual((status,preview['digest']),(409,sha));store.assert_not_called()
                    self.assertEqual(preview['report']['styledTitleCandidate'],title)
                    status,reply=native.dispatch(request(raw,sha),fake_store,media)
                    self.assertEqual(status,201);row=reply['layers'][0];self.assertEqual(row['nativeStyledTitle'],title)
                    src=media/(row['asset']['id']+'.png');self.assertEqual(decode_png(src),((W,H),rgba,psd_icc.srgb()))
                    from server import validate
                    asset=row['asset']
                    project=dict(id='styled',version=1,name='Styled',width=W,height=H,fps=30,assets=[dict(id=asset['id'])],
                        tracks=[dict(id='source',name='Source',type='visual',muted=False),dict(id='title',name='Title',type='visual',muted=True)],
                        clips=[dict(id='original',trackId='source',kind='image',assetId=asset['id'],start=0,duration=4),
                               dict(id='editable',trackId='title',kind='text',start=0,duration=4,**title)])
                    checked=validate(project,isolated_assets={asset['id']:(asset,src)})
                    self.assertTrue(all(checked['clips'][1][k]==v for k,v in title.items()))
                    self.assertEqual([t['muted'] for t in checked['tracks']],[False,True])
                    self.assertEqual(hashlib.sha256(raw).hexdigest(),sha)

    def test_confirmed_source_exact_and_declared_editable_title(self):
        raw,rgba=fixture();sha=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as tmp,patch.object(native,'verified_font',return_value=True):
            media=Path(tmp)/'media';media.mkdir()
            store=Mock()
            status,preview=native.dispatch(request(raw),store,media)
            self.assertEqual((status,preview['digest']),(409,sha));store.assert_not_called()
            self.assertEqual(preview['report']['issues'],[dict(code='styled_title_ready',level='notice')])
            self.assertEqual(list(media.iterdir()),[])
            self.assertEqual(native.dispatch(request(raw,'0'*64),store,media)[0],422);store.assert_not_called()
            status,reply=native.dispatch(request(raw,sha),fake_store,media)
            self.assertEqual(status,201);self.assertEqual(reply['mode'],'styled-title-copy')
            row=reply['layers'][0];title=row['nativeStyledTitle'];asset=row['asset']
            self.assertEqual(title,preview['report']['styledTitleCandidate'])
            self.assertEqual((row['visible'],row['opacity']),(True,1))
            source=media/(asset['id']+'.png')
            dims,pixels,icc=decode_png(source);self.assertEqual((dims,pixels,icc),((W,H),rgba,psd_icc.srgb()))
            # Actual shared native validator, isolated asset map only; no
            # browser, server socket, renderer or font engine started.
            from server import validate
            project=dict(id='styled',version=1,name='Styled',width=W,height=H,fps=30,assets=[dict(id=asset['id'])],
              tracks=[dict(id='source',name='Source',type='visual',muted=False),dict(id='title',name='Title',type='visual',muted=True)],
              clips=[dict(id='original',trackId='source',kind='image',assetId=asset['id'],start=0,duration=4),
                     dict(id='editable',trackId='title',kind='text',start=0,duration=4,**title)])
            checked=validate(project,isolated_assets={asset['id']:(asset,source)})
            self.assertEqual([t['muted'] for t in checked['tracks']],[False,True])
            self.assertTrue(all(checked['clips'][1][k]==v for k,v in title.items()))
            before=source.read_bytes();edited=json.loads(json.dumps(checked))
            edited['clips'][1].update(text='EDIT',fontSize=64,color='#225588')
            edited['tracks'][0]['muted']=True;edited['tracks'][1]['muted']=False
            second=validate(edited,isolated_assets={asset['id']:(asset,source)})
            self.assertEqual(tuple(second['clips'][1][k] for k in ('text','fontSize','color')),('EDIT',64,'#225588'))
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(hashlib.sha256(raw).hexdigest(),sha)
    def test_exact_font_identity_local_and_bounded_name_parser(self):
        self.assertTrue(native.verified_font())
        for bad in (b'',b'\x00\x01\x00\x00'+b'\x00\x01'+b'\x00'*6):
            with self.assertRaises(ValueError):native.postscript_names(bad)

    def test_refuse_unsupported_pixels_and_missing_font(self):
        for invalid in ('hidden','outside','fill','merged','dpi'):
            raw,_=fixture(invalid=invalid)
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):native.read(raw,(W,H))
        raw,_=fixture()
        with tempfile.TemporaryDirectory() as tmp,patch.object(native,'verified_font',return_value=False):
            media=Path(tmp)/'media';media.mkdir();store=Mock()
            self.assertEqual(native.dispatch(request(raw),store,media)[0],422);store.assert_not_called()
            self.assertEqual(list(media.iterdir()),[])

if __name__=='__main__':unittest.main()
