"""Sparse native RGB16 fixture plus official SDK verification and independent PNG readback."""
import asyncio
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='export_approved_psd16_source_layer'
TOKENS={'srgb':'4'*32,'display_p3':'5'*32}
PROFILES={'srgb':'sRGB Profile.icc','display_p3':'Display P3.icc'}
PATCHES=((10000,25000,33333,0),(16000,32000,55555,32768),(60000,12000,8000,65535),(21003,30089,40217,47123))


def fixture(path,kind):
    p=Path('/System/Library/ColorSync/Profiles',PROFILES[kind]).read_bytes()
    w,h=1280,720
    def size(data):return struct.pack('>I',len(data))+data
    rows=[];blocks=[]
    for name,l,t,lw,lh,opacity,flags,selected in (
        ('private upper',101,62,8,6,191,2,True),('private base',100,60,16,12,255,0,False)):
        planes=[]
        for chan in range(4):
            if selected:
                raw=b''.join(struct.pack('>H',v[chan])*2 for v in PATCHES)
                packed=bytes((len(raw)-1,))+raw
                block=b'\x00\x01'+struct.pack('>H',len(packed))*lh+packed*lh
            else:
                raw=struct.pack('>H',(128,386,32767,65535)[chan])*lw
                block=bytes(2)+raw*lh
            planes.append(block)
        name=bytes((len(name),))+name.encode()
        record=struct.pack('>iiiiH',t,l,t+lh,l+lw,4)
        record+=b''.join(struct.pack('>hI',channel,len(block)) for channel,block in zip((0,1,2,-1),planes))
        record+=struct.pack('>4s4sBBBB',b'8BIM',b'norm',opacity,0,flags,0)
        rows.append(record+size(bytes(8)+name+bytes(-len(name)%4)));blocks.extend(planes)
    info=b'\x00\x02'+b''.join(rows+blocks);info+=bytes(-len(info)%4)
    resource=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(p))+p+bytes(len(p)%2)
    layer_mask=bytes(8)+b'8BIMLr16'+size(info)
    # The upper layer is initially hidden. The separate raw/RLE layer samples
    # above are the oracle; the embedded composite contains only the base.
    def row(c,y):
        if not 60<=y<72:return b'\x81\x00'*20
        data=bytes(200)+struct.pack('>H',(128,386,32767)[c])*16+bytes(2*(w-116))
        return b''.join(bytes((len(data[i:i+128])-1,))+data[i:i+128] for i in range(0,len(data),128))
    packed=[row(c,y) for c in range(3) for y in range(h)]
    comp=b'\x00\x01'+b''.join(struct.pack('>H',len(block)) for block in packed)+b''.join(packed)
    header=struct.pack('>4sH6xHIIHH',b'8BPS',1,3,h,w,16,3)
    path.write_bytes(header+bytes(4)+size(resource)+size(layer_mask)+comp)
    path.chmod(0o600)


def png_oracle(path,kind):
    raw=path.read_bytes();off=8;idat=[];icc=None;texts={}
    assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    while off<len(raw):
        n,tag=struct.unpack_from('>I4s',raw,off);payload=raw[off+8:off+8+n]
        assert zlib.crc32(tag+payload)==struct.unpack_from('>I',raw,off+8+n)[0]
        off+=12+n
        if tag==b'IHDR':assert struct.unpack('>IIBBBBB',payload)==(8,6,16,6,0,0,0)
        elif tag==b'iCCP':
            _,rest=payload.split(b'\0',1);assert rest[0]==0;icc=zlib.decompress(rest[1:])
        elif tag==b'tEXt':
            a,b=payload.split(b'\0',1);texts[a]=b
        elif tag==b'IDAT':idat.append(payload)
        elif tag==b'IEND':assert off==len(raw)
    assert icc==Path('/System/Library/ColorSync/Profiles',PROFILES[kind]).read_bytes()
    assert texts=={b'PSDSourceRectangle':b'101,62,8,6;1280,720',b'PSDSourceLayerOpacity':b'191/255',
                   b'PSDSourceLayerVisible':b'no'}
    expect=(b'\0'+b''.join(struct.pack('>HHHH',*v)*2 for v in PATCHES))*6
    assert zlib.decompress(b''.join(idat))==expect


async def qa(root,kind):
    token=TOKENS[kind];original=root/'mcp-media-import'/(token+'.psd')
    output=root/'mcp-render-output'
    raw=original.read_bytes()
    assert len(raw)<2*1024**2
    args={'approval_id':token}
    digest=hashlib.sha256(raw).hexdigest()
    before=set(output.iterdir())
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    def launch(h=digest,i='1'):
        return stdio_client(parameters(root,'--approve-psd16-source-layer',token,i,h))
    for mode,code in ((launch('1'*64),'PSD16_LAYER_DIGEST_MISMATCH'),
                      (launch(i='2'),'PSD16_LAYER_UNSUPPORTED_OR_UNAVAILABLE')):
        async with mode as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and code in fail.model_dump_json(),fail
    async with launch() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for bad,code in ((args|{'layer_index':0},'INVALID_PSD16_LAYER_ARGUMENTS'),
                              ({'approval_id':'a'*32},'PSD16_LAYER_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,bad)
                assert fail.is_error and code in fail.model_dump_json(),fail
            backup=original.with_suffix('.stash')
            original.rename(backup)
            try:
                original.symlink_to(backup.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSD16_LAYER_INPUT_UNAVAILABLE' in fail.model_dump_json(),fail
            finally:
                original.unlink();backup.rename(original)
            assert set(output.iterdir())==before
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            info=result.structured_content
            assert set(info)=={'ok','kind','outputId','layerIndex','bitDepth','profile','width','height','left','top','opacityByte','visible'}
            assert [info[k] for k in ('layerIndex','bitDepth','profile','width','height','left','top','opacityByte','visible')]==[1,16,kind,8,6,101,62,191,False]
            assert all(s not in result.model_dump_json() for s in (str(root),digest,'private upper'))
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json()
    path=output/(info['outputId']+'.png')
    assert original.read_bytes()==raw and set(output.iterdir())==before|{path}
    assert path.stat().st_mode&0o777==0o600
    png_oracle(path,kind)
    print(json.dumps(info))


if __name__=='__main__':
    if sys.argv[1]=='--fixture':fixture(Path(sys.argv[2]),sys.argv[3])
    elif sys.argv[1]=='--png':png_oracle(Path(sys.argv[2]),sys.argv[3])
    else:asyncio.run(qa(Path(sys.argv[1]),sys.argv[2]))
