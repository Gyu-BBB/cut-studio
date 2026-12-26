"""Fixed synthetic AAF loss-prevention graph / relink planner witness.

Not an AAF serialization, parser-worker, pyaaf2, actual registration,
media, host, browser, MCP or native sandbox proof. No actual AAF bytes.
Reads only exact pinned trusted source bodies and trusted stdlib, then
uses in-memory product modules and independently specified fake graphs.
Separate operator authorization required.
"""
from __future__ import annotations
import argparse
import hashlib
import importlib.util
import importlib.machinery
import json
import os
from pathlib import Path
import re
import stat
import sys
import types

MODE='CUT_STUDIO_QA_AAF_SLOT_GRAPH_DATA'
APPROVE='--approve-fixed-aaf-slot-graph-data'
FIXED_ROOT=Path('/private/tmp/cut-hidden-ffmpeg-integrated-195')
SOURCE=Path(__file__).resolve().parents[1]
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
MAC_CF_ENV='__CF_USER_TEXT_ENCODING'
ERROR='FIXED_AAF_SLOT_GRAPH_DATA_REFUSED'
PINS={
    'aaf_inspect.py':'383e3b118786e37a619bcdcc10397f3c6550884b6fae236465fa0e2aa27b82f1',
    'aaf_stereo.py':'d69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1',
    'aaf_export.py':'e4047d8acb79bc08965dbcaf7988a2395a1740378cf8e0f6ca2f8fe38577a845',
    'aaf_relink.py':'c111653e6bd458637885a5c85346b3d09348c4f099d48c4fac555045d38922ef',
    'aaf_gain.py':'005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3',
    'qa/test_aaf_slot_state_loss.py':'36d0105c0d8a59b2da3c1ee4c3724375bdc80b6f4196d8d91df8afcb8856caf2',
    'qa/test_aaf_paired_descriptor_loss.py':'f82f29fa05ef0872f7d646e6809dcfe452b5d920c4ef440627b0b94d1841cd54',
}
MODULES=(('aaf_gain','aaf_gain.py'),('aaf_stereo','aaf_stereo.py'),
         ('aaf_inspect','aaf_inspect.py'),('aaf_export','aaf_export.py'),
         ('aaf_relink','aaf_relink.py'),
         ('qa.test_aaf_slot_state_loss','qa/test_aaf_slot_state_loss.py'),
         ('qa.test_aaf_paired_descriptor_loss','qa/test_aaf_paired_descriptor_loss.py'))


def need(ok):
    if not ok:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def stamp(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def startup_environment(environ,uid):
    actual=dict(environ)
    if MAC_CF_ENV in actual:
        value=actual.pop(MAC_CF_ENV)
        match=re.fullmatch(r'0x([0-9A-Fa-f]{1,8}):0x[0-9A-Fa-f]{1,8}:0x[0-9A-Fa-f]{1,8}',value) if type(value) is str else None
        need(match is not None and int(match[1],16)==uid)
    need(actual==ENV)
    return actual


def boundary():
    f=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython' and f.isolated and f.no_site and f.no_user_site
         and f.dont_write_bytecode and f.ignore_environment and f.safe_path and not f.optimize
         and Path(sys.executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and Path(sys._base_executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and all(Path(x)==PREFIX for x in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')]
         and SOURCE==FIXED_ROOT
         and Path.cwd()==SOURCE and 'site' not in sys.modules)
    expect=startup_environment(os.environ,os.geteuid())
    os.environ.pop(MAC_CF_ENV,None)
    need(dict(os.environ)==expect)


def read_bound(path,cap,*,private):
    # No path aliases, no symlinks, no hardlinks, owner and exact stable file
    # identity. All opens are read-only; callers enumerate finite names.
    need(path.is_absolute() and path==path.resolve(strict=True))
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
             and (stat.S_IMODE(before.st_mode)==0o600 if private else not before.st_mode&0o022)
             and 0<before.st_size<=cap and stamp(before)==stamp(path.lstat()))
        chunks=[];remaining=before.st_size
        while remaining:
            chunk=os.read(fd,min(131072,remaining))
            need(bool(chunk))
            chunks.append(chunk);remaining-=len(chunk)
        need(os.read(fd,1)==b'' and stamp(before)==stamp(os.fstat(fd))==stamp(path.lstat()))
        return b''.join(chunks),stamp(before)
    finally:
        os.close(fd)


class AuditBoundary:
    """Read-only trusted-code assertions, not native syscall containment."""
    PROCESS={'os.exec','os.system','os.fork','os.forkpty','os.posix_spawn','os.spawn','pty.spawn'}
    DENY={'os.chdir','os.chroot','os.symlink','os.chmod','os.chown','os.chflags','os.remove','os.rmdir',
          'os.mkdir','os.rename','os.link','os.truncate','os.utime','os.setxattr','os.removexattr',
          'os.getxattr','os.listxattr','os.mknod','os.mkfifo','os.walk','os.fwalk','glob.glob','glob.glob/2',
          'os.kill','os.killpg','os.putenv','os.unsetenv','os.setuid','os.setgid','os.setreuid','os.setregid','os.setgroups'}
    def __init__(self,source,prefix,allowed):
        self.source=source;self.prefix=prefix;self.allowed=frozenset(allowed)
        self.denied=[]
    def deny(self,event):
        self.denied.append(event);raise RuntimeError(ERROR)
    def path(self,value,event):
        if not isinstance(value,(str,bytes,Path)):self.deny(event)
        p=Path(os.fsdecode(value))
        if not p.is_absolute() or p!=p.resolve(strict=False):self.deny(event)
        return p
    def stdlib(self,p):
        return p.is_relative_to(self.prefix/'lib/python3.13') and not any(x in p.parts for x in ('site-packages','dist-packages'))
    def readable(self,p):
        if p in self.allowed:return True
        if self.stdlib(p) or p==self.prefix/'lib/python313.zip':return True
        return False
    def audit(self,event,args):
        if event.startswith(('socket.','subprocess.','ctypes.','shutil.')) or event in self.PROCESS|self.DENY:
            self.deny(event)
        if event=='import' and type(args[0]) is str and (args[0]=='aaf2' or args[0].startswith('aaf2.')):
            self.deny(event)
        if event=='open':
            name,_,flags=args
            if type(flags) is not int or isinstance(name,int):self.deny(event)
            if flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):self.deny(event)
            if not self.readable(self.path(name,event)):self.deny(event)
        elif event in ('os.listdir','os.scandir'):
            p=self.path(args[0],event)
            if not self.stdlib(p):self.deny(event)



def pinned_bodies(root):
    need(type(root) is type(FIXED_ROOT) and root==FIXED_ROOT and SOURCE==FIXED_ROOT)
    dirs={}
    for path in (root,root/'qa'):
        need(path==path.resolve(strict=True))
        st=path.lstat()
        need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
        dirs[path]=stamp(st)
    bodies={};identities={}
    for name,pin in PINS.items():
        body,identity=read_bound(root/name,128*1024,private=False)
        need(sha(body)==pin and identity[0]==dirs[root][0])
        bodies[name]=body;identities[name]=identity
    need(sum(map(len,bodies.values()))<=512*1024)
    need(all(stamp(p.lstat())==s for p,s in dirs.items()))
    need(all(stamp((root/n).lstat())==s for n,s in identities.items()))
    return bodies,(dirs,identities)


def load_pinned(bodies):
    # Exact preverified byte loader. Do not add the source tree (or package
    # directories) to the Python import search path. The product's explicit
    # sibling spec calls are satisfied by the same verified bodies only.
    need(set(bodies)==set(PINS) and all(sha(v)==PINS[k] for k,v in bodies.items()))
    need(not any(k=='aaf2' or k.startswith('aaf2.') for k in sys.modules))
    need(not any(n in sys.modules for n,_ in MODULES) and 'qa' not in sys.modules)
    prior=importlib.util.spec_from_file_location
    class PinnedSibling:
        def __init__(self,body,path):self.body,self.path=body,path
        def create_module(self,spec):return None
        def exec_module(self,module):
            exec(compile(self.body,str(self.path),'exec',dont_inherit=True),module.__dict__)
    def sibling_spec(name,location,*args,**kwargs):
        need(not args and not kwargs and name in ('cut_studio_aaf_gain','cut_studio_aaf_stereo'))
        key=name.removeprefix('cut_studio_')+'.py';path=SOURCE/key
        need(Path(location)==path)
        spec=importlib.machinery.ModuleSpec(name,PinnedSibling(bodies[key],path),origin=str(path))
        spec.has_location=True
        return spec
    qa=types.ModuleType('qa');qa.__path__=[];sys.modules['qa']=qa
    loaded={}
    importlib.util.spec_from_file_location=sibling_spec
    try:
        for name,key in MODULES:
            module=types.ModuleType(name);module.__file__=str(SOURCE/key)
            module.__package__=name.rpartition('.')[0]
            sys.modules[name]=module
            exec(compile(bodies[key],module.__file__,'exec',dont_inherit=True),module.__dict__)
            loaded[name]=module
            if name.startswith('qa.'):setattr(qa,name.split('.',1)[1],module)
    finally:
        importlib.util.spec_from_file_location=prior
    return loaded


def expected_lane(clock,total,unit,source_id,span,start):
    return {'editRate':[clock,1],'unit':unit,'sourceTotal':total,
            'sourceId':source_id,'offset':0,'length':span,'sourceStart':start}


def pair_expected(graph,bits):
    return {**expected_lane(48000,48000,1920,graph.uid(101),19200,3840),
            'pairedStereo':True,'sourceBits':bits}


def refuse(call,error):
    try:call()
    except error as exc:
        need(str(exc)=='offline')
    else:raise ValueError(ERROR)


def graph_proof(loaded):
    from unittest.mock import patch
    inspector=loaded['aaf_inspect'];relink=loaded['aaf_relink']
    ordinary=loaded['qa.test_aaf_slot_state_loss'];pair=loaded['qa.test_aaf_paired_descriptor_loss']
    need(ordinary.SYNTHETIC==b'cut-studio/aaf-slot-state-not-a-container/v1')
    need(ordinary.REVISION==sha(ordinary.SYNTHETIC))
    revision=ordinary.REVISION;sentinel=ordinary.SYNTHETIC
    def asset_reader(audio_only,calls):
        def read(key):
            calls.append(('read',key))
            if key=='v' and not audio_only:return {'type':'video','hasAudio':False,
                                        'rgbVideoSource':{'fps':25,'frames':25}},None
            if key=='a':return {'type':'audio','hasAudio':True,'aafMonoSource':True,
                                'aafPcmSource':{'samples':48000}},None
            raise ValueError(ERROR)
        return read
    accepted=0;ordinary_refused=0;selection_refused=0
    for audio_only in (False,True):
        lanes={'audio':expected_lane(48000,48000,1920,ordinary.uid(21),19200,3840)}
        if not audio_only:lanes={'video':expected_lane(25,25,1,ordinary.uid(11),10,2),**lanes}
        report={'mode':'offline-cuts','fps':25,'tracks':lanes,'length':10,'revision':revision,
                **({'audioOnly':True} if audio_only else {})}
        clips=[('audio','a',0,0.4,0.08)]
        if not audio_only:clips.insert(0,('video','v',0,0.4,0.08))
        for empty in (False,True):
            module,locations=ordinary.graph(audio_only)
            if empty:
                for key,obj in locations.items():
                    if key.endswith('descriptor'):obj.props.update(Locator=[],SubDescriptors=[])
            calls=[]
            def validate(doc):
                calls.append(('validate',));return doc
            with patch.object(inspector,'inspect',side_effect=ordinary.graph_adapter(module)):
                need(relink.check(sentinel)==report)
                out=relink.relink(sentinel,'' if audio_only else 'v','a','1280x720',revision,
                                  asset_reader(audio_only,calls),validate)
            need([(c['kind'],c['assetId'],c['start'],c['duration'],c['sourceIn']) for c in out['clips']]==clips)
            need(calls==([('read','a')] if audio_only else [('read','v'),('read','a')])+[('validate',)])
            accepted+=1
        # Fixed, enumerated position lists, separate from parser iteration.
        slots=('audio-record','audio-master','audio-source','timecode')
        descriptors=('audio-descriptor',)
        if not audio_only:
            slots=('video-record','video-master','video-source')+slots
            descriptors=('video-descriptor',)+descriptors
        cases=[(loc,key,value) for loc in slots for key,value in
               (('PhysicalTrackNumber',2),('MarkIn',0),('MarkOut',10),('UserPos',1))]
        cases += [(loc,key,[object()]) for loc in descriptors for key in ('Locator','SubDescriptors')]
        cases += [('composition','Rendering',ordinary.uid(33))]
        for loc,key,value in cases:
            module,locations=ordinary.graph(audio_only);locations[loc].props[key]=value
            calls=[]
            def forbidden(*args,**kwargs):calls.append(True);raise ValueError(ERROR)
            with patch.object(inspector,'inspect',side_effect=ordinary.graph_adapter(module)):
                refuse(lambda:relink.check(sentinel),inspector.InspectorError)
                ordinary_refused+=1
                refuse(lambda:relink.relink(sentinel,'' if audio_only else 'v','a','1280x720',
                      revision,forbidden,forbidden,check_report=forbidden),inspector.InspectorError)
                selection_refused+=1
            need(calls==[] and locations[loc].props[key] is value)
    paired_ok=0;pcm_refused=0;parent_refused=0;link_refused=0;slot_refused=0
    # Explicit authored property list; do not derive the oracle from the
    # implementation's refusal set or infer neutrality from zero / false.
    pcm_values={'ContainerFormat':object(),'CodecDefinition':object(),'Compression':object(),
        'Locked':False,'AudioRefLevel':0,'ElectroSpatial':0,'DialNorm':0,'SequenceOffset':0,
        'ChannelAssignment':object(),'PeakEnvelopeVersion':1,'PeakEnvelopeFormat':1,
        'PointsPerPeakValue':1,'PeakEnvelopeBlockSize':1,'PeakChannels':1,'PeakFrames':1,
        'PeakOfPeaksPosition':0,'PeakEnvelopeTimestamp':object(),'PeakEnvelopeData':object()}
    for bits in (16,24):
        expected=pair_expected(ordinary,bits)
        for empty in (False,True):
            module,records,multi,pcms=pair.stereo_graph(bits)
            if empty:
                for desc in (multi,*pcms):desc.props.update(Locator=[],SubDescriptors=[])
            need(pair.inspect_graph(module,records)==expected);paired_ok+=1
        for key,value in pcm_values.items():
            for sides in ((0,),(1,),(0,1)):
                module,records,multi,pcms=pair.stereo_graph(bits)
                for i in sides:pcms[i].props[key]=value
                refuse(lambda:pair.inspect_graph(module,records),inspector.InspectorError)
                need(all(pcms[i].props[key] is value for i in sides));pcm_refused+=1
        for key,value in (('ContainerFormat',object()),('CodecDefinition',object()),('LinkedSlotID',1)):
            module,records,multi,pcms=pair.stereo_graph(bits);multi.props[key]=value
            refuse(lambda:pair.inspect_graph(module,records),inspector.InspectorError)
            need(multi.props[key] is value);parent_refused+=1
        module,records,multi,pcms=pair.stereo_graph(bits);pcms[1].props['LinkedSlotID']=1
        refuse(lambda:pair.inspect_graph(module,records),inspector.InspectorError);link_refused+=1
        for lane in (0,1):
            for position in ('record','master','source'):
                for key,value in (('PhysicalTrackNumber',2-lane),('MarkIn',0),('MarkOut',1920),('UserPos',1920)):
                    module,records,multi,pcms=pair.stereo_graph(bits)
                    record=records[lane];cut=record.segment.components[0];master=cut.mob.slots[lane]
                    source=master.segment.mob.slots[lane]
                    slot={'record':record,'master':master,'source':source}[position]
                    slot.props[key]=value
                    refuse(lambda:pair.inspect_graph(module,records),inspector.InspectorError)
                    need(slot.props[key] is value);slot_refused+=1
    counts=(accepted,ordinary_refused,selection_refused,paired_ok,pcm_refused,parent_refused,
            link_refused,slot_refused)
    need(counts==(4,52,52,4,108,6,2,48))
    need(not any(k=='aaf2' or k.startswith('aaf2.') for k in sys.modules))
    return {'ordinaryCanonicalProfilesExact':accepted,'ordinaryInspectorRefusals':ordinary_refused,
        'relinkRefusalsBeforeAssetValidatorOrPostCheck':selection_refused,'pairedCanonicalProfilesExact':paired_ok,
        'pairedPcmAuthoredStateRefusals':pcm_refused,'pairedParentDescriptorRefusals':parent_refused,
        'pairedWrongLinkedSlotRefusals':link_refused,'pairedSlotStateRefusals':slot_refused,
        'syntheticGraphAdapterOnly':True,'exactRelinkTimingWithSyntheticMetadata':True,
        'opaqueAuthoredPropertiesRetained':True,'typedAafSerializationVerified':False,
        'actualAafParserWorkerVerified':False,'actualRegistrationVerified':False,
        'actualProjectValidatorVerified':False,'browserVerified':False,'externalHostVerified':False,
        'mcpVerified':False,'osContainmentVerified':False}


def execute():
    boundary()
    bodies,identity=pinned_bodies(SOURCE)
    policy=AuditBoundary(SOURCE,PREFIX,{SOURCE/name for name in PINS})
    sys.addaudithook(policy.audit)
    loaded=load_pinned(bodies)
    proof=graph_proof(loaded)
    after,identity_after=pinned_bodies(SOURCE)
    need(after==bodies and identity_after==identity and not policy.denied)
    return {'status':'accepted','proof':proof,'fixedSourceInventoryUnchanged':True,
            'noProcessSocketOrWriteAttempts':True,'osContainmentVerified':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument(APPROVE,action='store_true')
    args=parser.parse_args()
    try:
        need(args.approve_fixed_aaf_slot_graph_data)
        print(json.dumps(execute(),sort_keys=True))
    except (ValueError,TypeError,KeyError,AttributeError,AssertionError,RuntimeError,ImportError,OSError,UnicodeError,RecursionError):
        print(json.dumps({'status':'blocked','reason':ERROR,'actualAafParserWorkerVerified':False},sort_keys=True))
        raise SystemExit(1) from None


if __name__=='__main__':main()
