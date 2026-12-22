"""Check one exact staged visual preset bundle; no install, resource paths or content output."""
import json

import visual_presets as native
from mcp_read_store import ReadFault,_pairs,_unknown_constant
from mcp_staged_data_read import ApprovedStagedReadStore

SCHEMA='cut-studio.visual-preset-check-batch'
MAX_BYTES=16384
MAX_ENTRIES=6
MAX_ENTRY_BYTES=4096


def _json(raw):
    return json.loads(raw,object_pairs_hook=_pairs,parse_constant=_unknown_constant)


def _entries(raw):
    try:
        bundle=_json(raw.decode('utf-8'))
        if not (type(bundle) is dict and set(bundle)=={'schema','version','entries'} and
                bundle['schema']==SCHEMA and type(bundle['version']) is int and bundle['version']==1 and
                type(bundle['entries']) is list and 1<=len(bundle['entries'])<=MAX_ENTRIES and
                all(type(s) is str and len(s.encode('utf-8'))<=MAX_ENTRY_BYTES for s in bundle['entries'])):
            raise ValueError()
        return bundle['entries']
    except (ValueError,TypeError,RecursionError,OverflowError):
        raise ReadFault('VISUAL_PRESET_BATCH_UNSUPPORTED_ENVELOPE') from None


def _row(slot,text,normalize_effects):
    try:
        preset=_json(text)
    except (ValueError,RecursionError,OverflowError):
        return {'slot':slot,'status':'invalid','reason':'invalid_json'}
    if type(preset) is not dict or preset.get('schema')!=native.SCHEMA or type(preset.get('version')) is not int or preset['version']!=1:
        return {'slot':slot,'status':'invalid','reason':'unsupported_format'}
    try:
        summary=native.check_summary(preset,normalize_effects)
    except native.EmbeddedLutIssue as exc:
        return {'slot':slot,'status':'invalid','reason':exc.reason}
    except (ValueError,TypeError,RecursionError,OverflowError):
        return {'slot':slot,'status':'invalid','reason':'native_validation_rejected'}
    return {'slot':slot,'status':'valid','selectableByNativePicker':preset.get('name')==summary['name'],
            'effectCount':summary['effects'],'motionCount':summary['motion'],'transformCount':summary['transform'],
            'hasEmbeddedLut':summary['lut'],'release':summary['release']}


class ApprovedVisualPresetBatchStore(ApprovedStagedReadStore):
    prefix='VISUAL_PRESET_BATCH'
    suffix='.cutpreset-batch.json'
    max_bytes=MAX_BYTES

    def get_approved_visual_preset_batch(self,approval_id):
        from server import normalize_effects
        entries=_entries(self._approved_bytes(approval_id))
        rows=[_row(i,text,normalize_effects) for i,text in enumerate(entries,1)]
        accepted=sum(row['status']=='valid' for row in rows)
        return {'kind':'approved_native_visual_preset_batch_check','version':1,'rows':rows,
                'validCount':accepted,'rejectedCount':len(rows)-accepted,
                'installed':False,'libraryChecked':False}
