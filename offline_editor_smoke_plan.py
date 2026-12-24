"""Source-only preflight for a future no-HTTP, private ordinary-render proof.

The exact reports are operator-approved local observations, not signatures.
No copied executable, renderer, socket, external command or existing project is
opened here. Read only exact privately owned artifacts; never certify editor
runtime, clean Mac, distribution rights or readiness to run.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

import offline_source_package as source
import offline_local_assembler as assembly
import offline_private_relocator as reloc
import offline_private_runtime_smoke as media
import offline_python_framework_smoke as python
from offline_runtime_manifest import fields, need, unique_fields

FORMAT='cut-studio.private-editor-smoke-plan-v1'
REVISION=re.compile(r'[a-f0-9]{40}\Z')
FLAGS=('independentEditorRuntimeVerified','cleanMacVerified','redistributionRightsVerified','publishingPermitted')
SOURCE_LIMIT=source.MAX_TOTAL
REPORT_LIMIT=256*1024
PROOF_ROUTE='ordinary-render-private-data'
RENDER_BLOCKERS=(
    'ordinary-render-scratch-recursive-inventory-and-owned-descendant-cleanup-not-implemented',
    'combined-private-exact-execution-policy-and-pixel-clock-verifier-not-implemented',
)
FIXTURE={'width':1280,'height':720,'fps':30,'timelineFramesPerStill':3,'frames':6,
         'rgba':[[255,0,0,255],[0,0,255,255]],'codec':'h264','audio':'silent-aac',
         'requiredAudioSamplesPerChannel':9600,'network':'denied'}


def pinned(path,pin,limit):
    p=reloc.canonical(path);media.owned_file(p,0o600)
    return assembly.read_pinned(p,pin,limit)


def source_identity(body,expected_revision):
    need(type(expected_revision) is str and REVISION.fullmatch(expected_revision),'exact Git SHA-1 source revision required')
    manifest,files=source.checked_bytes(body)
    need(json.loads(files[source.MANIFEST],object_pairs_hook=unique_fields)==manifest,'duplicate or mismatched source manifest')
    need(manifest['format']==source.FORMAT and manifest['revision']==expected_revision,'exact v2 source archive revision required')
    # Require the actual route's code entry points. Optional helper closure is
    # checked by checked_bytes; never infer a complete Python import closure.
    required={'server.py','VERSION','launcher_preflight.py','media_toolchain.py',
              'native_export_limits.py','png_sequence.py','bounded_cut_mix.py',
              'track_matte.py','layer_style_output.py','chunk_export_resource_guard.py'}
    need(required<=files.keys(),'ordinary renderer source files missing')
    version=files['VERSION'].decode('ascii').strip()
    need(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version),'exact version required')
    return {'archiveSha256':hashlib.sha256(body).hexdigest(),'revision':expected_revision,
            'version':version,'files':manifest['files']}


def report(body,kind,binding):
    result=json.loads(body,object_pairs_hook=unique_fields)
    need(type(result) is dict,'exact smoke report required')
    common={'format','status','evidenceBinding',*FLAGS}
    if kind=='python':
        fields(result,common|{'pythonVersion','stub','embedded','nativeImportsVerified','pinnedFilesUnchanged',
            'legacyRootsDenyPolicy','runtimeExecuted','frameworkPathRuntimeVerified','completeFrameworkBundleSignatureVerified'})
        need(result['format']==python.FORMAT and result['status']=='private_copied_cpython_framework_smoke_verified','successful bound Python report required')
        need(result['nativeImportsVerified']==len(python.NATIVE_MODULES) and
             all(result[k] is True for k in ('legacyRootsDenyPolicy','runtimeExecuted','frameworkPathRuntimeVerified','pinnedFilesUnchanged')) and
             result['completeFrameworkBundleSignatureVerified'] is False,'Python report evidence incomplete')
    elif kind=='ffmpeg':
        fields(result,common|{'ffmpegVersion','privateGplBuild','version3Build','silentVideo','redPixelDecodeVerified',
            'legacyRootsDenyPolicy','unrelatedReadDenied','ownedLoopbackNetworkDenied','noFileWriteAllowedPolicy',
            'relocatedPinsUnchanged','copiedRuntimeExecuted','independentPythonVerified'})
        need(result['format']==media.FORMAT and result['status']=='private_copied_ffmpeg_pair_smoke_verified','successful bound FFmpeg report required')
        need(type(result['ffmpegVersion']) is str and 0<len(result['ffmpegVersion'])<=120 and type(result['version3Build']) is bool and
             type(result['silentVideo']) is dict and
             result['silentVideo']=={'frames':3,'width':32,'height':32,'codec':'h264','audioStreams':0,'fps':'30/1'} and
             all(type(result['silentVideo'][k]) is int for k in ('frames','width','height','audioStreams')) and
             all(result[k] is True for k in ('privateGplBuild','redPixelDecodeVerified','legacyRootsDenyPolicy','unrelatedReadDenied',
             'ownedLoopbackNetworkDenied','noFileWriteAllowedPolicy','relocatedPinsUnchanged','copiedRuntimeExecuted')) and
             result['independentPythonVerified'] is False,'FFmpeg report evidence incomplete')
    else:raise ValueError('unknown smoke report')
    need(result['evidenceBinding']==binding and all(result[k] is False for k in FLAGS),'wrong smoke report pins or assertions')
    return result


def plan(source_zip,source_pin,revision,python_root,python_plan,python_plan_pin,python_receipt_pin,
         python_report,python_report_pin,ffmpeg_root,ffmpeg_plan,ffmpeg_plan_pin,ffmpeg_receipt_pin,
         ffmpeg_report,ffmpeg_report_pin,deny_original_roots,*,approve=False):
    need(approve is True,'explicit private proof-plan approval required')
    archive=source_identity(pinned(source_zip,source_pin,SOURCE_LIMIT),revision)
    pr=reloc.canonical(python_root);fr=reloc.canonical(ffmpeg_root)
    need(pr!=fr and not pr.is_relative_to(fr) and not fr.is_relative_to(pr),'distinct private runtime roots required')
    pp,p_receipt,_=python.load_pins(pr,reloc.canonical(python_plan),python_plan_pin,python_receipt_pin)
    fp,f_receipt,_=media.plan_receipt(fr,ffmpeg_plan,ffmpeg_plan_pin,ffmpeg_receipt_pin)
    pd=python.legacy_roots(pp,pr,deny_original_roots);fd=media.deny_roots(fp,deny_original_roots,fr)
    py=report(pinned(python_report,python_report_pin,REPORT_LIMIT),'python',media.evidence_binding(python_plan_pin,python_receipt_pin,pd,pr))
    ff=report(pinned(ffmpeg_report,ffmpeg_report_pin,REPORT_LIMIT),'ffmpeg',media.evidence_binding(ffmpeg_plan_pin,ffmpeg_receipt_pin,fd,fr))
    # Recheck per-module paths against the current exact source plan and receipt.
    # Different reports for the two launchers cannot be mixed.
    stub=python.verify_report(json.dumps(py['stub']),p_receipt,pp)
    embedded=python.verify_report(json.dumps(py['embedded']),p_receipt,pp)
    need(stub['executable']==stub['baseExecutable']==python.framework.STUB and
         embedded['executable']==embedded['baseExecutable']==python.framework.APP and
         stub['origins']==embedded['origins'] and py['pythonVersion']==stub['version']==embedded['version'],'Python launcher proof differs')
    # Exact file bytes/inventory only. The future execution stage must also
    # re-run native graph/signature inspections in the exact current policy.
    python.verify_bytes(pr,p_receipt);media.verify_bytes(fr,f_receipt)
    return {'format':FORMAT,'status':'bound_metadata_preflight_only','sourceArchive':archive,
            'python':{'planSha256':python_plan_pin,'receiptSha256':python_receipt_pin,'reportSha256':python_report_pin,
                      'version':py['pythonVersion'],'entry':python.framework.STUB},
            'ffmpeg':{'planSha256':ffmpeg_plan_pin,'receiptSha256':ffmpeg_receipt_pin,'reportSha256':ffmpeg_report_pin,
                      'version':ff['ffmpegVersion'],'entries':media.ROLE_PATHS},
            'legacyDenyRootsSha256':py['evidenceBinding']['legacyDenyRootsSha256'],
            'proofRoute':PROOF_ROUTE,'fixtureRecipe':copy.deepcopy(FIXTURE),
            'routeRestriction':'no isolated_assets renderer: current branch hardcodes installed FFmpeg there',
            'requiredFutureChecks':list(RENDER_BLOCKERS),'exactRuntimeBytesChecked':True,
            'staticSignatureRechecked':False,'reportsAreOperatorApprovedNotSignatures':True,
            'sourceExtractionPerformed':False,'runtimeExecuted':False,'editorExecuted':False,
            'executionReady':False,**{k:False for k in FLAGS}}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source_zip','source_pin','revision','python_root','python_plan','python_plan_pin','python_receipt_pin',
                'python_report','python_report_pin','ffmpeg_root','ffmpeg_plan','ffmpeg_plan_pin','ffmpeg_receipt_pin',
                'ffmpeg_report','ffmpeg_report_pin'):p.add_argument(key)
    p.add_argument('--deny-original-root',action='append',required=True);p.add_argument('--approve-private-editor-plan',action='store_true')
    a=p.parse_args(argv)
    try:
        values=vars(a);approve=values.pop('approve_private_editor_plan');denied=values.pop('deny_original_root')
        result=plan(**values,deny_original_roots=denied,approve=approve)
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,RecursionError):
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':'private source or smoke report metadata not eligible',
                          'runtimeExecuted':False,'editorExecuted':False,'executionReady':False,**{k:False for k in FLAGS}}));return 1
    print(json.dumps(result,indent=2));return 0


if __name__=='__main__':sys.exit(main())
