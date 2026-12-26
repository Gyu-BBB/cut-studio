"""Fixed synthetic MCP reference adapter data-only witness (opt-in).

Trusted, byte-pinned source and one exact checked-in synthetic fixture only;
no caller file names/values, project data, browser/Adobe/SDK/media, or effect
execution. This is not an OS sandbox or real browser DOM verification.
"""
from __future__ import annotations

import ast
import base64
import binascii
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
MODE='CUT_STUDIO_QA_PRFPSET_MCP_REFERENCE_DATA'
APPROVE='--approve-fixed-prfpset-mcp-reference-data'
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
EXE=PREFIX/'bin/python3.13'
NODE_EXE=Path('/opt/homebrew/Cellar/node/23.11.0/bin/node')
NODE_PIN='01ca46d5dbf4e6fd39e2cca6154b24e867fae029512b125b1b108ecfbcc1b462'
PINS={'mcp_approved_premiere_preset.py':'eea29cf13f27368a36ec9bee4303b31f2543c823655ed2596fbc4040f7a64ca0',
      'native/premiere-preset-diagnostic.cjs':'0b9cdf6a638a32e2c52babf86571baaf9535d6533a786844c4a7058b2d65d3c2',
      'static/premiere-preset-inspect.js':'42fdade41adcbf1d4a6efdb7a8866e33289d905e6cde84a2983fec5976cae4a8',
      'qa/premiere_preset_diagnostic_synthetic.prfpset':'da56ce98101b806c57eb14dde8f85425c7d92bcc38ba9b8433488d7960434255'}
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
CAP=512*1024
OUT_CAP=2048
ERROR='FIXED_PRFPSET_MCP_REFERENCE_DATA_REFUSED'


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
    for directory in (ROOT,ROOT/'native',ROOT/'static',ROOT/'qa'):
        st=directory.lstat();need(directory==directory.resolve(strict=True) and stat.S_ISDIR(st.st_mode)
                                  and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    return {name:read_bound(ROOT/name,pin,CAP,keep=True) for name,pin in PINS.items()}


# Select only the exact pinned product's pure pair decoder/result validator
# and their constants, without importing MCP SDK or native store modules.
# This is trusted fixed source (not an arbitrary-execution interface).
FUNCTIONS={'_tree','_unique','_reference_pair','_reference_result'}
CONSTANTS={'REFERENCE_SCHEMA','MAX_REFERENCE_XML','MAX_REFERENCE_PAIR','_REFERENCE_COVERAGE','_REFERENCE_FLAGS'}


def projected(source):
    need(type(source) is bytes and digest(source)==PINS['mcp_approved_premiere_preset.py'])
    nodes=[];functions=set();constants=set()
    for node in ast.parse(source).body:
        if isinstance(node,ast.FunctionDef) and node.name in FUNCTIONS:
            need(node.name not in functions);functions.add(node.name);nodes.append(node)
        elif isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) and node.targets[0].id in CONSTANTS:
            name=node.targets[0].id;need(name not in constants);constants.add(name);nodes.append(node)
    need(functions==FUNCTIONS and constants==CONSTANTS)
    env={'base64':base64,'binascii':binascii,'json':json,'re':re,'minidom':minidom,'Node':Node}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'<exact-product-data-projection>','exec'),env)
    need(env['MAX_REFERENCE_XML']==16*1024 and env['MAX_REFERENCE_PAIR']==48*1024)
    return env


def change(raw,old,new):
    need(raw.count(old)==1)
    return raw.replace(old,new,1)


def fixture_pairs(raw):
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
    return ((raw,raw),(raw,private),(clean,renamed),(before,after),(raw,timing),(clean,unknown),(clean,malformed))


def pair(before,after):
    return json.dumps({'schema':'cut-studio-premiere-preset-reference-v1','beforeBase64':base64.b64encode(before).decode('ascii'),
                       'afterBase64':base64.b64encode(after).decode('ascii')},separators=(',',':')).encode('ascii')


def declared_results():
    empty={'unrepresentedNodes':0,'unrepresentedFields':0,'unsupportedKinds':0,'opaqueEffects':0}
    opaque={**empty,'unrepresentedNodes':3,'opaqueEffects':1}
    unknown={**empty,'unrepresentedNodes':1}
    def row(status,difference,a,b):
        return {'kind':'approved_premiere_preset_reference','status':status,'differenceCount':difference,
                'beforeCoverage':a,'afterCoverage':b,'unrepresentedContent':any(a.values()) or any(b.values()),
                'recordedFieldsOnly':True,'wholePresetEquivalenceVerified':False,'rawUnitsUnverified':True,
                'applied':False,'valuesReturned':False,'pathsReturned':False,'actualHostVerified':False}
    return (row('inconclusive',0,opaque,opaque),row('inconclusive',0,opaque,opaque),row('recorded-match',0,empty,empty),
            row('recorded-different',1,opaque,opaque),row('recorded-different',2,opaque,opaque),row('inconclusive',0,empty,unknown))


def preflight(product,fixture):
    project=projected(product);decode=project['_reference_pair'];valid=[]
    for before,after in fixture_pairs(fixture):
        value=decode(pair(before,after));raw=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf8')
        need(0<len(raw)<=CAP);valid.append(raw)
    # The declaration/refusal contract is exercised before any child exists.
    invalid=(pair(fixture,change(fixture,b'<PremiereData',b'<!DOCTYPE PremiereData><PremiereData')),
             pair(change(fixture,b'<PremiereData',b'<?preview injected?><PremiereData'),fixture),b'{}',
             b'{"schema":"x","schema":"y"}')
    for raw in invalid:
        try:decode(raw)
        except (ValueError,ExpatError):pass
        else:need(False)
    return valid,project['_reference_result']


def child(adapter,source):
    need(type(adapter) is bytes and digest(adapter)==PINS['native/premiere-preset-diagnostic.cjs'])
    need(type(source) is bytes and digest(source)==PINS['static/premiere-preset-inspect.js'])
    # Exact one known app-owned static require is replaced with the same
    # byte-pinned source in memory. The product stdin parser, comparison and
    # redaction logic are unchanged. No arbitrary file loading or JS input.
    check=b"'use strict';\n"
    need(adapter.startswith(check));adapter=change(adapter,check,check+b"if(!(process.platform==='darwin'&&process.arch==='arm64'&&process.version==='v23.11.0'&&process.execPath==='/opt/homebrew/Cellar/node/23.11.0/bin/node'&&!process.env.NODE_OPTIONS&&!process.env.NODE_PATH))process.exit(1);\n")
    adapter=change(adapter,b"require('../static/premiere-preset-inspect.js');",source+b'\n')
    return adapter.decode('utf8')


def verify(results,validate):
    need(len(results)==7)
    for result,expected in zip(results[:6],declared_results(),strict=True):
        need(type(result.returncode) is int and result.returncode==0 and result.stderr==b'' and 0<len(result.stdout)<=OUT_CAP)
        need(all(s not in result.stdout for s in (b'PRIVATE_OPAQUE',b'PRIVATE_CHANGED',b'IGNORED_LABEL',b'PRIVATE_UNREPRESENTED',b'Rotation',b'0.123456789012345679',b'differences')))
        need(validate(result.stdout)==expected)
    bad=results[6];need(type(bad.returncode) is int and bad.returncode==1 and bad.stderr==b'' and bad.stdout==b'')
    return {'status':'accepted','syntheticXmlBytePairInputs':True,'productPairAndResultProjectionVerified':True,
            'fixedNativeAdapterComparisonRedactionVerified':True,'validAggregates':6,'malformedGraphRefused':1,
            'invalidPairOrDeclarationRefusedBeforeWorker':4,'opaqueAndUnknownInconclusive':True,'valuesReturned':False,
            'pathsReturned':False,'wholePresetEquivalenceVerified':False,'rawUnitsUnverified':True,'applied':False,
            'stagedStoreVerified':False,'browserVerified':False,'hostVerified':False,'sdkVerified':False,
            'mcpVerified':False,'osContainmentVerified':False}


def execute():
    boundary();observed=sources();_,node_identity=read_bound(NODE_EXE,NODE_PIN,64*1024**2,keep=False)
    program=child(observed['native/premiere-preset-diagnostic.cjs'][0],observed['static/premiere-preset-inspect.js'][0])
    inputs,validate=preflight(observed['mcp_approved_premiere_preset.py'][0],observed['qa/premiere_preset_diagnostic_synthetic.prfpset'][0])
    results=[]
    for payload in inputs:
        # The argument contract matches the adapter's explicit --reference
        # branch. Node -e has no script argv, so provide one fixed placeholder.
        results.append(subprocess.run([str(NODE_EXE),'-e',program,'--','fixed-adapter','--reference'],input=payload,
             capture_output=True,timeout=3,check=False,cwd=ROOT,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'},close_fds=True))
    proof=verify(results,validate)
    need(sources()==observed and read_bound(NODE_EXE,NODE_PIN,64*1024**2,keep=False)[1]==node_identity)
    return proof


if __name__=='__main__':
    try:
        need(sys.argv[1:]==[APPROVE]);print(json.dumps(execute(),sort_keys=True))
    except (ValueError,TypeError,KeyError,AttributeError,AssertionError,OSError,UnicodeError,ExpatError,RecursionError,subprocess.SubprocessError):
        print(json.dumps({'status':'blocked','reason':ERROR},sort_keys=True));raise SystemExit(1) from None
