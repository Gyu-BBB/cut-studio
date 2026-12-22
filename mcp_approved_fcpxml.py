"""Private FCPXML 1.14 hard-cut structure with deliberately offline media refs."""
from pathlib import Path
from xml.etree import ElementTree as ET

import fcpxml_export
from mcp_approved_edl import ApprovedEDLStore
from mcp_read_store import ReadFault

# A deliberately offline local placeholder, never a real project/user path.
PLACEHOLDER=Path('/__cut_studio_offline_relink__')


class ApprovedOfflineFCPXMLStore(ApprovedEDLStore):
    mode='FCPXML'
    suffix='.fcpxml'
    rates=fcpxml_export.RATES
    kind='approved_native_offline_fcpxml'
    byte_cap=16384

    def apply_approved_offline_fcpxml_export(self,project_id,expected_revision):
        result=self._apply_exact_output(project_id,expected_revision)
        return {**result,'fcpxmlVersion':fcpxml_export.VERSION,'requiresManualRelink':True,
                'physicalSourcesProbed':False}

    def _plan(self,p,project_id,revision):
        rows,count,checks=self._collect(p,project_id,revision)
        if not all(2<=r['width']<=32768 and 2<=r['height']<=32768 for r in rows.values()):
            raise ReadFault('FCPXML_SOURCE_UNAVAILABLE')

        def read(aid):return rows[aid], PLACEHOLDER/(rows[aid]['name']+'.mp4')
        def saved(aid):
            row=rows[aid]
            return row['width'],row['height'],row['sourceFrames']
        answer=fcpxml_export.export_fcpxml({**p,'name':'Cut Studio'},read,None,offline_source=saved)
        if (answer['version']!=fcpxml_export.VERSION or answer['cuts']!=count or answer['ignoredRange']
            or any(answer[k] for k in ('audioCuts','omittedClips','omittedEffects','omittedMarkers','omittedAudioCuts','omittedAudioEdits'))):
            raise ReadFault('FCPXML_NATIVE_OMISSION')
        data=answer['xml'].encode('ascii')
        if not 0<len(data)<=self.byte_cap:raise ReadFault('FCPXML_OUTPUT_LIMIT')
        root=ET.fromstring(data)
        expected={read(aid)[1].as_uri() for aid in rows}
        if {n.get('src') for n in root.findall('.//media-rep')}!=expected:
            raise ReadFault('FCPXML_OFFLINE_REFERENCES_REQUIRED')
        return data,count,checks
