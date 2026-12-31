"""Caption languages on the server: fields, burned-in languages, files beside the export, and the browser's own text."""
import copy,json,subprocess,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import caption_tracks as ct
import studio_features as sf


def refuses(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError(f'expected a refusal: {args}')


names={'WAV_EXPORT':'wav','audio_stems':SimpleNamespace(PRESET='stems'),'flac_export':SimpleNamespace(PRESET='flac')}
registry=sf.Registry(sf.App(names));ct.register(registry)

STYLE={'name':'본문','fontFamily':'Arial','fontSize':64,'color':'#ffff00','opacity':1,'rotation':0,'lineSpacing':0,'x':.5,'y':.92,'textAlign':'center',
    'ass':{'Alignment':'2','MarginL':'0','MarginR':'0','MarginV':'50','Bold':'-1','OutlineColour':'&H00101010','Fontname':'나눔고딕'}}
def cue(track,index,start,length,text,**patch):
    return {'id':f'{track}{index}','trackId':track,'kind':'text','start':start/30,'duration':length/30,'text':text,'x':.5,'y':.83,'endX':None,'endY':None,'scale':1,
        'rotation':0,'opacity':1,'fontFamily':'Arial','fontSize':56,'color':'#ffffff','lineSpacing':8,'textAlign':'center','fadeIn':0,'fadeOut':0,**patch}
def track(name,muted,**caption):return {'id':name,'name':'자막 '+name,'type':'visual','role':'caption','muted':muted,'caption':caption}
PROJECT={'version':1,'id':'demo','name':'영상','width':1920,'height':1080,'fps':30,'assets':[],'markers':[],'exportRange':{},'captionStyles':[STYLE],
    'tracks':[{'id':'v','name':'영상','type':'visual','muted':False},track('ko',True,language='ko',style='본문',output='both',format='ass'),
        track('en',False,language='en',output='file',format='vtt'),track('ja',False,language='ja',output='off'),track('fr',False,language='fr')],
    'clips':[cue('ko',1,30,60,'안녕하세요\n여러분 👋',**{key:STYLE[key] for key in ('fontSize','color','lineSpacing')},y=.891667),
        cue('ko',2,60,45,'{겹침} \\N',captionLayer=3,x=.2,y=.3,rotation=12.5,fadeIn=.2,endX=.7),cue('en',1,30,60,'Hello & <welcome>'),cue('en',2,200,30,'Bye',textAlign='left',y=.1),
        cue('ja',1,30,60,'こんにちは'),cue('fr',1,30,60,'Bonjour')]}

# Fields: accepted values are kept exactly and stay the same the second time; anything malformed is refused.
def fields(project):
    bare=copy.deepcopy(project);bare.pop('captionStyles',None)
    for row in bare['tracks']:row.pop('caption',None)
    for clip in bare['clips']:clip.pop('captionStyle',None);clip.pop('captionLayer',None)
    return registry.normalize(project,bare)
once=fields(PROJECT);assert once==PROJECT and fields(once)==once
assert ct.normalize_track({'language':'KO_kr','output':'view','format':'srt','style':''},{'role':'caption'})=={'language':'ko-KR'}
assert ct.normalize_track({'language':'ko'},{'type':'visual'}) is None and ct.normalize_layer(0,{}) is None
for value,want in (('zh-hant-tw','zh-Hant-TW'),('es-419','es-419'),('x',None),('ko;rm',None),('../ko',None),(3,None),('a'*40,None)):assert ct.language_tag(value)==want
for bad in ([],{'language':'ko','extra':1},{'language':'../x'},{},{'language':'ko','output':'all'},{'language':'ko','format':'txt'},{'language':'ko','style':'a,b'},{'language':'ko','style':['x']}):
    refuses(ct.normalize_track,bad,{'role':'caption'})
for patch in ({'fontSize':12},{'fontSize':64.5},{'fontSize':True},{'color':'red'},{'x':float('nan')},{'opacity':2},{'textAlign':'justify'},{'fontFamily':'../a.ttf'},{'name':''},{'name':' a'},{'name':'a\nb'},
        {'ass':{'Bold':'1,0'}},{'ass':{'Alignment':'0'}},{'ass':{'Other':'1'}},{'ass':{'OutlineColour':'&H0\n'}},{'more':1}):refuses(ct.normalize_styles,[{**STYLE,**patch}])
refuses(ct.normalize_styles,[STYLE,STYLE]);refuses(ct.normalize_styles,[{**STYLE,'name':str(n)} for n in range(33)]);refuses(ct.normalize_styles,{})
for bad in (-1,10000,1.0,True,'1'):refuses(ct.normalize_layer,bad,{})

# The picture: burned-in languages are drawn even when hidden, the others are not, and the saved project is untouched.
before=json.dumps(PROJECT);prepared=registry.prepare_render(PROJECT)
assert {row['id']:row['muted'] for row in prepared['tracks']}=={'v':False,'ko':False,'en':True,'ja':True,'fr':False} and json.dumps(PROJECT)==before
assert registry.prepare_render(prepared)==prepared

# The files: only the chosen languages, in the chosen format, from the whole programme or from the export range.
files=registry.companion_files(PROJECT,export_format='mp4',region=None)
assert [ending for ending,_ in files]==['.en.vtt','.ko.ass'] and '00:00:01.000 --> 00:00:03.000\nHello &amp; &lt;welcome&gt;' in files[0][1]
ranged=dict(registry.companion_files(PROJECT,export_format='mp4',region=(45,75)))
assert '00:00:00.000 --> 00:00:01.000\nHello' in ranged['.en.vtt'] and 'Bye' not in ranged['.en.vtt']
assert registry.companion_files(PROJECT,export_format='mp4',region=(500,600))==[] and registry.companion_files(PROJECT,export_format='wav',region=None)==[]
same=copy.deepcopy(PROJECT);same['tracks'][3]['caption']={'language':'en','output':'file','format':'vtt'}
assert [ending for ending,_ in ct.sidecars(same)]==['.en.vtt','.en.2.vtt','.ko.ass']

with tempfile.TemporaryDirectory() as folder:
    output=Path(folder)/'영상 · 1.5배 · 20260101.mp4';output.write_bytes(b'')
    saved=registry.publish_companions(output,files)['companions']
    assert [row['filename'] for row in saved]==['영상 · 1.5배 · 20260101.en.vtt','영상 · 1.5배 · 20260101.ko.ass'] and all(row['url'].startswith('/exports/%') for row in saved)
    assert (Path(folder)/saved[1]['filename']).read_bytes().decode('utf-8')==files[1][1] and len(list(Path(folder).iterdir()))==3
    # When one file cannot be written the export stays complete and nothing half-written is left.
    blocked=Path(folder)/'b.mp4';(Path(folder)/'b.ko.ass').mkdir()
    try:result=registry.publish_companions(blocked,files)
    except OSError:raise AssertionError('a caption file must not fail the export') from None
    assert set(result)=={'companionError'} and sorted(path.name for path in Path(folder).iterdir() if path.name.startswith('b.'))==['b.ko.ass']
    assert registry.publish_companions(output,[])=={}

# The browser writes the same text for a download as the server does beside an export.
SCRIPT='''
const [root]=process.argv.slice(1),C=require(root+'/static/caption-formats.js'),L=require(root+'/static/caption-languages.js'),p=JSON.parse(require('fs').readFileSync(0,'utf8'));
const out={muted:L.exportProject(p).tracks.map(t=>t.muted),names:C.fileNames('',L.exportPlan(p).reverse().filter(row=>row.file)),texts:{}};
for(const range of [null,{in:45,out:75}])for(const t of L.tracksOf(p))for(const f of L.FORMATS)out.texts[[t.id,f,range?'range':'all']]=C.encode(p,t.id,f,range);
process.stdout.write(JSON.stringify(out));
'''
done=subprocess.run(['node','-e',SCRIPT,ROOT.as_posix()],input=json.dumps(PROJECT).encode('utf-8'),capture_output=True,timeout=20)
assert done.returncode==0,done.stderr.decode('utf-8','replace')
browser=json.loads(done.stdout)
assert browser['muted']==[row['muted'] for row in prepared['tracks']] and browser['names']==[ending for ending,_ in files]
for key,text in browser['texts'].items():
    name,form,part=key.split(',')
    assert text==ct.encode(PROJECT,next(row for row in PROJECT['tracks'] if row['id']==name),form,None if part=='all' else (45,75)),key
print('PASS caption tracks: fields, burned-in languages, files beside the export, same text as the browser')
