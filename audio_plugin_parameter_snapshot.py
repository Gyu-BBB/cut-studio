"""Data-only, class-bound VST3 normalized parameter snapshot interchange.

All values/declarations/class IDs are operator supplied. Never accesses a
plugin, discovers its actual parameters, loads state, or authorizes a host.
"""
from __future__ import annotations
import argparse
import hashlib
import re
import sys

import audio_plugin_parameter_contract as contract

SCHEMA='cut-studio.vst3-parameter-snapshot.v1'
TRANSFER='cut-studio.vst3-parameter-snapshot-transfer.v1'
PROCESSOR=re.compile(r'[0-9A-F]{32}\Z')
ERROR='VST3_PARAMETER_SNAPSHOT_SCOPE'
CAP=contract.MAX_INPUT


def need(ok):
    if not ok:raise ValueError(ERROR)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def context(declaration,inventory_sha,declaration_sha,processor_class_id):
    need(type(processor_class_id) is str and PROCESSOR.fullmatch(processor_class_id) is not None
         and processor_class_id!='0'*32)
    checked=contract.validate_declaration(declaration,inventory_sha)
    need(checked['format']=='vst3' and contract.digest_string(declaration_sha)==contract.sha(checked))
    return checked,{'format':'vst3','addressScope':'global-only','inventorySHA256':inventory_sha,
                    'declarationSHA256':declaration_sha,'processorClassId':processor_class_id,
                    'provenance':'operator-declared-only'}


def checked_values(declaration,values):
    need(type(values) is list and len(values)==len(declaration['parameters']))
    params={p['id']:p for p in declaration['parameters']};seen=set();clean=[]
    for row in values:
        contract.fields(row,('id','valueIndex'))
        pid=contract.int_range(row['id'],0,contract.MAX_PARAMETER_ID)
        need(pid in params and pid not in seen);seen.add(pid)
        base=params[pid]['discreteSteps'] or contract.NORMALIZED_TICKS
        value=contract.int_range(row['valueIndex'],0,base)
        clean.append({'id':pid,'valueIndex':value})
    need(seen==set(params))
    return sorted(clean,key=lambda row:row['id'])


def export_snapshot(declaration,inventory_sha,declaration_sha,processor_class_id,values):
    """Canonical portable bytes for complete *declared* values, not host state."""
    checked,binding=context(declaration,inventory_sha,declaration_sha,processor_class_id)
    content={'schema':SCHEMA,**binding,'values':checked_values(checked,values)}
    raw=contract.canonical(content);need(0<len(raw)<=CAP)
    return raw


def import_snapshot(raw,expected_sha,declaration,inventory_sha,declaration_sha,processor_class_id):
    """Only exact separately pinned canonical bytes and matching scope."""
    need(type(raw) is bytes and 0<len(raw)<=CAP and contract.digest_string(expected_sha)==digest(raw))
    content=contract.read_input(raw)
    contract.fields(content,('schema','format','addressScope','inventorySHA256','declarationSHA256',
                             'processorClassId','provenance','values'))
    need(raw==export_snapshot(declaration,inventory_sha,declaration_sha,processor_class_id,content['values']))
    return content


def transfer_plan(declaration,inventory_sha,declaration_sha,processor_class_id,
                  current_raw,current_sha,desired_raw,desired_sha):
    """Compare two complete declared snapshots; produce only an inert change plan."""
    checked,binding=context(declaration,inventory_sha,declaration_sha,processor_class_id)
    current=import_snapshot(current_raw,current_sha,checked,inventory_sha,declaration_sha,processor_class_id)
    desired=import_snapshot(desired_raw,desired_sha,checked,inventory_sha,declaration_sha,processor_class_id)
    old={r['id']:r['valueIndex'] for r in current['values']};new={r['id']:r['valueIndex'] for r in desired['values']}
    changed=[]
    for row in checked['parameters']:
        pid=row['id']
        if old[pid]==new[pid]:continue
        need(not row['readOnly'])
        changed.append({'id':pid,'valueIndex':new[pid]})
    need(len(changed)<=contract.MAX_EDITS)
    # Reuse the existing bounded exact rational edit planner, but never
    # return a class-unbound executable or approval-bearing nested plan.
    edits=contract.plan(checked,inventory_sha,declaration_sha,changed) if changed else None
    content={'schema':TRANSFER,**binding,'currentSnapshotSHA256':current_sha,
             'desiredSnapshotSHA256':desired_sha,'noChanges':not changed,
             'changes':edits['changes'] if edits else [],
             'parameterPlanSHA256':edits['planSHA256'] if edits else None}
    return {**content,'transferPlanSHA256':contract.sha(content),
            'operatorDeclarationOnly':True,'processorClassVerified':False,
            'inventoryDigestRechecked':False,'parameterDiscoveryVerified':False,
            'actualStateVerified':False,'hostSupported':False,'automationSupported':False,
            'workerExecuted':False,'projectWritten':False,'grantsApproval':False}


def main(argv=None,*,input_bytes=None,output_bytes=None,error=None):
    """Explicit bounded bytes-only CLI; no caller path, plugin, network or state."""
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest='mode',required=True)
    for mode in ('export','compare'):
        parser=modes.add_parser(mode)
        parser.add_argument('inventory_sha');parser.add_argument('declaration_sha');parser.add_argument('processor_class_id')
        parser.add_argument('--approve-data-only-parameter-snapshot',action='store_true')
        if mode=='compare':parser.add_argument('current_sha');parser.add_argument('desired_sha')
    args=cli.parse_args(argv)
    if error is None:error=sys.stderr
    try:
        need(args.approve_data_only_parameter_snapshot is True)
        # Validate external pins before accepting bounded stdin.
        contract.digest_string(args.inventory_sha);contract.digest_string(args.declaration_sha)
        need(PROCESSOR.fullmatch(args.processor_class_id) is not None and args.processor_class_id!='0'*32)
        if args.mode=='compare':contract.digest_string(args.current_sha);contract.digest_string(args.desired_sha)
        if input_bytes is None:input_bytes=sys.stdin.buffer
        payload=contract.read_input(input_bytes.read(CAP+1))
        bound=(payload['declaration'],args.inventory_sha,args.declaration_sha,args.processor_class_id)
        if args.mode=='export':
            contract.fields(payload,('declaration','values'))
            result=export_snapshot(*bound,payload['values'])
        else:
            contract.fields(payload,('declaration','current','desired'))
            need(type(payload['current']) is str and type(payload['desired']) is str)
            result=contract.canonical(transfer_plan(*bound,payload['current'].encode('ascii'),args.current_sha,
                                                     payload['desired'].encode('ascii'),args.desired_sha))
        if output_bytes is None:output_bytes=sys.stdout.buffer
        need(output_bytes.write(result)==len(result));output_bytes.flush();return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,UnicodeError,RecursionError):
        print(ERROR,file=error);return 1


if __name__=='__main__':raise SystemExit(main())
