"""Native Kdenlive project exchange: export, import and comparison through the real validator.

No server, network, FFmpeg or Kdenlive.  The expected XML is checked with a separate reader.
"""
import copy
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
HOME=tempfile.TemporaryDirectory();os.environ['CUT_STUDIO_DATA']=str(Path(HOME.name)/'컷 스튜디오 데이터')
import server
import kdenlive_project as kd
from kdenlive_format import RATES,clock,frames,parse_xml

APP=server.FEATURES.app;server.MEDIA.mkdir(parents=True)


def media(ident,name,kind,duration,audio=False,size=(1920,1080)):
    file=ident+Path(name).suffix;(server.MEDIA/file).write_bytes((ident*900).encode())
    row={'id':ident,'name':name,'type':kind,'duration':duration,'width':size[0],'height':size[1],'hasAudio':audio,'url':'/media/'+ident,'filename':file}
    (server.MEDIA/(ident+'.json')).write_text(json.dumps(row,ensure_ascii=False),encoding='utf-8')
    return server.asset_public(row)


SCENE=media('clipA','제주 바다 & 하늘.mp4','video',20,True)
WALK=media('clipB','걷기 (2).mov','video',12)
LOGO=media('logo1','로고 투명.png','image',5,size=(800,800))
SONG=media('song1','배경 음악.wav','audio',60,True)


def project(name,fps,tracks,clips,assets,**more):
    return server.validate({'version':1,'id':'p-'+str(abs(hash(name)))[:12],'name':name,'width':1920,'height':1080,'fps':fps,
        'tracks':tracks,'clips':clips,'assets':[{'id':a['id']} for a in assets],**more})


def main_project(fps=25):
    s=lambda n:n/fps
    return project('첫 시퀀스',fps,[
        {'id':'a1','name':'배경 음악','type':'audio','audioGainDb':-3.5},{'id':'v1','name':'본편','type':'visual'},
        {'id':'v2','name':'로고','type':'visual','locked':True},{'id':'v3','name':'제목','type':'visual','muted':True}],[
        {'id':'c1','trackId':'v1','kind':'video','assetId':'clipA','start':0,'duration':s(100),'sourceIn':s(37),'volume':.5,'fadeIn':s(10),'audioFadeIn':s(12)},
        {'id':'c2','trackId':'v1','kind':'video','assetId':'clipB','start':s(80),'duration':s(75),'sourceIn':s(3),'brightness':.2,
         'transition':{'kind':'dissolve','fromId':'c1','duration':s(20)},'effects':[{'type':'mirrorHorizontal','enabled':True},{'type':'photoGray','enabled':False}]},
        {'id':'c3','trackId':'v1','kind':'video','assetId':'clipA','start':s(170),'duration':s(50),'sourceIn':s(150),'fadeOut':s(8),'ratePercent':150},
        {'id':'g1','trackId':'v2','kind':'image','assetId':'logo1','start':s(5),'duration':s(60),'x':.2,'y':.3,'scale':.25,'opacity':.8,'rotation':-30,
         'motionKeys':[{'t':0,'x':.2,'y':.3,'ease':'linear'},{'t':.5,'x':.6,'y':.3,'ease':'hold'},{'t':1,'x':.9,'y':.7,'ease':'linear'}]},
        {'id':'g2','trackId':'v2','kind':'image','assetId':'logo1','start':s(90),'duration':s(40),
         'transformKeys':{'scale':[{'t':0,'v':.5,'ease':'easeIn'},{'t':1,'v':1.5,'ease':'linear'}],'opacity':[{'t':0,'v':0,'ease':'linear'},{'t':.25,'v':1,'ease':'linear'}],
                          'rotation':[{'t':0,'v':0,'ease':'easeOut'},{'t':.5,'v':90,'ease':'linear'}]}},
        {'id':'t1','trackId':'v3','kind':'text','start':s(20),'duration':s(70),'text':'안녕 <세계> & "컷"\n둘째 줄','fontSize':62,'color':'#bdf3e3',
         'textAlign':'left','lineSpacing':12,'x':.4,'y':.6,'scale':1.2},
        {'id':'m1','trackId':'a1','kind':'audio','assetId':'song1','start':s(10),'duration':s(200),'sourceIn':s(30),'volume':.9,'audioFadeIn':s(25),'audioFadeOut':s(50)},
        ],[SCENE,WALK,LOGO,SONG],markers=[{'id':'k1','name':'도입','time':s(12)},{'id':'k2','name':'끝','time':s(219)}],exportRange={'in':s(20),'out':s(180)})


def second_project(fps=25):
    s=lambda n:n/fps
    return project('둘째 시퀀스',fps,[{'id':'x1','name':'분리 소리','type':'audio'},{'id':'y1','name':'영상','type':'visual'}],[
        {'id':'d1','trackId':'y1','kind':'video','assetId':'clipA','start':s(7),'duration':s(33),'sourceIn':s(11),'audioDetached':True,'avPeerId':'d2'},
        {'id':'d2','trackId':'x1','kind':'audio','assetId':'clipA','start':s(7),'duration':s(33),'sourceIn':s(11),'audioFromVideo':True,'avOriginId':'d1','avPeerId':'d1','volume':.25},
        {'id':'d3','trackId':'y1','kind':'video','assetId':'clipA','start':s(40),'duration':s(10),'sourceIn':0,'audioDetached':True}],[SCENE])


def export(projects):
    for extra in projects[1:]:server.write_json(server.PROJECTS/(extra['id']+'.cutstudio.json'),extra)
    return kd.write(server.FEATURES,{'project':projects[0],'others':[p['id'] for p in projects[1:]]})


def bring(xml,name='내 작업.kdenlive',mapping=None,strict=True):
    document,stem=kd.read(APP,{'xml':xml,'name':name})
    found={k:v[0] for k,v in kd.match(APP,document,kd.library(APP)).items()}
    built,losses,_=kd.convert(APP,document,document.sequences,found if mapping is None else mapping,stem,strict=strict)
    return [kd.accept(APP,p) for p in built] if strict else built,losses,document


DEFAULTS={'effects':[],'motionKeys':[],'transformKeys':{},'ratePercent':100}
FIELDS=('kind','assetId','start','duration','sourceIn','x','y','scale','opacity','rotation','volume','brightness','fadeIn','fadeOut','audioFadeIn','audioFadeOut',
    'motionKeys','transformKeys','effects','text','fontSize','fontFamily','textAlign','lineSpacing','color','ratePercent','audioDetached','audioFromVideo')


def still(clip,key):
    """Keyframes replace the fixed value of the same property."""
    return None if key in (clip.get('transformKeys') or {}) or key in ('x','y') and clip.get('motionKeys') else clip.get(key,DEFAULTS.get(key))


def shape(p):
    """A project without its random IDs."""
    order={t['id']:(t['type'],i) for i,t in enumerate(p['tracks'])};clips=sorted(p['clips'],key=lambda c:(order[c['trackId']][0],order[c['trackId']][1],c['start']))
    at={c['id']:i for i,c in enumerate(clips)}
    return {'size':(p['width'],p['height'],p['fps']),'tracks':[{k:v for k,v in t.items() if k!='id'} for t in sorted(p['tracks'],key=lambda t:t['type'])],
        'clips':[{**{k:still(c,k) for k in FIELDS},'transition':c.get('transition') and {**c['transition'],'fromId':at[c['transition']['fromId']]},
                  'peer':at.get(c.get('avPeerId'))} for c in clips],
        'markers':[(m['name'],m['time']) for m in p['markers']],'range':p['exportRange'],'assets':sorted(a['id'] for a in p['assets'])}


def equal(left,right,where=''):
    if type(left) in (int,float) and type(right) in (int,float):assert abs(left-right)<2e-5,(where,left,right)
    elif isinstance(left,dict):
        assert left.keys()==right.keys(),(where,left.keys()^right.keys())
        for key in left:equal(left[key],right[key],f'{where}.{key}')
    elif isinstance(left,(list,tuple)):
        assert len(left)==len(right),(where,left,right)
        for index,(a,b) in enumerate(zip(left,right)):equal(a,b,f'{where}[{index}]')
    else:assert left==right,(where,left,right)


def refused(fn,text):
    try:fn()
    except ValueError as error:assert text in str(error),str(error)
    else:raise AssertionError('accepted: '+text)


def test_round_trip():
    for fps in RATES:
        projects=[main_project(fps),second_project(fps)];before=copy.deepcopy(projects)
        xml,report,captions=export(projects)
        assert projects==before and not captions
        back,losses,_=bring(xml)
        assert [p['name'] for p in back]==['첫 시퀀스','둘째 시퀀스']
        for old,new in zip(projects,back):equal(shape(old),shape(new),old['name'])
        again,_,_=kd.write(server.FEATURES,{'project':back[0],'others':[]})
        equal(shape(bring(again)[0][0]),shape(projects[0]))
    assert {row['code'] for row in report['losses']}=={'title-metrics'},report['losses']
    assert not losses,losses


def test_file_structure():
    xml,_,_=export([main_project(),second_project()]);root=ET.fromstring(xml);ids={n.get('id'):n for n in root if n.get('id')}
    value=lambda node,key:next((p.text or '' for p in node.findall('property') if p.get('name')==key),None)
    assert root.get('producer')=='main_bin' and len(ids)==len([n for n in root if n.get('id')])
    seen=set()
    for node in root:                      # MLT resolves references in document order.
        for ref in node.iter():
            if ref.get('producer') and node.tag!='mlt':assert ref.get('producer') in seen,ref.attrib
        seen.add(node.get('id'))
    sequences=[n for n in root.findall('tractor') if value(n,'kdenlive:uuid')]
    assert len(sequences)==2 and all(re.fullmatch(r'\{[0-9a-f-]{36}\}',n.get('id')) for n in sequences)
    main=sequences[0];tracks=[ids[t.get('producer')] for t in main.findall('track')][1:]
    assert [value(t,'kdenlive:audio_track') for t in tracks]==['1','1',None,None,None]
    assert [value(t,'kdenlive:track_name') for t in tracks]==['배경 음악','','본편','로고','제목']
    assert [t.get('hide') for t in main.findall('track')][1:]==['video','video','audio','audio','both'] and value(tracks[3],'kdenlive:locked_track')=='1'
    picture=[ids[t.get('producer')] for t in tracks[2].findall('track')]
    first,second=picture[0].findall('entry')[0],picture[1].findall('entry')[0]
    assert (first.get('in'),first.get('out'))==('00:00:01.480','00:00:05.440')       # 37…136, inclusive
    assert picture[1].find('blank').get('length')=='00:00:03.200' and (second.get('in'),second.get('out'))==('00:00:00.120','00:00:03.080')
    mix=tracks[2].find('transition');assert (value(mix,'mlt_service'),mix.get('in'),mix.get('out'))==('luma','00:00:03.200','00:00:04.000')
    assert json.loads(value(main,'kdenlive:sequenceproperties.guides'))[0]=={'comment':'도입','pos':12,'type':0}
    assert any(g['type']=='AVSplit' for g in json.loads(value(main,'kdenlive:sequenceproperties.groups')))
    speed=next(n for n in root.findall('producer') if value(n,'mlt_service')=='timewarp')
    assert value(speed,'warp_speed')=='1.5' and value(speed,'warp_resource').endswith('clipA.mp4') and '컷 스튜디오 데이터' in value(speed,'warp_resource')
    document=ET.fromstring(next(value(n,'xmldata') for n in root.findall('producer') if value(n,'mlt_service')=='kdenlivetitle'))
    assert document.find('item/content').text=='안녕 <세계> & "컷"\n둘째 줄'
    entries=[e.get('producer') for e in ids['main_bin'].findall('entry')];assert entries[:2]==[n.get('id') for n in sequences]
    for asset in ('제주 바다 & 하늘.mp4','로고 투명.png'):assert any(value(ids[e],'kdenlive:clipname')==asset for e in entries)


def test_losses_are_named():
    p=main_project();p['clips'][0].update(cropLeft=.1,contrast=1.2,audioFX={'highpass':80});p['clips'][1]['transition']['kind']='wipeLeft'
    p['clips'][1]['effects']=[{'type':'posterize','enabled':True,'levels':5}];p['projectNotes']=None;p.pop('projectNotes')
    p['tracks'].append({'id':'cap','name':'자막 1','type':'visual','role':'caption','muted':False})
    p['clips'].append({'id':'s1','trackId':'cap','kind':'text','text':'자막이에요','start':1,'duration':2,'fontSize':48,'color':'#ffffff'})
    p=server.validate(p);xml,report,captions=export([p]);codes={(row['code'],row['ko']) for row in report['losses']}
    assert {'field','effect','transition','captions','title-metrics'}<={code for code,_ in codes},codes
    assert any('자르기' in ko for _,ko in codes) and any('대비' in ko for _,ko in codes)
    assert captions==[{'sequence':'첫 시퀀스','track':'자막 1','text':'1\n00:00:01,000 --> 00:00:03,000\n자막이에요\n'}]
    p['tracks'].append({**p['tracks'][-1],'id':'cap2'});p['clips'].append({**p['clips'][-1],'id':'s2','trackId':'cap2','text':'Subtitle'})
    assert [row['text'].split('\n')[2] for row in export([server.validate(p)])[2]]==['자막이에요','Subtitle'],'equal track names keep both files'
    p['clips'][1].pop('transition');refused(lambda:export([server.validate(p)]),'전환 없이 겹친')
    other=second_project(30);refused(lambda:export([main_project(),other]),'프레임 속도가 달라')


def test_groups_and_small_projects():
    p=main_project();p['clipGroups']=[{'id':'gr','members':[{'clipId':'c1'},{'clipId':'g1'}]}]
    sources={a['id']:{**a,'path':'/m/'+a['id'],'hash':'','size':0} for a in (SCENE,WALK,LOGO,SONG)}
    xml,losses,_=kd.kdenlive_write.export([p],sources);groups=json.loads(re.search(r'sequenceproperties\.groups">(.*?)</property>',xml,re.S)[1].replace('&quot;','"'))
    joined=next(g for g in groups if g['type']=='Normal');assert [c['type'] for c in joined['children']]==['AVSplit','Leaf']
    # Track numbers count from the lowest one: two sound tracks, then 본편, 로고, 제목.
    assert [c['data'] for c in joined['children'][0]['children']]==['1:0','2:0'] and joined['children'][1]['data']=='3:5'
    assert {row['code'] for row in losses.report()}=={'title-metrics'}
    refused(lambda:export([project('빈 작업',25,[{'id':'v1','name':'영상','type':'visual'}],[],[])]),'내보낼 클립이 없어요')
    words=project('자막만',25,[{'id':'cap','name':'자막','type':'visual','role':'caption'}],[{'id':'s1','trackId':'cap','kind':'text','text':'안녕','start':0,'duration':1,'fontSize':48,'color':'#ffffff'}],[])
    xml,_,captions=export([words]);assert len(captions)==1 and bring(xml)[0][0]['clips']==[]
    back=project('거꾸로',25,[{'id':'v1','name':'영상','type':'visual'}],[{'id':'c1','trackId':'v1','kind':'video','assetId':'clipA','start':0,'duration':1.6,'sourceIn':1.2}],[SCENE])
    for sound in (False,True):
        back['clips'][0].update(reverseVideo=True,reverseAudio=sound);xml,_,_=kd.kdenlive_write.export([back],sources)
        assert xml.count('kdenlive:audio_track')==(3 if sound else 0),'a reversed clip is silent unless its sound is reversed too'
        document=kd.read(APP,{'xml':xml,'name':''})[0];losses=kd.Losses();ready={**SCENE,'reverseSource':{'version':1,'fps':25,'frames':500}}
        clip=kd.kdenlive_read.Builder(document,document.sequences[0],{'s1':ready},losses,lambda:'n').project('거꾸로','p')['clips'][0]
        assert (clip['reverseVideo'],clip['sourceIn'],clip['duration'],clip['volume'])==(True,1.2,1.6,1) and bool(losses.rows)==sound
    many=kd.Losses()
    for index in range(5000):many.add('effect','클립',label=(f'효과 {index}'*50,'x'))
    rows=many.report();assert len(rows)<=201 and sum(row['count'] for row in rows)==5000 and max(len(row['ko']) for row in rows)<120


def test_sequences_inside_one_project():
    """The project field ``sequences`` belongs to another module, so its shape is written by hand here."""
    s=lambda n:n/25
    inner=second_project();outer=project('여는 시퀀스',25,[{'id':'n1','name':'겹침','type':'visual'}],[
        {'id':'n2','trackId':'n1','kind':'video','assetId':'clipA','start':s(4),'duration':s(30),'sourceIn':s(9),'opacity':.5},
        {'id':'n3','trackId':'n1','kind':'video','assetId':'clipB','start':s(34),'duration':s(20),'sourceIn':0}],[SCENE,WALK])
    derived={'id':'sequence-'+'0'*40,'name':'속','type':'video','duration':2,'width':1920,'height':1080,'hasAudio':True,'sequenceId':'in'}
    outer['clips'][0].update(assetId=derived['id'],sequenceId='in');outer['assets'].append(derived)
    outer['sequences']={'active':'top','list':[{'id':'in','name':'속','data':{k:v for k,v in inner.items() if k not in ('id','name','assets')}},{'id':'top','name':'여는 시퀀스'}]}
    rows=kd.timelines(outer);assert [r['name'] for r in rows]==['여는 시퀀스','속'] and rows[0]['clips'][0]['nested']==rows[1]['id']
    sources={a['id']:{**a,'path':str(server.MEDIA/(a['id']+'.mp4')),'hash':'','size':0} for a in (SCENE,WALK)}
    xml,losses,_=kd.kdenlive_write.export(rows,sources);assert not losses.report()
    root=ET.fromstring(xml);uids=[n.get('id') for n in root.findall('tractor') if n.get('id').startswith('{')]
    entries=[e.get('producer') for e in root.find("playlist[@id='main_bin']").findall('entry')][:2]
    assert entries==uids[::-1],'the inner sequence is written first, the open one is listed first'
    uses=[e for n in root.findall('playlist') if n.get('id')!='main_bin' for e in n.findall('entry') if e.get('producer')==uids[0]]
    assert [(e.get('in'),e.get('out')) for e in uses]==[('00:00:00.360','00:00:01.520')]*2       # Picture and sound.
    document=kd.read(APP,{'xml':xml,'name':'묶음.kdenlive'})[0];found={k:v[0] for k,v in kd.match(APP,document,kd.library(APP)).items()}
    (one,),report,_=kd.convert(APP,document,document.sequences,found,'묶음',strict=True,together=True)
    top,low=one['sequences']['list'];assert not report and one['name']=='묶음' and one['sequences']['active']==top['id'] and 'data' not in top
    clip=min(one['clips'],key=lambda c:c['start']);assert clip['sequenceId']==low['id'] and any(a['id']==clip['assetId'] and a['duration']==2 for a in one['assets'])
    assert (clip['start'],clip['duration'],clip['sourceIn'],clip['opacity'])==(s(4),s(30),s(9),.5) and not clip.get('audioDetached')
    equal(shape(server.validate({**low['data'],'id':'low','name':'속','assets':[{'id':'clipA'}]})),shape(inner))
    fresh=kd.read(APP,{'xml':xml,'name':''})[0];apart,report,_=kd.convert(APP,fresh,fresh.sequences,found,'',strict=True)
    assert len(apart)==2 and {row['code'] for row in report}=={'nested'},'without that field the nested clip is reported'
    outer['clips'][0]['sourceIn']=s(60);refused(lambda:kd.kdenlive_write.export(kd.timelines(outer),sources),'보다 짧아요')


FOREIGN='''<?xml version='1.0' encoding='utf-8'?>
<mlt LC_NUMERIC="C" producer="main_bin" version="7.24.0" root="/home/kim/영상 작업">
 <profile frame_rate_num="25" sample_aspect_num="1" display_aspect_den="9" colorspace="709" progressive="1" description="HD 1080p 25 fps" display_aspect_num="16" frame_rate_den="1" width="1920" height="1080" sample_aspect_den="1"/>
 <producer id="producer0" in="00:00:00.000" out="00:00:20.000"><property name="length">2147483647</property><property name="resource">black</property><property name="mlt_service">color</property><property name="kdenlive:playlistid">black_track</property></producer>
 <chain id="chain0" out="00:00:19.960"><property name="length">500</property><property name="resource">원본/제주 바다 &amp; 하늘.mp4</property><property name="mlt_service">avformat-novalidate</property><property name="kdenlive:id">4</property><property name="kdenlive:clipname">제주 바다 &amp; 하늘.mp4</property></chain>
 <producer id="producer1" in="00:00:00.000" out="00:00:06.640"><property name="length">167</property><property name="resource">3:원본/제주 바다 &amp; 하늘.mp4</property><property name="warp_speed">3</property><property name="warp_resource">원본/제주 바다 &amp; 하늘.mp4</property><property name="mlt_service">timewarp</property><property name="kdenlive:id">4</property></producer>
 <producer id="producer2" in="00:00:00.000" out="00:00:04.960"><property name="length">125</property><property name="resource">0xff0000ff</property><property name="mlt_service">color</property><property name="kdenlive:clipname">빨강</property></producer>
 <playlist id="playlist0"><property name="kdenlive:audio_track">1</property><blank length="00:00:01.000"/><entry producer="chain0" in="00:00:02.000" out="00:00:03.960"><filter id="filter0" in="00:00:02.000" out="00:00:03.960"><property name="level">00:00:00.000=-6.0206</property><property name="mlt_service">volume</property><property name="kdenlive_id">volume</property></filter></entry></playlist>
 <playlist id="playlist1"/>
 <tractor id="tractor0" in="00:00:00.000" out="00:00:02.960"><property name="kdenlive:audio_track">1</property><track hide="video" producer="playlist0"/><track hide="video" producer="playlist1"/></tractor>
 <playlist id="playlist2"><blank length="00:00:01.000"/><entry producer="chain0" in="00:00:02.000" out="00:00:03.960"><filter id="filter1" in="00:00:02.000" out="00:00:03.960"><property name="rotate_center">1</property><property name="mlt_service">qtblend</property><property name="kdenlive_id">qtblend</property><property name="rect">00:00:00.000=0 0 1920 1080 1.000000;00:00:01.000=480 270 960 540 0.500000</property><property name="rotation">00:00:00.000=0</property></filter><filter id="filter2" in="00:00:02.000" out="00:00:03.960"><property name="mlt_service">frei0r.pixeliz0r</property><property name="kdenlive_id">frei0r.pixeliz0r</property></filter></entry><entry producer="producer2" in="00:00:00.000" out="00:00:00.960"/><entry producer="producer1" in="00:00:01.000" out="00:00:01.960"/></playlist>
 <playlist id="playlist3"/>
 <tractor id="tractor1" in="00:00:00.000" out="00:00:04.960"><track hide="audio" producer="playlist2"/><track hide="audio" producer="playlist3"/></tractor>
 <tractor id="{11111111-1111-4111-8111-111111111111}" in="00:00:00.000" out="00:00:04.960"><property name="kdenlive:uuid">{11111111-1111-4111-8111-111111111111}</property><property name="kdenlive:clipname">Sequence 1</property><property name="kdenlive:sequenceproperties.guides">[{"comment":"여기","pos":30,"type":2}]</property><track producer="producer0"/><track hide="video" producer="tractor0"/><track hide="audio" producer="tractor1"/><transition id="transition0"><property name="a_track">0</property><property name="b_track">2</property><property name="mlt_service">qtblend</property><property name="internal_added">237</property></transition><transition id="transition1" in="00:00:01.000" out="00:00:02.000"><property name="mlt_service">composite</property><property name="kdenlive_id">wipe</property></transition></tractor>
 <playlist id="main_bin"><property name="kdenlive:docproperties.version">1.1</property><entry producer="{11111111-1111-4111-8111-111111111111}" in="0" out="0"/><entry producer="chain0" in="0" out="499"/></playlist>
</mlt>'''


def test_foreign_file():
    projects,losses,document=bring(FOREIGN);p=projects[0];clips=sorted(p['clips'],key=lambda c:c['start'])
    assert p['name']=='내 작업 · Sequence 1' and [t['type'] for t in p['tracks']]==['visual'] and len(clips)==2
    first,fast=clips
    assert (first['start'],first['sourceIn'],first['duration'],round(first['volume'],4))==(1,2,2,.5) and not first.get('audioDetached')
    assert [(k['t'],k['v']) for k in first['transformKeys']['scale']]==[(0,1),(.5,.5)] and first['transformKeys']['opacity'][1]['v']==.5 and not first.get('motionKeys')
    assert (fast['start'],fast['duration'],fast['sourceIn'],fast.get('ratePercent',100),fast['audioDetached'])==(4,1,3,100,True)
    assert {row['code'] for row in losses}=={'effect','clip','composition','speed','marker'},losses
    assert p['markers'][0]['time']==1.2 and [s['file'] for s in document.sources.values()]==['제주 바다 & 하늘.mp4']
    renamed=FOREIGN.replace('제주 바다 &amp; 하늘','다른 이름');refused(lambda:bring(renamed),'연결하지 않은 미디어')
    stamp,size=kd.file_hash(server.MEDIA/'clipA.mp4')
    hashed=renamed.replace('<property name="kdenlive:id">4</property>',f'<property name="kdenlive:file_hash">{stamp}</property><property name="kdenlive:file_size">{size}</property>')
    assert kd.match(APP,kd.read(APP,{'xml':hashed,'name':''})[0],kd.library(APP))=={'s1':('clipA','content')}
    proxied=FOREIGN.replace('>원본/제주 바다 &amp; 하늘.mp4<','>/proxy/ab12.mkv<').replace('<property name="kdenlive:id">4</property>','<property name="kdenlive:id">4</property><property name="kdenlive:originalurl">/원본/제주 바다 &amp; 하늘.mp4</property>')
    assert 'ab12.mkv' in proxied and [s['file'] for s in bring(proxied)[2].sources.values()]==['제주 바다 & 하늘.mp4']
    spare='<entry producer="chain9" in="0" out="9"/></playlist>\n</mlt>'
    extra=FOREIGN.replace(' <playlist id="playlist0">',' <chain id="chain9"><property name="resource">/x/안 쓴 영상.mov</property><property name="mlt_service">avformat</property></chain>\n <playlist id="playlist0">',1).replace('</playlist>\n</mlt>',spare)
    assert [row['names'] for row in bring(extra)[1] if row['code']=='unused']==[['안 쓴 영상.mov']]
    old=FOREIGN.replace('540 0.500000','540 50');assert min(bring(old)[0][0]['clips'],key=lambda c:c['start'])['transformKeys']['opacity'][1]['v']==.5
    loud=re.search(r'<filter id="filter0".*?</filter>',FOREIGN)[0];first=lambda text:min(bring(text)[0][0]['clips'],key=lambda c:c['start'])
    assert first(FOREIGN.replace(loud,loud*2))['volume']==.25,'two volume effects multiply'
    huge=FOREIGN.replace('=-6.0206','=99999');assert first(huge)['volume']==2 and any(row['code']=='range' for row in bring(huge)[1])
    refused(lambda:bring(renamed,mapping={'s1':'logo1'}),'종류가 다른');refused(lambda:bring(renamed,mapping={'s1':'song1'}),'영상이나 이미지')


def test_untrusted_input():
    for source,text in (('<!DOCTYPE mlt [<!ENTITY a "b">]><mlt>&a;</mlt>','DTD'),('<mlt><a></mlt>','XML'),('<svg/>','아니에요'),
            ('<mlt>'+'<a>'*40+'</a>'*40+'</mlt>','복잡'),(FOREIGN.replace('frame_rate_num="25"','frame_rate_num="30000"').replace('frame_rate_den="1"','frame_rate_den="1001"'),'29.970'),
            (FOREIGN.replace('width="1920"','width="1234"'),'1234'),(FOREIGN.replace('producer="playlist2"','producer="nope"'),'연결이 끊어'),
            (FOREIGN.replace('length="00:00:01.000"','length="99:00:01.000"'),'30분'),(FOREIGN.replace('length="00:00:01.000"','length="soon"'),'시간 값')):
        refused(lambda:bring(source),text)
    for fps in RATES:assert all(frames(clock(n,fps),fps)==n for n in range(0,fps*1800,11))
    assert frames('00:00:02:03',25)==53 and frames('77',25)==77 and frames('00:00:01,960',25)==49


for name,fn in list(globals().items()):
    if name.startswith('test_'):fn()
HOME.cleanup()
print('PASS kdenlive project exchange: two sequences, nesting, five rates, loss report, foreign file, refusals')
