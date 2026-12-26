"""One owner-approved inert V3P1 preset pair; same native analyzer, redacted result."""
import struct
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore
import vst3_preset_envelope as native

ERROR='VST3_PRESET_PAIR_UNSUPPORTED'

def assess(raw):
    try:
        result=native.analyze(raw)
        # Native analyze also accepts single presets; this exact approval
        # mode is deliberately pair-only, with no external expected class.
        if result['b'] is None or result['comparison'] is None:raise ValueError()
        c=result['comparison']
        return {'kind':'approved_vst3_preset_pair_preflight',
                'sameProcessorClassDeclaration':c['sameProcessorClassDeclaration'],
                'sameFileBytes':c['sameFileBytes'],'opaqueStateBytesMatch':c['opaqueStateBytesMatch'],
                'aChunkCount':len(result['a']['chunks']),'bChunkCount':len(result['b']['chunks']),
                'chunkComparisons':[{'kind':r['kind'],'status':r['status']} for r in c['chunks']],
                'stateDecoded':False,'processorIdentityVerified':False,'pluginLoaded':False,
                'hostCompatibilityVerified':False,'effectApplied':False,'projectWritten':False,
                'pathsReturned':False,'classIdsReturned':False,'rawStateReturned':False,'grantsApproval':False}
    except (ValueError,TypeError,KeyError,ArithmeticError,struct.error,RecursionError):
        raise ReadFault(ERROR) from None

class ApprovedVst3PresetPairStore(ApprovedStagedReadStore):
    prefix='VST3_PRESET_PAIR'
    suffix='.v3p1'
    max_bytes=native.MAX_REQUEST

    def get_approved_vst3_preset_pair_preflight(self,approval_id):
        return assess(self._approved_bytes(approval_id))
