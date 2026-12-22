"""PST-07: read-only single native Posterize translation from exact approved ATN."""
import json
from pathlib import Path
import subprocess

from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

NODE='/opt/homebrew/bin/node'
ADAPTER=Path(__file__).resolve().parent/'native'/'atn-posterize-inspect.cjs'


def _inspect(raw):
    try:
        proc=subprocess.run([NODE,str(ADAPTER)],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=256:raise ValueError()
        row=json.loads(proc.stdout)
        if (type(row) is not dict or set(row)!={'kind','version','nativeEffect','levels','applied'}
            or row['kind']!='approved_atn_posterize_preflight' or type(row['version']) is not int or row['version']!=16
            or row['nativeEffect']!='posterize' or type(row['levels']) is not int or not 2<=row['levels']<=32
            or row['applied'] is not False):
            raise ValueError()
        return row
    except (ValueError,OSError,subprocess.SubprocessError):
        raise ReadFault('ATN_POSTERIZE_SINGLE_NATIVE_STEP_REQUIRED') from None


class ApprovedATNPosterizeStore(ApprovedStagedReadStore):
    prefix='ATN_POSTERIZE'
    suffix='.atn'
    max_bytes=4096

    def get_approved_atn_posterize(self,approval_id):
        return _inspect(self._approved_bytes(approval_id))
