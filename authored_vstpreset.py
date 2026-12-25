"""Inert exact VST3 preset subset for Cut Studio's authored controller fixture.

Independently implemented public container facts, no SDK/vendor code/data.
This codec cannot load a plugin, invoke a controller, discover parameters,
apply a preset, mutate a project, or read/write a caller-selected path.
"""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import hashlib
import json
import re
import struct
import sys

CID=b'91D09C91CA16480CBBA784211956D903'
HEADER=struct.Struct('<4si32sq')
LIST=struct.Struct('<4si')
ENTRY=struct.Struct('<4sqq')
VERSION=1
COMPONENT_OFFSET=48
CONTROLLER_OFFSET=56
LIST_OFFSET=64
STATE_BYTES=8
FILE_BYTES=112
ERROR='AUTHORED_VSTPRESET_SCOPE'
HEX=re.compile(r'[0-9a-f]{64}\Z')


def need(ok):
    if not ok:raise ValueError(ERROR)


@dataclass(frozen=True)
class AuthoredPreset:
    step_index:int
    component_state:bytes
    controller_state:bytes


def step(value):
    need(type(value) is int and 0<=value<=3)
    return value


def records(index):
    ordinal=step(index)+1
    state=bytes((ordinal,0,0,0))
    return b'CSG1'+state,b'CSE1'+state


def write(index):
    """Return canonical exact authored preset bytes, not a filesystem operation."""
    comp,cont=records(index)
    return (HEADER.pack(b'VST3',VERSION,CID,LIST_OFFSET)+comp+cont+
            LIST.pack(b'List',2)+ENTRY.pack(b'Comp',COMPONENT_OFFSET,STATE_BYTES)+
            ENTRY.pack(b'Cont',CONTROLLER_OFFSET,STATE_BYTES))


def read(data):
    """Decode only exact v1 authored bytes; unknown or noncanonical is refused."""
    need(type(data) is bytes and len(data)==FILE_BYTES)
    magic,version,cid,offset=HEADER.unpack_from(data,0)
    need((magic,version,cid,offset)==(b'VST3',VERSION,CID,LIST_OFFSET))
    kind,count=LIST.unpack_from(data,LIST_OFFSET)
    need((kind,count)==(b'List',2))
    need(ENTRY.unpack_from(data,LIST_OFFSET+LIST.size)==(b'Comp',COMPONENT_OFFSET,STATE_BYTES))
    need(ENTRY.unpack_from(data,LIST_OFFSET+LIST.size+ENTRY.size)==(b'Cont',CONTROLLER_OFFSET,STATE_BYTES))
    comp=data[COMPONENT_OFFSET:CONTROLLER_OFFSET];cont=data[CONTROLLER_OFFSET:LIST_OFFSET]
    index=step(comp[4]-1)
    need((comp,cont)==records(index))
    # Require exact canonical reconstruction: no unaccounted raw bytes.
    need(write(index)==data)
    return AuthoredPreset(index,comp,cont)


def inspect(data,pin):
    """Redacted read-only inspection with independent operator input digest."""
    need(type(pin) is str and HEX.fullmatch(pin) is not None and type(data) is bytes
         and len(data)==FILE_BYTES and hashlib.sha256(data).hexdigest()==pin)
    preset=read(data)
    return {'format':'cut-studio.authored-vstpreset-inspection-v1','fileBytes':FILE_BYTES,
            'processorClassId':CID.decode('ascii'),'containerVersion':VERSION,
            'stepIndex':preset.step_index,'linearGainNumerator':preset.step_index+1,
            'linearGainDenominator':4,'componentControllerStateMatched':True,
            'authoredFixtureOnly':True,'externalPresetCompatibilityVerified':False,
            'pluginLoaded':False,'controllerMutated':False,'projectWritten':False,'grantsApproval':False}


def main(argv=None,*,input_bytes=None,output_bytes=None,error=None):
    """Explicit bytes-only CLI. No filesystem path, plugin or project channel."""
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest='mode',required=True)
    writer=modes.add_parser('write');writer.add_argument('step_index',type=int)
    writer.add_argument('--approve-authored-preset-write',action='store_true')
    reader=modes.add_parser('inspect');reader.add_argument('expected_sha256')
    reader.add_argument('--approve-authored-preset-inspect',action='store_true')
    args=cli.parse_args(argv)
    if error is None:error=sys.stderr
    try:
        if args.mode=='write':
            need(args.approve_authored_preset_write is True)
            result=write(args.step_index)
        else:
            need(args.approve_authored_preset_inspect is True and HEX.fullmatch(args.expected_sha256) is not None)
            if input_bytes is None:input_bytes=sys.stdin.buffer
            result=json.dumps(inspect(input_bytes.read(FILE_BYTES+1),args.expected_sha256),sort_keys=True).encode('ascii')+b'\n'
        if output_bytes is None:output_bytes=sys.stdout.buffer
        need(output_bytes.write(result)==len(result))
        output_bytes.flush()
        return 0
    except (ValueError,OSError,TypeError,AttributeError):
        print(ERROR,file=error);return 1


if __name__=='__main__':raise SystemExit(main())
