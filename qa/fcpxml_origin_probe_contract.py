"""Read-free projection from the successful explicit-VUI fixture preparation.

This is the same closed probe and RIFF/DC predicate code from 97185f89
with only the fixed allowed stream-tag dictionary inlined. The generation,
subprocess, permission policy and historical diagnostic launchers are not
included here. No source or filesystem access on import or invocation.
"""
import json
from pathlib import Path
import struct
from qa import fcpxml_origin_media_contract as contract

ROOT=Path('/private/tmp/cut-fcpxml-origin-media-fixture-explicit-vui-185')
CLOCK_CAP=256*1024
need=contract.need
EXPECTED_TAGS={
    'encoder':'Lavc61.19.101 libx264','handler_name':'VideoHandler',
    'language':'und','vendor_id':'[0][0][0][0]',
}


def validate_dc_wav(body):
    # Independently inspect only the exact owned generated WAV bytes.
    # Finite RIFF PCM layout: optional bounded encoder INFO, no other chunks.
    need(type(body) is bytes and 12<=len(body)<=200000 and body[:4]==b'RIFF'
         and body[8:12]==b'WAVE' and struct.unpack_from('<I',body,4)[0]==len(body)-8)
    cursor=12;seen=set();fmt=None;data=None
    while cursor<len(body):
        need(cursor+8<=len(body))
        tag=body[cursor:cursor+4];size=struct.unpack_from('<I',body,cursor+4)[0]
        end=cursor+8+size;next_pos=end+(size%2)
        need(tag in (b'fmt ',b'LIST',b'data') and tag not in seen and next_pos<=len(body)
             and (size%2==0 or body[end:next_pos]==b'\0'))
        seen.add(tag);chunk=body[cursor+8:end]
        if tag==b'fmt ':
            need(size==16 and not seen.intersection({b'data'}))
            fmt=struct.unpack('<HHIIHH',chunk)
        elif tag==b'LIST':
            need(4<=size<=4096 and chunk[:4]==b'INFO' and fmt is not None and data is None)
        else:
            need(fmt is not None and size==192000)
            data=chunk
        cursor=next_pos
    need(cursor==len(body) and fmt==(1,2,48000,192000,4,16)
         and data==struct.pack('<hh',4096,-4096)*48000)
    return True


def normalize_probe(name,raw,trace=None):
    def mark(check):
        if trace is not None:trace.enter_probe_check(check)
    mark('raw-bound')
    need(name in contract.NAMES and type(raw) is bytes and 0<len(raw)<=CLOCK_CAP)
    mark('json')
    doc=json.loads(raw,object_pairs_hook=contract.unique)
    video=name==contract.NAMES[0]
    frames='frames' if video else 'packets'
    mark('inventory')
    need(type(doc) is dict and set(doc)<= {'streams','format',frames,'programs','stream_groups'}
         and doc.get('programs',[])==[] and doc.get('stream_groups',[])==[])
    mark('stream-count')
    need(type(doc['streams']) is list and len(doc['streams'])==1)
    mark('stream-shape')
    s=doc['streams'][0];f=doc['format']
    need(type(s) is dict and type(f) is dict and type(s.get('index')) is int and s['index']==0)
    mark('origin')
    need(s.get('start_pts',0)==0 and s.get('start_time','0.000000')=='0.000000'
         and f.get('start_time','0.000000')=='0.000000' and f.get('nb_streams')==1
         and f.get('nb_programs',0)==0 and f.get('nb_stream_groups',0)==0)
    mark('source-identity')
    need(f.get('filename')==str(ROOT/name))
    mark('stream-side-data')
    need(s.get('side_data_list',[])==[])
    mark('tag-shape')
    tags=s.get('tags',{});format_tags=f.get('tags',{})
    need(type(tags) is dict and type(format_tags) is dict)
    if video:
        mark('video-stream-tags')
        need(all(EXPECTED_TAGS.get(k)==v for k,v in tags.items()))
        mark('video-format-tags')
        need(set(format_tags)<= {'major_brand','minor_version','compatible_brands','encoder'}
             and all(type(v) is str and 0<len(v)<=128 for v in format_tags.values()))
    else:
        mark('audio-tags')
        need(not tags and set(format_tags)<= {'encoder'} and all(type(v) is str and 0<len(v)<=128 for v in format_tags.values()))

    mark('disposition')
    disposition=s.get('disposition',{})
    need(type(disposition) is dict)
    need(not any(v for k,v in disposition.items() if k!='default'))
    spans=[]
    if video:
        required={'codec_type':'video','codec_name':'h264','width':1280,'height':720,
                  'r_frame_rate':'25/1','avg_frame_rate':'25/1','time_base':'1/25000',
                  'duration_ts':100000,'nb_frames':'100','pix_fmt':'yuv420p','field_order':'progressive',
                  'sample_aspect_ratio':'1:1','color_space':'bt709','color_transfer':'bt709','color_primaries':'bt709'}
        for k,v in required.items():
            mark('stream-field-'+k)
            need(contract.strict_equal(s.get(k),v))
        mark('video-format')
        need(f.get('format_name')=='mov,mp4,m4a,3gp,3g2,mj2' and f.get('duration')=='4.000000')
        mark('video-frame-count')
        entries=doc[frames];need(type(entries) is list and len(entries)==100)
        for i,row in enumerate(entries):
            mark('video-frame-geometry')
            need(type(row) is dict and row.get('media_type')=='video' and row.get('stream_index')==0
                 and row.get('width')==1280 and row.get('height')==720
                 and row.get('pix_fmt')=='yuv420p' and row.get('interlaced_frame',0)==0)
            mark('video-frame-pts')
            need(type(row.get('pts')) is int and type(row.get('best_effort_timestamp')) is int
                 and row['pts']==row['best_effort_timestamp']==i*1000)
            mark('video-frame-duration')
            need(type(row.get('duration')) is int and row['duration']==1000)
            mark('video-frame-side-data')
            side=row.get('side_data_list',[])
            need(side==[] or (i==0 and side==[{'side_data_type':'H.26[45] User Data Unregistered SEI message'}]))
            spans.append([i*1000,1000])
    else:
        req={'codec_type':'audio','codec_name':'pcm_s16le','sample_rate':'48000','channels':2,
             'sample_fmt':'s16','bits_per_sample':16,'time_base':'1/48000','duration_ts':48000}
        for k,v in req.items():
            mark('stream-field-'+k)
            need(contract.strict_equal(s.get(k),v))
        mark('audio-format')
        need(s.get('channel_layout') in (None,'stereo') and f.get('format_name')=='wav' and f.get('duration')=='1.000000')
        mark('audio-packet-count')
        entries=doc[frames];need(type(entries) is list and 1<=len(entries)<=2048)
        cursor=0
        for row in entries:
            mark('audio-packet-clock')
            need(type(row) is dict and row.get('codec_type')=='audio' and row.get('stream_index')==0
                 and type(row.get('pts')) is int and type(row.get('dts')) is int
                 and type(row.get('duration')) is int and type(row.get('size')) is str
                 and row['pts']==row['dts']==cursor and 0<row['duration']<=48000-cursor
                 and row['size']==str(row['duration']*4) and row.get('side_data_list',[])==[])
            spans.append([cursor,row['duration'],int(row['size'])]);cursor+=row['duration']
        mark('audio-packet-end')
        need(cursor==48000)
    return {'stream':dict(contract.VIDEO if video else contract.AUDIO),'spans':spans}
