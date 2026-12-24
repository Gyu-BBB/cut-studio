"""Private staging of an exact CPython framework source-layout plan.

Only copies are rewritten and ad-hoc signed. Preserves relative version-root
and embedded-app paths; no installed modification, runtime execution,
installation, publication, Python import or license certification.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import offline_python_framework_plan as framework
import offline_private_relocator as reloc
from offline_runtime_manifest import need, relative, fingerprint, fields
from offline_local_assembler import copy_pinned
from offline_python_home import MAX_BYTES, MAX_FILES

FORMAT='cut-studio.private-cpython-framework-stage-v1'
APP_BUNDLE='Resources/Python.app'
SIGNATURE_DIR=APP_BUNDLE+'/Contents/_CodeSignature'
SIGNATURE_FILE=SIGNATURE_DIR+'/CodeResources'
EXTERNAL_DIR='lib/cut-private-native'
RECEIPT='FRAMEWORK_RELOCATION.json'


def snapshot_tree(root):
    info=root.lstat();need(root==root.resolve(strict=True) and stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid() and stat.S_IMODE(info.st_mode)==0o700,'private canonical framework stage root required')
    dirs=set();files=set()
    def inaccessible(exc):raise exc
    for folder,children,names in os.walk(root,followlinks=False,onerror=inaccessible):
        for name in children+names:
            p=Path(folder)/name;info=p.lstat();rel=relative(p.relative_to(root).as_posix())
            need(info.st_uid==os.geteuid() and not info.st_mode&0o077,'unexpected non-private framework stage member')
            need(not stat.S_ISLNK(info.st_mode) and p==p.resolve(strict=True),'framework stage contains link or escape')
            if name in children:
                need(stat.S_ISDIR(info.st_mode),'special framework stage directory');dirs.add(rel)
            else:need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'linked or special framework stage file');files.add(rel)
            need(len(dirs)+len(files)<MAX_FILES*2,'framework copied inventory cap exceeded')
    return dirs,files


def planned_destinations(plan):
    files={};root=Path(plan['sourceFrameworkVersionRoot']);native={}
    for name,record in plan['selectedFiles'].items():
        relative(name);fields(record,('sourceSha256','kind'))
        need(record['kind'] in ('mach-o','data'),'unknown selected framework file kind')
        files[name]={'source':str(root/name),'sourceSha256':record['sourceSha256'],'kind':record['kind']}
    for path,record in plan['nativeRecords'].items():
        name=relative(record['destination']);need(name not in native,'duplicate native framework target')
        native[name]=record
        if name in files:
            item=files[name]
            need(item['kind']=='mach-o' and item['source']==path and item['sourceSha256']==record['sourceSha256'],'selected native layout/source pin differs')
        else:
            need(name.startswith(EXTERNAL_DIR+'/') and Path(name).parent.as_posix()==EXTERNAL_DIR and
                 name.endswith('.dylib') and not Path(path).is_relative_to(root),'unexpected external native layout target')
            files[name]={'source':path,'sourceSha256':record['sourceSha256'],'kind':'mach-o'}
    need(set(native)=={name for name,item in files.items() if item['kind']=='mach-o'},'incomplete framework native layout')
    need(framework.ROOT_FILES<=set(native),'missing framework root native paths')
    need(set(plan['explicitNativeModules'])<set(native),'missing framework explicit native modules')
    dirs=set(plan['directories']);need(all(relative(name)==name for name in dirs),'invalid selected framework directory path')
    if any(name.startswith(EXTERNAL_DIR+'/') for name in native):dirs.add(EXTERNAL_DIR)
    for name in files:
        need(all(p.as_posix() in dirs for p in Path(name).parents if p!=Path('.')),'framework file has unplanned parent directory')
    need(not ({SIGNATURE_FILE,RECEIPT}&set(files)) and SIGNATURE_DIR not in dirs,'generated signature/receipt conflicts with source plan')
    # Proof is against exact after-load graph and preserved framework shape;
    # no new source path or arbitrary output supplied by caller is trusted.
    for name,record in native.items():
        need(record['after']['rpaths']==[],'unexpected unrewritten framework rpath')
        need(record['after']['identity'] in (None,'@loader_path/'+Path(name).name),'unexpected framework after-install name')
        for _,dep in record['after']['loads']:
            if reloc.system_path(dep):continue
            need(dep.startswith('@loader_path/'),'unresolved framework native dependency')
            target=os.path.normpath(str(Path(name).parent/dep[len('@loader_path/'):]))
            need(target in native,'framework native edge escapes selected private graph')
    return dirs,files,native


def private_copy(source,target,expected,executable,budget):
    # Last-component symlink refusal + source digest validation from shared
    # copy helper; original layout and native source graph are rechecked at
    # start/end by the framework planner.
    return copy_pinned(Path(source),target,expected,executable,budget)


def stage(plan,destination,*,approve=False,runner=reloc.run):
    need(approve is True,'explicit private framework-stage approval required')
    need(isinstance(plan,dict) and plan.get('format')==framework.FORMAT and plan.get('status')=='eligible_private_framework_source_plan','verified framework source plan required')
    # Never trust externally supplied destination paths or rewrite commands:
    # independently recompute and compare every source pin and load context.
    checked=framework.inspect(plan['sourceFrameworkVersionRoot'],plan['trustedRoots'],runner)
    need(plan==checked,'pinned framework source plan differs or source changed')
    dirs,files,native=planned_destinations(checked)
    dest=reloc.canonical(destination);roots=[Path(x) for x in checked['trustedRoots']]
    need(dest.parent==dest.parent.resolve(strict=True) and not reloc.under(dest,roots),'new private framework stage outside trusted inputs required')
    dest.mkdir(mode=0o700)
    try:
        dest.chmod(0o700)
        for name in sorted(dirs,key=lambda p:(len(Path(p).parts),p)):(dest/name).mkdir(mode=0o700)
        remaining=MAX_BYTES
        for name,item in sorted(files.items()):
            remaining-=private_copy(item['source'],dest/name,item['sourceSha256'],item['kind']=='mach-o',remaining)
        need(MAX_BYTES-remaining==checked['combinedSourceBytes'],'copied framework source byte count differs')
        need(snapshot_tree(dest)==(dirs,set(files)),'initial private framework inventory differs')
        # Rewrite and individually sign all copied native images, except the
        # embedded app executable which is signed as part of its bundle.
        for name,record in sorted(native.items()):
            target=dest/name;command=reloc.edit_args(record,target)
            if command:runner(command)
        for name in sorted(native):
            if name!=framework.APP:runner(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(dest/name)])
        # The app is a real nested bundle. No --deep, entitlement copying,
        # original signer identity, keychain credential or notarization.
        runner(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(dest/APP_BUNDLE)])
        # Signing can create this one expected signature resource. Normalize
        # only the mode of that new generated file and directory after checking
        # they are regular/owned, never follow a signer-created link.
        signature_dir=dest/SIGNATURE_DIR;signature=dest/SIGNATURE_FILE
        for item,kind,mode in ((signature_dir,'dir',0o700),(signature,'file',0o600)):
            st=item.lstat();need(item==item.resolve(strict=True) and st.st_uid==os.geteuid() and
                (stat.S_ISDIR(st.st_mode) if kind=='dir' else stat.S_ISREG(st.st_mode) and st.st_nlink==1),'unexpected generated embedded-app signature artifact')
            item.chmod(mode)
        expected_dirs=dirs|{SIGNATURE_DIR};expected_files=set(files)|{SIGNATURE_FILE}
        need(snapshot_tree(dest)==(expected_dirs,expected_files),'unexpected file generated by framework staging/signing')
        for name,record in sorted(native.items()):
            target=dest/name;runner(['/usr/bin/codesign','--verify','--strict',str(target)])
            need(reloc.inspect(target,runner)==record['after'],'copied framework image load commands differ')
        runner(['/usr/bin/codesign','--verify','--strict',str(dest/APP_BUNDLE)])
        receipts={};total=0
        for name in sorted(expected_files):
            path=dest/name;sha,macho,_=fingerprint(path);size=path.stat().st_size;total+=size
            need(total<=MAX_BYTES,'private framework output byte cap exceeded')
            item=files.get(name)
            if item is None:
                need(not macho and name==SIGNATURE_FILE,'unexpected generated native artifact')
                receipts[name]={'sha256':sha,'bytes':size,'kind':'generated-app-signature','sourceSha256':None}
            else:
                need(macho==(item['kind']=='mach-o'),'copied framework image/data kind differs')
                if not macho:need(sha==item['sourceSha256'],'non-native framework data changed while signing')
                receipts[name]={'sha256':sha,'bytes':size,'kind':item['kind'],'sourceSha256':item['sourceSha256']}
        # Verify the original entire selected layout/native graph again and
        # copied bytes once more; do not execute the copied interpreter.
        need(framework.inspect(checked['sourceFrameworkVersionRoot'],checked['trustedRoots'],runner)==checked,'original framework source changed during stage')
        need(snapshot_tree(dest)==(expected_dirs,expected_files) and all(fingerprint(dest/name)[0]==record['sha256'] for name,record in receipts.items()),'private framework changed after verification')
        receipt={'format':FORMAT,'status':'private_framework_version_root_static_verified',
                 'sourcePlanCanonicalSha256':hashlib.sha256(json.dumps(checked,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                 'rootFrameworkLibrary':framework.LIBRARY,'launcherStub':framework.STUB,'embeddedInterpreter':framework.APP,
                 'stdlib':framework.STDLIB,'directories':sorted(expected_dirs),'files':receipts,'nativeImages':len(native),'outputBytes':total,
                 'adHocNativeSignaturesVerified':True,'embeddedAppSignatureVerified':True,'completeFrameworkBundleSignatureVerified':False,
                 'runtimeExecuted':False,'frameworkPathRuntimeVerified':False,'independentRuntimeVerified':False,
                 'redistributionRightsVerified':False,'publishingPermitted':False}
        reloc.write_private(dest/RECEIPT,(json.dumps(receipt,sort_keys=True,indent=2)+'\n').encode())
        return receipt
    except BaseException:
        shutil.rmtree(dest)
        raise


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('plan');p.add_argument('plan_sha256');p.add_argument('destination')
    p.add_argument('--approve-private-framework-stage',action='store_true');args=p.parse_args(argv)
    try:result=stage(reloc.read_plan(args.plan,args.plan_sha256),args.destination,approve=args.approve_private_framework_stage)
    except (OSError,ValueError,TypeError,KeyError,RecursionError,subprocess.SubprocessError) as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc),'runtimeExecuted':False,
                          'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}));return 1
    print(json.dumps(result,indent=2,sort_keys=True));return 0

if __name__=='__main__':sys.exit(main())
