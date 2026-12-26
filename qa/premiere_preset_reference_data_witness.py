"""Fixed synthetic XML/JS data-only reference comparison witness (opt-in).

Trusted, byte-pinned source and one exact checked-in synthetic fixture only;
no caller file names/values, project data, browser/Adobe/SDK/media, or effect
execution. This is not an OS sandbox or real browser DOM verification.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from xml.dom import minidom, Node
from xml.parsers.expat import ExpatError

ROOT=Path('/private/tmp/cut-hidden-ffmpeg-integrated-195')
MODE='CUT_STUDIO_QA_PRFPSET_REFERENCE_DATA'
APPROVE='--approve-fixed-prfpset-reference-data'
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
EXE=PREFIX/'bin/python3.13'
NODE_EXE=Path('/opt/homebrew/Cellar/node/23.11.0/bin/node')
NODE_PIN='01ca46d5dbf4e6fd39e2cca6154b24e867fae029512b125b1b108ecfbcc1b462'
PINS={'static/premiere-preset-inspect.js':'42fdade41adcbf1d4a6efdb7a8866e33289d905e6cde84a2983fec5976cae4a8',
      'qa/premiere_preset_diagnostic_synthetic.prfpset':'da56ce98101b806c57eb14dde8f85425c7d92bcc38ba9b8433488d7960434255'}
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
CAP=512*1024
OUT_CAP=16384
ERROR='FIXED_PRFPSET_REFERENCE_DATA_REFUSED'
PREFIX_PATH='root/item/0/effect/0'


def need(ok):
    if not ok:raise ValueError(ERROR)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def boundary():
    flags=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython' and flags.isolated and flags.no_site and flags.no_user_site
         and flags.ignore_environment and flags.dont_write_bytecode and flags.safe_path and not flags.optimize
         and Path(sys.executable).resolve(strict=True)==Path(sys._base_executable).resolve(strict=True)==EXE
         and all(Path(x)==PREFIX for x in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')]
         and 'site' not in sys.modules and Path.cwd()==ROOT and ROOT.resolve(strict=True)==ROOT and ROOT.parent==Path('/private/tmp'))
    env=dict(os.environ)
    if '__CF_USER_TEXT_ENCODING' in env:
        value=env.pop('__CF_USER_TEXT_ENCODING')
        m=re.fullmatch(r'0x([0-9A-Fa-f]{1,8}):0x[0-9A-Fa-f]{1,8}:0x[0-9A-Fa-f]{1,8}',value)
        need(m is not None and int(m[1],16)==os.geteuid())
    need(env==ENV)


def stamp(s):return (s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def read_bound(path,pin,cap,*,keep):
    need(path==path.resolve(strict=True))
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        st=os.fstat(fd);identity=stamp(st)
        need(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1
             and not st.st_mode&0o022 and 0<st.st_size<=cap and identity==stamp(path.lstat()))
        left=st.st_size;raw=[];hasher=hashlib.sha256()
        while left:
            b=os.read(fd,min(left,256*1024));need(bool(b));left-=len(b);hasher.update(b)
            if keep:raw.append(b)
        need(os.read(fd,1)==b'' and identity==stamp(os.fstat(fd))==stamp(path.lstat()) and hasher.hexdigest()==pin)
        return b''.join(raw) if keep else None,identity
    finally:os.close(fd)


def sources():
    for directory in (ROOT,ROOT/'static',ROOT/'qa'):
        st=directory.lstat();need(directory==directory.resolve(strict=True) and stat.S_ISDIR(st.st_mode)
                                  and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    return {name:read_bound(ROOT/name,pin,CAP,keep=True) for name,pin in PINS.items()}


def tree(raw):
    # Same native declaration subset; forbids all DTD, entity declarations,
    # comments, CDATA and instructions before running either parser.
    body=raw.decode('utf-8-sig')
    body=re.sub(r'^<\?xml\s+version=["\']1\.0["\']\s+encoding=["\']UTF-8["\']\s*\?>','',body,count=1,flags=re.I)
    if re.search(r'<\?|<!|[\x00-\x08\x0b\x0c\x0e-\x1f]',body):raise ValueError()
    doc=minidom.parseString(body)
    count=0

    def convert(n,depth):
        nonlocal count
        count+=1
        if count>512 or depth>16 or n.attributes.length>8 or n.namespaceURI is not None or n.hasAttribute('xmlns'):
            raise ValueError()
        children=[]
        texts=[]
        for c in n.childNodes:
            if c.nodeType==Node.ELEMENT_NODE:
                child=convert(c,depth+1)
                texts.append(child['text']);children.append(child)
            elif c.nodeType==Node.TEXT_NODE:texts.append(c.data)
            else:raise ValueError()
        return {'tag':n.tagName,'ns':None,'attrs':{a.name:a.value for a in n.attributes.values()},
                'text':''.join(texts),'children':children}

    try:return convert(doc.documentElement,0)
    finally:doc.unlink()


def change(raw,old,new):
    need(raw.count(old)==1)
    return raw.replace(old,new,1)


def fixtures(raw):
    need(type(raw) is bytes and digest(raw)==PINS['qa/premiere_preset_diagnostic_synthetic.prfpset'])
    private=change(raw,b'PRIVATE_OPAQUE',b'PRIVATE_CHANGED')
    clean=change(raw,b'<PremiereFilterPrivateData>PRIVATE_OPAQUE</PremiereFilterPrivateData>',b'')
    clean=change(clean,b'<Unused ObjectID="8"><Label>IGNORED_LABEL</Label></Unused>',b'')
    renamed=re.sub(rb'Object(ID|Ref)="([1-8])"',lambda m:b'Object'+m[1]+b'="'+str(int(m[2])+100).encode()+b'"',clean)
    before=change(raw,b'<CurrentValue>30.</CurrentValue>',b'<CurrentValue>0.123456789012345678</CurrentValue>')
    after=change(before,b'0.123456789012345678</CurrentValue>',b'0.123456789012345679</CurrentValue>')
    timing=change(raw,b'0,0.,5,0,0,1,0,1;',b'0,0.,5,0,0,1,0,2;')
    timing=change(timing,b'<AnchorOutPoint>254016000000</AnchorOutPoint>',b'<AnchorOutPoint>9007199254740993</AnchorOutPoint>')
    unknown=change(clean,b'<Name>Rotation</Name>',b'<Name>Rotation</Name><Unknown>PRIVATE_UNREPRESENTED</Unknown>')
    malformed=change(clean,b'Param Index="0" ObjectRef="7"',b'Param Index="0" ObjectRef="99"')
    values=((raw,raw),(raw,private),(clean,renamed),(before,after),(raw,timing),(clean,unknown),(clean,malformed))
    # Refusal of declarations/unsafe XML must be before creating a worker.
    bad=(change(raw,b'<PremiereData',b'<!DOCTYPE PremiereData><PremiereData'),
         change(raw,b'<PremiereData',b'<?preview injected?><PremiereData'))
    for body in bad:
        try:tree(body)
        except (ValueError,ExpatError):pass
        else:need(False)
    # A malformed but bounded XML graph must be refused by the actual shared JS parser.
    return [[tree(a),tree(b)] for a,b in values]


def expected():
    empty={'unrepresentedNodes':0,'unrepresentedFields':0,'unsupportedKinds':0,'opaqueEffects':0}
    opaque={**empty,'unrepresentedNodes':3,'opaqueEffects':1}
    unknown={**empty,'unrepresentedNodes':1}
    def diff(field,a,b):return {'field':PREFIX_PATH+field,'before':{'present':True,'value':a},'after':{'present':True,'value':b}}
    def result(status,a,b,diffs=()):
        incomplete=any(a.values()) or any(b.values())
        return {'status':status,'differenceCount':len(diffs),'differences':list(diffs),'truncated':False,
                'beforeCoverage':a,'afterCoverage':b,'unrepresentedContent':incomplete,'recordedFieldsOnly':True,
                'wholePresetEquivalenceVerified':False,'rawUnitsUnverified':True,'applied':False}
    return [result('inconclusive',opaque,opaque),result('inconclusive',opaque,opaque),
            result('recorded-match',empty,empty),
            result('recorded-different',opaque,opaque,[diff('/param/0/current','0.123456789012345678','0.123456789012345679')]),
            result('recorded-different',opaque,opaque,[diff('/anchor-out','254016000000','9007199254740993'),
                   diff('/param/0/keys/0',['0','0.','5','0','0','1','0','1'],['0','0.','5','0','0','1','0','2'])]),
            result('inconclusive',empty,unknown),{'refused':True}]


def strict_equal(a,b):
    if type(a) is not type(b):return False
    if type(a) is dict:return set(a)==set(b) and all(strict_equal(a[k],b[k]) for k in a)
    if type(a) is list:return len(a)==len(b) and all(strict_equal(i,j) for i,j in zip(a,b,strict=True))
    return a==b


def child(source):
    need(type(source) is bytes and digest(source)==PINS['static/premiere-preset-inspect.js'])
    # In-memory execution of pinned app-owned static JS; payload sent as data
    # only, no arbitrary eval, imports, file paths or filesystem access.
    return 'globalThis.window={};\n'+source.decode('utf-8')+r'''
const need=x=>{if(!x)throw Error('fixed witness');};
need(process.platform==='darwin'&&process.arch==='arm64'&&process.version==='v23.11.0'&&
     process.execPath==='/opt/homebrew/Cellar/node/23.11.0/bin/node'&&!process.env.NODE_OPTIONS&&!process.env.NODE_PATH);
let size=0,chunks=[];
process.stdin.on('data',b=>{size+=b.length;if(size>524288){process.stdin.destroy();process.exitCode=1;return;}chunks.push(b);});
process.stdin.on('end',()=>{
  try{
    function tree(x){
      let count=0;
      function walk(v,d=0){
        need(++count<=512&&d<=16&&v&&typeof v==='object'&&Array.isArray(v.children));
        const attrs=v.attrs;
        return {tagName:v.tag,namespaceURI:v.ns,attributes:Object.keys(attrs),textContent:v.text,
          children:v.children.map(y=>walk(y,d+1)),hasAttribute:k=>Object.hasOwn(attrs,k),
          getAttribute:k=>Object.hasOwn(attrs,k)?attrs[k]:null};
      }
      return walk(x);
    }
    const pairs=JSON.parse(Buffer.concat(chunks).toString('utf8'));need(Array.isArray(pairs)&&pairs.length===7);
    const api=window.CutStudioPremierePreset,rows=[];
    for(let i=0;i<pairs.length;i++){
      const pair=pairs[i];need(Array.isArray(pair)&&pair.length===2);
      try{rows.push(api.compareTrees(tree(pair[0]),tree(pair[1])));}
      catch(e){need(i===6&&e.message==='INVALID');rows.push({refused:true});}
    }
    process.stdout.write(JSON.stringify(rows));
  }catch{process.exitCode=1;}
});
'''


def unique(pairs):
    rows={}
    for key,value in pairs:
        need(key not in rows);rows[key]=value
    return rows


def verify_result(result):
    need(type(result.returncode) is int and result.returncode==0 and result.stderr==b''
         and type(result.stdout) is bytes and 0<len(result.stdout)<=OUT_CAP)
    need(all(s not in result.stdout for s in (b'PRIVATE_OPAQUE',b'PRIVATE_CHANGED',b'IGNORED_LABEL',b'PRIVATE_UNREPRESENTED')))
    need(strict_equal(json.loads(result.stdout,object_pairs_hook=unique),expected()))
    return {'status':'accepted','syntheticXmlByteInputs':True,'nativeJsComparisonVerified':True,
            'validComparisons':6,'malformedGraphRefused':1,'declarationRefusedBeforeWorker':2,
            'exactNumericAndTimingLexemesVerified':True,'opaqueAndUnknownInconclusive':True,
            'objectIdRebaseRecognizedFieldsExact':True,'wholePresetEquivalenceVerified':False,
            'rawUnitsUnverified':True,'applied':False,'browserVerified':False,'hostVerified':False,
            'mcpVerified':False,'osContainmentVerified':False}


def execute():
    boundary()
    observed=sources();_,node_identity=read_bound(NODE_EXE,NODE_PIN,64*1024**2,keep=False)
    fixture=observed['qa/premiere_preset_diagnostic_synthetic.prfpset'][0]
    payload=json.dumps(fixtures(fixture),ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii');need(0<len(payload)<=CAP)
    result=subprocess.run([str(NODE_EXE),'-e',child(observed['static/premiere-preset-inspect.js'][0])],input=payload,
         capture_output=True,timeout=5,check=False,cwd=ROOT,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'},close_fds=True)
    proof=verify_result(result)
    need(sources()==observed and read_bound(NODE_EXE,NODE_PIN,64*1024**2,keep=False)[1]==node_identity)
    return proof


if __name__=='__main__':
    try:
        need(sys.argv[1:]==[APPROVE]);print(json.dumps(execute(),sort_keys=True))
    except (ValueError,TypeError,KeyError,AttributeError,AssertionError,OSError,UnicodeError,ExpatError,RecursionError,subprocess.SubprocessError):
        print(json.dumps({'status':'blocked','reason':ERROR},sort_keys=True));raise SystemExit(1) from None
