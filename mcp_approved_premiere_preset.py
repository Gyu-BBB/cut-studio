"""PST-03 exact staged tiny Premiere preset count-only native diagnosis."""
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
