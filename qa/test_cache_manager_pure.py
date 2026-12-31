"""Cache kinds, dry run, selective deletion and limits on a throwaway data folder. No media, no server."""
import hashlib,os,sys,tempfile,threading,time
from collections import OrderedDict,deque
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cache_manager as cm

HEX32,HEX40,HEX64='a'*32,'b'*40,'c'*64
with tempfile.TemporaryDirectory() as temp:
    data=Path(temp)
    app=SimpleNamespace(DATA=data,MEDIA=data/'media',PROJECTS=data/'projects',RECOVERY=data/'recovery',EXPORTS=data/'exports',LOCK=threading.RLock(),
        PROXY_TASKS=OrderedDict(),PROXY_PENDING=deque(),PROXY_FAILURES=OrderedDict(),PROXY_QUEUE_LIMIT=8,
        audio_wave=SimpleNamespace(_LOCK=threading.Lock(),_CACHE=OrderedDict({'x':{'peaks':[1,2,3]}})),
        cleanid=lambda v:isinstance(v,str) and v.isalnum())
    import json
    app.load=lambda path:json.loads(path.read_text(encoding='utf-8'))
    app.write_json=lambda path,value:path.write_text(json.dumps(value),encoding='utf-8')
    def put(name,size):
        path=data/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(name.encode().ljust(size,b'.')[:size]);return path
    # Files that must survive everything, including names made to look like caches.
    safe=[put(n,s) for n,s in (('media/clip.mp4',900),('media/clip.json',50),('media/clip-preview.png',70),('media/clip-preview.mp4',80),
        ('media/odd.proxy.mp4.mov',40),('media/x.proxy.mp4.json',41),('projects/film.cutstudio.json',300),('recovery/'+HEX32+'-film.json',60),
        ('exports/film.mp4',500),('luts/look.cube',30),('preview-cache/readme.txt',10),('preview-cache/'+HEX40+'.mov',11),
        ('media/.hardware-proxy-v1/clip.short.mp4',12),('thumbs/notes.txt',13),('mythumbnailsource/a.jpg',14),('hdr10-originals/a.mp4',15))]
    folder=data/'media'/'dir.proxy.mp4';folder.mkdir()
    before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in safe}
    put('media/clip.proxy.mp4',200);put('media/two.proxy.mp4',150);put(f'media/.hardware-proxy-v1/clip.{HEX64}.mp4',100);put(f'media/.hardware-proxy-v1/clip.{HEX64}.json',5)
    put(f'preview-cache/{HEX40}.mp4',400);put(f'preview-cache/{HEX40}.json',20);put('preview-cache/'+'d'*40+'.mp4',300);put('preview-cache/'+'d'*40+'.json',20)
    put('clip-thumbnails-v1/clip.0001.jpg',20);put('media_thumbnails/clip/0002.webp',5);fresh=put(f'media/.clip.{HEX32}.mp4',33);old=put(f'media/.two.{HEX32}.mp4',34);os.utime(old,(1,1))

    # Usage equals an independent count.
    assert cm.usage(app,'proxies')==(3,455) and cm.usage(app,'previews')==(2,740) and cm.usage(app,'thumbnails')==(2,25)
    assert cm.usage(app,'waveforms')[0]==1 and cm.usage(app,'temporary')==(1,34)
    totals=cm.protected(app)
    assert totals['originals']=={'count':2,'bytes':940}
    assert totals['projects']=={'count':1,'bytes':300} and totals['exports']=={'count':1,'bytes':500} and totals['importPreviews']=={'count':2,'bytes':150}

    # A plan deletes nothing; the approved plan deletes exactly its list, once.
    plan=cm.plan(app,'proxies',['two']);assert plan['count']==1 and plan['bytes']==150 and (data/'media/two.proxy.mp4').is_file()
    assert cm.execute(app,plan['digest'])=={'kind':'proxies','deleted':1,'bytes':150,'kept':[]} and not (data/'media/two.proxy.mp4').exists()
    for bad in (plan['digest'],None,'x',['x']):
        try:cm.execute(app,bad)
        except ValueError:pass
        else:raise AssertionError(bad)
    # A file that changed after the list, or that is being made, stays.
    plan=cm.plan(app,'proxies');changed=data/'media/clip.proxy.mp4';changed.write_bytes(b'new'*90)
    result=cm.execute(app,plan['digest']);assert changed.is_file() and result['deleted']==1 and result['kept'][0]['reason']==cm.CHANGED
    app.PROXY_TASKS['clip']={'assetId':'clip','state':'rendering'}
    assert cm.execute(app,cm.plan(app,'proxies')['digest'])['kept'][0]['reason']==cm.IN_USE and changed.is_file()
    app.PROXY_TASKS.clear()
    for kind,ids in (('originals',None),('projects',None),('proxies',['../clip']),('proxies','clip'),(['proxies'],None)):
        try:cm.plan(app,kind,ids)
        except (ValueError,TypeError):pass
        else:raise AssertionError(kind)

    # The limit removes the least recently used preview and never a kept one.
    settings=cm.settings(app);assert settings['limits']['previews']==5*cm.GIB
    first,second=data/f'preview-cache/{HEX40}.mp4',data/('preview-cache/'+'d'*40+'.mp4')
    for path,when in ((first,100),(first.with_suffix('.json'),100),(second,200),(second.with_suffix('.json'),200)):os.utime(path,(when,when))
    settings['limits']['previews']=500;app.write_json(cm.settings_path(app),settings)
    assert cm.enforce(app,'previews',keep={HEX40})['deleted']==1 and first.is_file() and not second.exists()
    assert cm.enforce(app,'previews')['deleted']==0
    settings['limits']['previews']=100;app.write_json(cm.settings_path(app),settings)
    kept=cm.enforce(app,'previews',keep={HEX40});assert kept['deleted']==0 and kept['over']==320 and first.is_file()
    assert cm.enforce(app,'previews')['deleted']==1 and not first.exists() and not first.with_suffix('.json').exists()
    for wrong in ({**settings,'extra':1},{'limits':settings['limits'],'policy':{**settings['policy'],'side':7}},{'limits':{**settings['limits'],'proxies':True},'policy':settings['policy']}):
        try:cm.checked_settings(wrong)
        except ValueError:pass
        else:raise AssertionError(wrong)

    for kind in cm.KINDS:cm.execute(app,cm.plan(app,kind)['digest'])
    assert all(cm.usage(app,kind)==(0,0) for kind in cm.KINDS) and fresh.is_file() and folder.is_dir()
    assert {p:hashlib.sha256(p.read_bytes()).hexdigest() for p in safe}==before

    # Queue: a waiting job leaves at once.
    app.PROXY_TASKS['two']={'assetId':'two','state':'queued'};app.PROXY_PENDING.append(app.PROXY_TASKS['two'])
    assert cm.cancel_proxy(app,'two')['state']=='cancelled' and not app.PROXY_TASKS and not app.PROXY_PENDING
    assert cm.cancel_proxy(app,'two')['state']=='absent'

    # A running job is left alone.
    app.PROXY_TASKS['clip']={'assetId':'clip','state':'running'}
    assert cm.cancel_proxy(app,'clip')['state']=='running' and 'clip' in app.PROXY_TASKS
print('PASS cache manager')
