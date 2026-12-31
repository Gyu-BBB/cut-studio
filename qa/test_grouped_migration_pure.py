"""Synthetic group review/one-use permit/FD publication; no real filesystem or hosts."""
import copy,hashlib,json,os,stat,types,unittest
from unittest.mock import patch
import clip_groups as groups
import project_migration as m

def fixture():
    def clip(cid,track,start,src):
        return {'id':cid,'trackId':track,'kind':'video','assetId':'media','start':start/30,'duration':10/30,'sourceIn':src/30,'opacity':1}
    return {'version':2,'id':'original','name':'Synthetic','width':1280,'height':720,'fps':30,
        'tracks':[{'id':'v','type':'visual'},{'id':'v2','type':'visual'}],
        'assets':[{'id':'media','type':'video','duration':5,'width':16,'height':16,'hasAudio':False}],
        'clips':[clip('first','v',10,20),clip('second','v2',25,30)],
        'clipGroups':[{'id':'g','members':[
           {'clipId':'first','trackId':'v','kind':'video','assetId':'media','offsetFrames':0,'durationFrames':10,'sourceInFrame':20,'avPeerId':None},
           {'clipId':'second','trackId':'v2','kind':'video','assetId':'media','offsetFrames':15,'durationFrames':10,'sourceInFrame':30,'avPeerId':None}]}]}
def raw(p):return json.dumps(p,separators=(',',':')).encode()
def inspect(_):return {'missing':[],'issues':[]}
def validator(p):
    q=copy.deepcopy(p);groups.raw_scope(q);groups.normalize(q['clipGroups'],q['clips'],q['tracks'],q['fps'],raw_clips=p['clips'])
    groups.authored_safe(p,q);q['markers']=[];q['exportRange']={};return q
def ready_fixture():
    p=fixture();r,ready=m.review(raw(p),inspect,validator,allow_grouped=True);assert r['canCopy'];return p,r,ready

class GroupMigrationTests(unittest.TestCase):
    def test_explicit_review_and_topology(self):
        p=fixture();before=copy.deepcopy(p);source=raw(p)
        r,ready=m.review(source,lambda _:self.fail('v2 default inspected'),lambda _:self.fail('v2 default validated'))
        self.assertFalse(r['canCopy']);self.assertEqual(r['targetVersion'],1);self.assertIsNone(ready)
        r,ready=m.review(source,inspect,validator,allow_grouped=True)
        self.assertTrue(r['canCopy']);self.assertEqual(r['targetVersion'],2);self.assertEqual(r['revision'],hashlib.sha256(source).hexdigest())
        self.assertEqual(ready['clipGroups'],before['clipGroups']);self.assertEqual(ready['clips'],before['clips'])
        self.assertEqual(p,before);self.assertEqual(raw(p),source)
        for change in ('offset','member','unknown','asset','version','foreign'):
            x=copy.deepcopy(p)
            if change=='offset':x['clipGroups'][0]['members'][1]['offsetFrames']=14
            elif change=='member':x['clipGroups'][0]['members'][1]['clipId']='wrong'
            elif change=='unknown':x['legacyUnknown']={'opaque':['text',True]}
            elif change=='asset':x['assets'][0]['legacyAsset']=True
            elif change=='version':x['version']=3
            elif change=='foreign':x['schema']='foreign'
            def loss(parsed):
                q=copy.deepcopy(parsed);q.pop('legacyUnknown',None);q['assets'][0].pop('legacyAsset',None);return q
            rejected,result=m.review(raw(x),inspect,loss,allow_grouped=True)
            self.assertFalse(rejected['canCopy'],change);self.assertIsNone(result)
        v1=copy.deepcopy(p);v1['version']=1;v1.pop('clipGroups')
        for explicit in (False,True):
            r,q=m.review(raw(v1),inspect,lambda value:copy.deepcopy(value),allow_grouped=explicit)
            self.assertTrue(r['canCopy']);self.assertEqual(r['targetVersion'],1);self.assertEqual(q,v1)
        for mutate in (lambda q:q['clipGroups'].clear(),lambda q:q['clipGroups'][0]['members'][1].update(offsetFrames=14)):
            q=copy.deepcopy(p);mutate(q)
            r,v=m.review(source,inspect,lambda _:q,allow_grouped=True);self.assertFalse(r['canCopy']);self.assertIsNone(v)

    def test_grouped_default_fixed_point_and_fail_closed(self):
        p=fixture();p['assets'][0]['opaque']={'text':'synthetic','flag':True}
        defaults={'scale':1,'rotation':0,'volume':1,'brightness':0,'contrast':1,'saturation':1}
        source=raw(p);calls=[]
        def normal(value):
            calls.append(raw(value))
            q=validator(value)
            for clip in q['clips']:
                for name,default in defaults.items():
                    clip[name]=float(clip[name]) if name in clip else default
            return q
        r,stable=m.review(source,inspect,normal,allow_grouped=True)
        self.assertTrue(r['canCopy']);self.assertEqual(len(calls),3)
        self.assertEqual(raw(p),source)
        self.assertEqual(stable['assets'],p['assets']);self.assertEqual(stable['clipGroups'],p['clipGroups'])
        for clip in stable['clips']:
            for name,value in defaults.items():
                self.assertIs(type(clip[name]),float);self.assertEqual(clip[name],value)
        result,payload,token=m.grouped_payload(stable,'a'*32)
        self.assertEqual(groups.revision(normal(result)),token)
        self.assertEqual(m._group_canonical(normal(result)),payload)
        self.assertNotEqual(groups.revision(json.loads(calls[1])),groups.revision(stable))
        # A change to an explicitly authored interior default is not eligible.
        authored=copy.deepcopy(p);authored['clips'][0]['scale']=1
        for drift in ('assetType','unknown','topology','order','authored','third'):
            def shifted(value):
                q=normal(value)
                n=len(calls)
                if drift=='authored' and n==1:q['clips'][0]['scale']=1
                if n==2:
                    if drift=='assetType':q['assets'][0]['duration']=5.0
                    if drift=='unknown':q['clips'][0]['unexpected']=True
                    if drift=='topology':q['clipGroups'][0]['members'][1]['offsetFrames']=14
                    if drift=='order':q['clips'].reverse()
                if drift=='third' and n==3:q['clips'][0]['brightness']=0
                return q
            calls.clear()
            refused,ready=m.review(raw(authored if drift=='authored' else p),inspect,shifted,allow_grouped=True)
            self.assertFalse(refused['canCopy'],drift);self.assertIsNone(ready)
        v1=copy.deepcopy(p);v1['version']=1;v1.pop('clipGroups')
        calls.clear()
        r,ready=m.review(raw(v1),inspect,lambda d:(calls.append(raw(d)),copy.deepcopy(d))[1],allow_grouped=True)
        self.assertTrue(r['canCopy']);self.assertEqual(len(calls),1)

    def test_permit_replay_stale_expiry_capacity_binding(self):
        p,r,ready=ready_fixture();now=[0.0];counter=iter(range(1,500))
        permits=m.GroupMigrationPermits(clock=lambda:now[0],token_factory=lambda:f'{next(counter):032x}')
        root=('root',1,2,3,0o40700)
        with patch.object(m,'group_root_stamp',return_value=root):
            token=permits.issue(r,ready,'root');binding=permits.consume(token,r,ready,'root')
            self.assertEqual(binding,(m.GROUP_MODE,r['revision'],groups.revision(ready),root))
            with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):permits.consume(token,r,ready,'root')
            for change in ('source','graph','root'):
                token=permits.issue(r,ready,'root')
                changed=copy.deepcopy(ready);changed_report=dict(r)
                if change=='source':changed_report['revision']='b'*64
                if change=='graph':changed['name']='changed'
                with patch.object(m,'group_root_stamp',return_value=('changed',1,2,3,0o40700) if change=='root' else root):
                    with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):permits.consume(token,changed_report,changed,'root')
                with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):permits.consume(token,r,ready,'root')
            token=permits.issue(r,ready,'root');now[0]=120
            with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):permits.consume(token,r,ready,'root')
            for _ in range(m.GROUP_PERMIT_CAP):permits.issue(r,ready,'root')
            with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):permits.issue(r,ready,'root')
            now[0]+=m.GROUP_PERMIT_TTL
            self.assertEqual(len(permits.issue(r,ready,'root')),32);self.assertEqual(len(permits.rows),1)

    def test_canonical_payload_identity(self):
        p,r,ready=ready_fixture();baseline=copy.deepcopy(ready);out,data,token=m.grouped_payload(ready,'a'*32)
        self.assertEqual(token,hashlib.sha256(data).hexdigest());self.assertEqual(token,groups.revision(out))
        self.assertEqual(json.loads(data),out);self.assertEqual(out['clipGroups'],ready['clipGroups'])
        self.assertEqual({**out,'id':p['id']},baseline);self.assertEqual(ready,baseline);self.assertIsNot(out['clips'],ready['clips'])

class FakeRoot:
    def __init__(self,owner):self.owner=owner
    def is_absolute(self):return True
    def resolve(self,strict=True):return self
    def lstat(self):return self.owner.root_info
    def __str__(self):return '/private/mock/projects'

class FakeFD:
    def __init__(self,mode='success'):
        self.mode=mode;self.root_info=types.SimpleNamespace(st_dev=1,st_ino=2,st_uid=501,st_mode=stat.S_IFDIR|0o700)
        self.root=FakeRoot(self);self.leaves={'original.cutstudio.json':b'original bytes'};self.data=bytearray();self.cursor=0
        self.linked=False;self.stage=None;self.final=None;self.closed=[];self.opens=[];self.unlinks=[];self.reads=0
        for k in ('O_RDONLY','O_DIRECTORY','O_NOFOLLOW','O_CLOEXEC','O_RDWR','O_CREAT','O_EXCL','SEEK_SET'):setattr(self,k,getattr(os,k))
    def geteuid(self):return 501
    def open(self,name,flags,mode=0o600,*,dir_fd=None):
        self.opens.append((str(name),flags,dir_fd))
        if dir_fd is None:
            assert name is self.root and flags==os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC;return 10
        assert dir_fd==10 and flags==os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC and mode==0o600
        assert name not in self.leaves;self.stage=name;self.leaves[name]=self.data;return 11
    def _info(self):
        links=sum(v is self.data for v in self.leaves.values())
        return types.SimpleNamespace(st_dev=1,st_ino=3,st_uid=501,st_mode=stat.S_IFREG|0o600,st_nlink=links,
            st_size=len(self.data),st_mtime_ns=10+len(self.data),st_ctime_ns=20+links)
    def fstat(self,fd):return self.root_info if fd==10 else self._info()
    def stat(self,name,*,dir_fd,follow_symlinks):
        assert dir_fd==10 and follow_symlinks is False
        if name not in self.leaves:raise FileNotFoundError()
        if self.leaves[name] is self.data:return self._info()
        raise AssertionError('unapproved original read')
    def write(self,fd,data):
        assert fd==11;part=bytes(data[:61]);self.data.extend(part);return len(part)
    def fsync(self,fd):
        assert fd==11
        if self.mode=='fsync':raise OSError()
    def lseek(self,fd,offset,whence):
        assert fd==11 and offset==0 and whence==os.SEEK_SET;self.cursor=0;return 0
    def read(self,fd,n):
        assert fd==11;self.reads+=1;ret=bytes(self.data[self.cursor:self.cursor+n]);self.cursor+=len(ret)
        if ret and (self.mode=='changed-before' and not self.linked or self.mode=='changed-after' and self.linked):return bytes([ret[0]^1])+ret[1:]
        return ret
    def link(self,source,final,*,src_dir_fd,dst_dir_fd,follow_symlinks):
        assert source==self.stage and src_dir_fd==dst_dir_fd==10 and follow_symlinks is False
        if self.mode=='collision':self.leaves[final]=b'existing destination';raise FileExistsError()
        assert final not in self.leaves;self.final=final;self.leaves[final]=self.data;self.linked=True
    def unlink(self,name,*,dir_fd):
        assert dir_fd==10 and name==self.stage;self.unlinks.append(name)
        if self.mode=='cleanup':raise OSError()
        self.leaves.pop(name)
    def close(self,fd):self.closed.append(fd)

class GroupPublicationMock(unittest.TestCase):
    def test_success_and_fail_closed_without_real_files(self):
        _,r,ready=ready_fixture();baseline=copy.deepcopy(ready)
        for mode in ('success','fsync','changed-before','collision','changed-after','cleanup'):
            fake=FakeFD(mode);permits=m.GroupMigrationPermits(clock=lambda:0,token_factory=lambda:'c'*32)
            with patch.object(m,'os',fake),patch.object(m,'Path',lambda _:fake.root),patch.object(m.uuid,'uuid4',side_effect=[types.SimpleNamespace(hex='a'*32),types.SimpleNamespace(hex='b'*32)]):
                approval=permits.issue(r,ready,fake.root);binding=permits.consume(approval,r,ready,fake.root)
                if mode=='success':
                    result=m.make_group_copy(ready,fake.root,binding);payload=bytes(fake.leaves['a'*32+'.cutstudio.json'])
                    self.assertEqual(json.loads(payload),result['project']);self.assertEqual(hashlib.sha256(payload).hexdigest(),result['groupRevision'])
                    self.assertEqual(result['project']['clipGroups'],baseline['clipGroups'])
                else:
                    expected=m.GROUP_COPY_UNCERTAIN if mode in ('changed-after','cleanup') else m.GROUP_COPY_REFUSED
                    with self.assertRaisesRegex(ValueError,expected):m.make_group_copy(ready,fake.root,binding)
                with self.assertRaisesRegex(ValueError,m.GROUP_PERMIT_REFUSED):permits.consume(approval,r,ready,fake.root)
                self.assertEqual(fake.leaves['original.cutstudio.json'],b'original bytes')
                self.assertEqual(fake.closed,[11,10]);self.assertEqual(len(fake.unlinks),1)
                self.assertEqual(fake.linked,mode in ('success','changed-after','cleanup'))
                if mode=='collision':self.assertEqual(fake.leaves['a'*32+'.cutstudio.json'],b'existing destination')
                if mode in ('fsync','changed-before'):self.assertNotIn('a'*32+'.cutstudio.json',fake.leaves)
                if mode!='cleanup':self.assertNotIn(fake.stage,fake.leaves)
                self.assertEqual(ready,baseline)
    def test_changed_binding_before_open(self):
        _,r,ready=ready_fixture();fake=FakeFD()
        with patch.object(m,'os',fake),patch.object(m,'Path',lambda _:fake.root):
            binding=(m.GROUP_MODE,r['revision'],groups.revision(ready),m.group_root_stamp(fake.root))
            x=copy.deepcopy(ready);x['name']='changed'
            with self.assertRaisesRegex(ValueError,m.GROUP_COPY_REFUSED):m.make_group_copy(x,fake.root,binding)
            fake.root_info.st_ino=99
            with self.assertRaisesRegex(ValueError,m.GROUP_COPY_REFUSED):m.make_group_copy(ready,fake.root,binding)
            self.assertEqual(fake.opens,[]);self.assertEqual(fake.leaves,{'original.cutstudio.json':b'original bytes'})
