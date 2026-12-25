"""PST-03 exact staged tiny Premiere preset count-only native diagnosis."""
import base64
import binascii
import json
from pathlib import Path
import re
import subprocess
from xml.dom import minidom, Node
from xml.parsers.expat import ExpatError

from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

NODE='/opt/homebrew/bin/node'
ADAPTER=Path(__file__).resolve().parent/'native'/'premiere-preset-diagnostic.cjs'


def _tree(raw):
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


def _inspect(raw):
    try:
        stdin=json.dumps(_tree(raw),ensure_ascii=False,separators=(',',':')).encode()
        if len(stdin)>512*1024:raise ValueError()
        proc=subprocess.run([NODE,str(ADAPTER)],input=stdin,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=1024:raise ValueError()
        row=json.loads(proc.stdout)
        values={'presetCount':32,'knownMotionCount':96,'knownSpherizeCount':96,'otherVideoEffectCount':96,
                'unsupportedEffectCount':96,'parameterCount':256,'animatedParameterCount':256,
                'unsupportedParameterCount':256,'opaqueEffectCount':96}
        if (type(row) is not dict or set(row)!=set(values)|{'kind','rawUnitsUnverified','applied'}
            or row.get('kind')!='approved_premiere_preset_diagnostic'
            or row.get('rawUnitsUnverified') is not True or row.get('applied') is not False
            or any(type(row[k]) is not int or not 0<=row[k]<=maximum for k,maximum in values.items())
            or not row['presetCount'] or sum(row[k] for k in ('knownMotionCount','knownSpherizeCount','otherVideoEffectCount','unsupportedEffectCount'))>96
            or max(row['animatedParameterCount'],row['unsupportedParameterCount'])>row['parameterCount']):
            raise ValueError()
        return row
    except (ValueError,OSError,TypeError,UnicodeError,ExpatError,RecursionError,subprocess.SubprocessError):
        raise ReadFault('PREMIERE_PRESET_DIAGNOSTIC_INVALID_OR_UNAVAILABLE') from None


class ApprovedPremierePresetStore(ApprovedStagedReadStore):
    prefix='PREMIERE_PRESET'
    suffix='.prfpset'
    max_bytes=16*1024

    def get_approved_premiere_preset_diagnostic(self,approval_id):
        return _inspect(self._approved_bytes(approval_id))


REFERENCE_SCHEMA='cut-studio-premiere-preset-reference-v1'
MAX_REFERENCE_XML=16*1024
MAX_REFERENCE_PAIR=48*1024
_REFERENCE_COVERAGE=('unrepresentedNodes','unrepresentedFields','unsupportedKinds','opaqueEffects')
_REFERENCE_FLAGS={'recordedFieldsOnly':True,'wholePresetEquivalenceVerified':False,
                  'rawUnitsUnverified':True,'applied':False,'valuesReturned':False,
                  'pathsReturned':False,'actualHostVerified':False}


def _unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError()
        out[k]=v
    return out


def _reference_pair(raw):
    # The operator approves the entire private pair digest, not arbitrary file
    # paths. Canonical base64 preserves the exact bytes of both tiny XML inputs.
    if type(raw) is not bytes or not 0<len(raw)<=MAX_REFERENCE_PAIR:raise ValueError()
    pair=json.loads(raw.decode('utf8'),object_pairs_hook=_unique)
    if (type(pair) is not dict or set(pair)!={'schema','beforeBase64','afterBase64'}
            or pair['schema']!=REFERENCE_SCHEMA):raise ValueError()
    decoded=[]
    for side in ('beforeBase64','afterBase64'):
        value=pair[side]
        if type(value) is not str or not 0<len(value)<=4*((MAX_REFERENCE_XML+2)//3):raise ValueError()
        body=base64.b64decode(value,validate=True)
        if not 0<len(body)<=MAX_REFERENCE_XML or base64.b64encode(body).decode('ascii')!=value:raise ValueError()
        decoded.append(_tree(body))
    return decoded


def _reference_result(raw):
    if type(raw) is not bytes or not 0<len(raw)<=2048:raise ValueError()
    row=json.loads(raw,object_pairs_hook=_unique)
    required={'kind','status','differenceCount','beforeCoverage','afterCoverage','unrepresentedContent'}|set(_REFERENCE_FLAGS)
    if (type(row) is not dict or set(row)!=required or row['kind']!='approved_premiere_preset_reference'
            or any(row[k] is not v for k,v in _REFERENCE_FLAGS.items())
            or type(row['differenceCount']) is not int or not 0<=row['differenceCount']<=8192):raise ValueError()
    for field in ('beforeCoverage','afterCoverage'):
        counts=row[field]
        if (type(counts) is not dict or set(counts)!=set(_REFERENCE_COVERAGE)
                or any(type(n) is not int or not 0<=n<=4096 for n in counts.values())):raise ValueError()
    incomplete=any(n for field in ('beforeCoverage','afterCoverage') for n in row[field].values())
    if (row['unrepresentedContent'] is not incomplete or row['status']!=
            ('recorded-different' if row['differenceCount'] else 'inconclusive' if incomplete else 'recorded-match')):
        raise ValueError()
    return row


def _reference(raw):
    try:
        stdin=json.dumps(_reference_pair(raw),ensure_ascii=False,separators=(',',':')).encode('utf8')
        if len(stdin)>512*1024:raise ValueError()
        proc=subprocess.run([NODE,str(ADAPTER),'--reference'],input=stdin,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        return _reference_result(proc.stdout)
    except (ValueError,OSError,TypeError,UnicodeError,ExpatError,RecursionError,binascii.Error,subprocess.SubprocessError):
        raise ReadFault('PREMIERE_PRESET_REFERENCE_INVALID_OR_UNAVAILABLE') from None


class ApprovedPremierePresetReferenceStore(ApprovedStagedReadStore):
    prefix='PREMIERE_PRESET_REFERENCE'
    suffix='.json'
    max_bytes=MAX_REFERENCE_PAIR

    def get_approved_premiere_preset_reference(self,approval_id):
        return _reference(self._approved_bytes(approval_id))
