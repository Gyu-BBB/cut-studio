"""Typed inspection of one exact staged simple Photoshop 8BGR v5 gradient."""
import math
import struct
import fill_layers

from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

MAX_BYTES=4096


class _Descriptor:
    def __init__(self,raw):
        self.data=memoryview(raw)
        self.offset=0
        self.budget=180

    def take(self,n):
        end=self.offset+n
        if n<0 or end>len(self.data):raise ValueError()
        v=self.data[self.offset:end];self.offset=end
        return v

    def number(self,code):
        fmt='>'+code
        return struct.unpack(fmt,self.take(struct.calcsize(fmt)))[0]

    def tag(self,n=4):return bytes(self.take(n))

    def name(self):
        chars=self.number('I')
        if chars>121:raise ValueError()
        self.take(chars*2).tobytes().decode('utf-16-be','strict')

    def ident(self):
        size=self.number('I') or 4
        if size!=4:raise ValueError()
        return self.tag()

    def consume(self,depth):
        self.budget-=1
        if self.budget<0 or depth>7:raise ValueError()

    def descriptor(self,depth):
        self.consume(depth);self.name()
        cls=self.ident();count=self.number('I')
        if not 1<=count<=5:raise ValueError()
        fields={}
        for _ in range(count):
            key=self.ident()
            if key in fields:raise ValueError()
            fields[key]=self.value(depth+1)
        return cls,fields

    def value(self,depth):
        self.consume(depth)
        tag=self.tag()
        if tag==b'Objc':value=self.descriptor(depth)
        elif tag==b'VlLs':
            count=self.number('I')
            if not 1<=count<=2:raise ValueError()
            value=[self.value(depth+1) for _ in range(count)]
        elif tag==b'TEXT':
            self.name()
            value=None
        elif tag==b'long':value=self.number('i')
        elif tag==b'doub':value=self.finite()
        elif tag==b'enum':value=self.ident(),self.ident()
        elif tag==b'UntF':value=self.tag(),self.finite()
        else:raise ValueError()
        return tag,value

    def finite(self):
        n=self.number('d')
        if not math.isfinite(n):raise ValueError()
        return n


def _fields(obj,kind,expected):
    cls,fields=obj
    if cls!=kind or set(fields)!=set(expected):raise ValueError()
    if any(fields[k][0]!=typ for k,typ in expected.items()):raise ValueError()
    return {k:v[1] for k,v in fields.items()}


def _object(value):
    if value[0]!=b'Objc':raise ValueError()
    return value[1]


def _color(obj):
    row=_fields(obj,b'Clrt',{b'Type':b'enum',b'Clr ':b'Objc',b'Lctn':b'long',b'Mdpn':b'long'})
    if row[b'Type']!=(b'Clry',b'UsrS') or row[b'Mdpn']!=50:raise ValueError()
    rgb=_fields(row[b'Clr '],b'RGBC',{b'Rd  ':b'doub',b'Grn ':b'doub',b'Bl  ':b'doub'})
    values=[rgb[k] for k in (b'Rd  ',b'Grn ',b'Bl  ')]
    if any(not 0<=v<=255 for v in values):raise ValueError()
    return {'at':row[b'Lctn'],'value':'#'+''.join(f'{math.floor(v+.5):02x}' for v in values)}


def _alpha(obj):
    row=_fields(obj,b'TrnS',{b'Opct':b'UntF',b'Lctn':b'long',b'Mdpn':b'long'})
    unit,amount=row[b'Opct']
    if unit!=b'#Prc' or not 0<=amount<=100 or row[b'Mdpn']!=50:raise ValueError()
    return {'at':row[b'Lctn'],'value':amount}


def parse(data):
    try:
        if not 1<=len(data)<=MAX_BYTES:raise ValueError()
        r=_Descriptor(data)
        if r.tag()!=b'8BGR' or (r.number('H'),r.number('I'))!=(5,16):raise ValueError()
        presets=_fields(r.descriptor(0),b'null',{b'GrdL':b'VlLs'})[b'GrdL']
        if len(presets)!=1 or r.offset!=len(r.data):raise ValueError()
        root=_fields(_object(presets[0]),b'Grdn',{b'Grad':b'Objc'})[b'Grad']
        desc=_fields(root,b'Grdn',{b'Nm  ':b'TEXT',b'GrdF':b'enum',b'Intr':b'doub',b'Clrs':b'VlLs',b'Trns':b'VlLs'})
        if desc[b'GrdF']!=(b'GrdF',b'CstS') or desc[b'Intr']!=0:raise ValueError()
        colors=[_color(_object(o)) for o in desc[b'Clrs']]
        alphas=[_alpha(_object(o)) for o in desc[b'Trns']]
        if [v['at'] for v in colors]!=[0,4096] or [v['at'] for v in alphas]!=[0,4096]:raise ValueError()
        return colors,alphas
    except (ValueError,struct.error):
        raise ReadFault('GRD_TWO_ENDPOINT_LINEAR_REQUIRED') from None


class ApprovedGRDPreviewStore(ApprovedStagedReadStore):
    prefix='GRD_PREVIEW'
    suffix='.grd'
    max_bytes=MAX_BYTES

    def get_approved_grd_preview(self,approval_id,width,height,angle,opacity_percent):
        if any(type(n) is not int or not lo<=n<=hi for n,lo,hi in
               ((width,1,1920),(height,1,1920),(angle,0,359),(opacity_percent,0,100))):
            raise ReadFault('INVALID_GRD_PREVIEW_ARGUMENTS')
        colors,alphas=parse(self._approved_bytes(approval_id))
        geometry=fill_layers.normalize({'version':1,'width':width,'height':height,'mode':'grd',
            'first':colors[0]['value'],'second':colors[1]['value'],'angle':angle,'size':32,
            'opacity':opacity_percent/100,'grd':{'name':'','colors':colors,'alphas':alphas}},
            {'type':'image','width':width,'height':height})
        return {'kind':'approved_grd_two_endpoint_preview','width':geometry['width'],'height':geometry['height'],
                'angle':geometry['angle'],'opacityPercent':opacity_percent,'colors':geometry['grd']['colors'],
                'alphas':geometry['grd']['alphas'],'namesIncluded':False,'registeredInEditor':False}
