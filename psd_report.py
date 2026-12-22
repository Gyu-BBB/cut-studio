"""Read-only, bounded PSD import compatibility report."""
import struct
import psd_icc

from psd_io import HEADER, inspect_psd
from psd_layers import Reader, META_KEYS, DEFAULT_RANGE, MAX_RENDERED_PIXELS, MAX_CANVAS_PIXELS, MAX_LAYER_PIXELS, simple_raster_mask

MODES={0:'Bitmap',1:'Grayscale',2:'Indexed',3:'RGB',4:'CMYK',7:'Multichannel',8:'Duotone',9:'Lab'}
TAGS={}
for code, labels in {
    'text':'tySh TySh Txt2', 'group':'lsct lsdk', 'layer_style':'lrFX lfx2 lmfx',
    'smart_object':'SoLd SoLE PlLd plLd lnkD lnk2 lnk3 lnkE', 'layer_mask':'vmsk vsms FMsk LMsk',
    'vector':'vogk vscg vstk', 'adjustment':'SoCo GdFl PtFl brit levl curv expA vibA hue2 blnc blwh phfl mixr clrL nvrt post thrs grdm selc CgEd',
}.items():
    TAGS.update((t.encode(),code) for t in labels.split())
TAGS[b'hue ']='adjustment'


STRUCTURE_KINDS=('text','smartObject','rasterMask','vectorMask')


def structural_marker(key,payload):
    # These are known headers in layer-local tagged blocks, not validated
    # descriptor contents. Never parse or follow linked-object paths here.
    if key==b'TySh' and len(payload)>=56:
        if bytes(payload[:2])==b'\0\1' and bytes(payload[50:56])==b'\0\x32\0\0\0\x10':
            return 'text'
    if key==b'SoLd' and len(payload)>12:
        if bytes(payload[:12])==b'soLD\0\0\0\x04\0\0\0\x10':
            return 'smartObject'
    if key in (b'PlLd',b'plLd') and len(payload)>=97:
        if bytes(payload[:8])==b'plcL\0\0\0\x03':
            return 'smartObject'
    if key in (b'vmsk',b'vsms') and len(payload)>=8 and bytes(payload[:4])==b'\0\0\0\x03':
        return 'vectorMask'
    return None


def inspect(data, capacity, *, allow_mask=False):
    report={'layerCount':None,'mode':None,'depth':None,'width':None,'height':None,
            'canFlatten':False,'issues':[],'omitted':0}
    inventory=report['structureInventory']={'scope':'not_scanned','layersChecked':0,'counts':None}
    def note(code, layer=None, warning=False, tag=None):
        issue={'code':code,'level':'notice' if warning else 'block'}
        if layer is not None:issue.update(index=layer[0],name=layer[1])
        if tag is not None:issue['tag']=tag.decode('ascii','backslashreplace').strip()
        if issue in report['issues']:return
        if len(report['issues'])<64:report['issues'].append(issue)
        else:
            report['omitted']+=1
            if not warning:report['omittedBlocker']=True
    try:
        sig,version,_,channels,h,w,depth,mode=HEADER.unpack_from(data)
        report.update(mode=MODES.get(mode,'#'+str(mode)),depth=depth,width=w,height=h)
        if sig==b'8BPS' and version==2:
            from psb_composite import inspect as inspect_psb, PSBError, LARGE_NOTICE_PIXELS
            report["format"]="PSB"
            try:
                plan=inspect_psb(data,report_layers=True)
            except PSBError as exc:
                note(exc.code);return report
            report["canFlatten"]=True
            report["layerRecords"]=plan.layer_records
            note("psb",warning=True)
            note("psb_layers")
            if w*h>LARGE_NOTICE_PIXELS:report["estimatedRgbaBytes"]=w*h*4
            if plan.metadata:note("document_metadata",warning=True)
            return report
        inspect_psd(data)
    except (ValueError,struct.error):
        note('invalid_header');return report
    if depth in (16,32):
        report.update(compositeDepthBlocked=True, depthChannels=channels)
        note('precision_loss')
    if mode!=3:note('color_mode')
    if depth!=8:note('depth')
    if channels>4:note('extra_channels',warning=True)
    def resource_scan(resources):
        n=0; profiles=[]; untagged=False
        while resources.remaining():
            n+=1
            if n>4096:raise ValueError()
            sig,key,ln=resources.unpack('4sHB')
            if sig not in (b'8BIM',b'8B64'):raise ValueError()
            resources.take(ln+((ln+1)%2))
            size=resources.n('I')
            payload=resources.take(size)
            resources.take(size%2)
            if key==1039:
                if len(profiles)<2:profiles.append(payload if size<=psd_icc.MAX_PROFILE else None)
            if key==1041 and size:untagged=untagged or bytes(payload[:1])!=bytes(1)
            if size and key in (1024,1026,1065,1072):note('document_metadata',warning=True)
        if (profile:=psd_icc.policy(profiles,untagged,mode==3 and depth==8)) is not None:
            report["iccProfile"]=profile
            note("icc_depth" if report.get("compositeDepthBlocked") else
                 "icc_srgb" if profile["state"]=="srgb" else "icc",warning=True)
    def tags(extra):
        n=0
        while extra.remaining():
            n+=1
            if n>4096:raise ValueError()
            if extra.remaining()<12:
                if any(extra.take(extra.remaining())):raise ValueError()
                break
            sig,key,size=extra.unpack('4s4sI')
            if sig!=b'8BIM':raise ValueError()
            payload=extra.take(size);extra.take(size%2)
            yield key,payload
    try:
        r=Reader(data)
        r.take(HEADER.size)
        r.section()
        resources=r.section()
        lm=r.section()
        report['canFlatten']=not report.get('compositeDepthBlocked') and r.remaining()>2
        resource_scan(resources)
        if report.get('compositeDepthBlocked'):
            # This is a metadata-only report. Higher precision may store
            # alternate Lr16/Lr32 layer info; zero primary records is not
            # evidence of zero source layers.
            return report
        info=lm.section() if lm.remaining() else Reader(b'')
        count=abs(info.n('h')) if info.remaining() else 0
        report['layerCount']=count
        if not count:note('no_layers')
        if count>capacity or count*w*h>MAX_RENDERED_PIXELS or w*h>MAX_CANVAS_PIXELS:note('capacity')
        if count>512:raise ValueError()
        area=0; editable_masks=0
        inventory.update(scope='partial',counts=dict.fromkeys(STRUCTURE_KINDS,0))
        uncertain_structure=False
        channel_lengths=[]
        for i in range(1,count+1):
            top,left,bottom,right,nc=info.unpack('iiiiH')
            if nc>64:raise ValueError()
            channel_records=[info.unpack('hI') for _ in range(nc)]
            channel_lengths.extend(n for _,n in channel_records)
            sig,blend,opacity,clipping,flags,pad=info.unpack('4s4sBBBB')
            if sig!=b'8BIM' or pad:raise ValueError()
            extra=info.section()
            mask=extra.section()
            ranges=extra.section().d
            ln=extra.n('B')
            name=bytes(extra.take(ln)).decode('mac_roman','replace')
            extra.take((-(ln+1))%4)
            flags_found=[]
            markers=set()
            for key,p in tags(extra):
                found=structural_marker(key,p)
                if found is not None:markers.add(found)
                elif key in {b'TySh',b'tySh',b'Txt2',b'SoLd',b'SoLE',b'PlLd',b'plLd',b'vmsk',b'vsms'}:
                    uncertain_structure=True
                if key==b'luni':
                    u=Reader(p);length=u.n('I')
                    if length>8192:raise ValueError()
                    name=bytes(u.take(length*2)).decode('utf-16-be','replace').rstrip('\0')
                elif key not in META_KEYS:flags_found.append((TAGS.get(key,'unknown_tag'),key))
                elif key==b'lspf' and any(p):flags_found.append(('locks',None))
            layer=i,''.join(c if c.isprintable() else ' ' for c in name).strip()[:65]
            if len(name)>65:note('layer_name',layer,True)
            for key,tag in flags_found:note(key,layer,key=='locks',tag if key=='unknown_tag' else None)
            ww,hh=right-left,bottom-top;area+=max(ww,0)*max(hh,0)
            if not (0<ww<=8192 and 0<hh<=8192) or ww*hh>MAX_LAYER_PIXELS or area>MAX_RENDERED_PIXELS:
                note('pixel_geometry',layer)
            ids={k for k,_ in channel_records}
            supported=allow_mask and simple_raster_mask(Reader(mask.d),(top,left,bottom,right),w,h,ids)
            if supported:
                editable_masks+=1
                note('raster_matte' if supported[:4]==(0,0,w,h) else 'positioned_raster_matte',layer,warning=True)
            elif -2 in ids or -3 in ids or mask.remaining():note('layer_mask',layer)
            if mask.remaining()>=18 or any(k in (-2,-3) and n>=2 for k,n in channel_records):
                markers.add('rasterMask')
            elif mask.remaining() or -2 in ids or -3 in ids:
                uncertain_structure=True
            for marker in markers:inventory['counts'][marker]+=1
            inventory['layersChecked']+=1
            if len(ids)!=nc or ids-({-2} if supported else set()) not in ({0,1,2},{-1,0,1,2}):note('channels',layer)
            if blend!=b'norm':note('blend_mode',layer,tag=blend)
            if clipping:note('clipping',layer)
            if flags&24==24:note('non_pixel',layer)
            if flags&1:note('locks',layer,True)
            if ranges and (len(ranges)>40 or bytes(ranges)!=DEFAULT_RANGE*(len(ranges)//8)):note('blend_ranges',layer)
            if left<0 or top<0 or right>w or bottom>h:note('off_canvas',layer,True)
        pixels=sum(channel_lengths)
        info.take(pixels)
        if info.remaining()>1 or any(info.take(info.remaining())):raise ValueError()
        if lm.remaining():
            if lm.section().remaining():note('global_mask')
            for key,_ in tags(lm):
                if key in (b'Lr16',b'Lr32',b'Layr'):uncertain_structure=True
                note('alternate_layers' if key in (b'Lr16',b'Lr32',b'Layr') else 'document_metadata',warning=key not in (b'Lr16',b'Lr32',b'Layr'))
        if allow_mask:
            if editable_masks!=1:note('one_simple_mask')
            if count+1>capacity or (count+1)*w*h>MAX_RENDERED_PIXELS:note('capacity')
            if report.get('iccProfile',{}).get('state') not in (None,'untagged','srgb'):
                note('mask_color')
        if not uncertain_structure:inventory['scope']='primary_checked'
    except (ValueError,struct.error):
        note('structure')
    return report


def blocked(report):
    return report.get('omittedBlocker') or any(i['level']=='block' for i in report['issues'])


def needs_composite_consent(report):
    # A normal flattened RGB/8-only PSD (with no tracked metadata) needs no second click.
    return report['layerCount']!=0 or any(x['code']!='no_layers' for x in report['issues'])
