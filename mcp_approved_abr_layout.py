"""PST-06: read-only private metadata for an approved tiny native bitmap tip."""
import json
from pathlib import Path
import subprocess

from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

NODE='/opt/homebrew/bin/node'
ADAPTER=Path(__file__).resolve().parent/'native'/'abr-layout.cjs'


def _layout(raw):
    try:
        proc=subprocess.run([NODE,str(ADAPTER)],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=512:raise ValueError()
        row=json.loads(proc.stdout)
        ranges={'tipWidth':(1,32),'tipHeight':(1,32),'diameterPx':(2,64),'spacingPercent':(5,100),
                'dabWidth':(1,64),'dabHeight':(1,64),'visibleWidth':(1,32),'visibleHeight':(1,32)}
        if (type(row) is not dict or set(row)!=set(ranges)|{'kind','installedInEditor'}
            or row.get('kind')!='approved_abr_geometric_layout' or row.get('installedInEditor') is not False
            or any(type(row[k]) is not int or not a<=row[k]<=b for k,(a,b) in ranges.items())
            or row['visibleWidth']>row['tipWidth'] or row['visibleHeight']>row['tipHeight']):
            raise ValueError()
        return row
    except (ValueError,OSError,subprocess.SubprocessError):
        raise ReadFault('ABR_LAYOUT_GEOMETRIC_TIP_REQUIRED') from None


class ApprovedABRLayoutStore(ApprovedStagedReadStore):
    prefix='ABR_LAYOUT'
    suffix='.abr'
    max_bytes=16*1024

    def get_approved_abr_layout(self,approval_id):
        return _layout(self._approved_bytes(approval_id))
