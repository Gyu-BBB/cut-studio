"""XCH-03 exact staged private pair of picture-only FCP 7 XML documents."""
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore
from premiere_xml_roundtrip import MAX_PAIR,compare_pair


class ApprovedPremiereXmlStore(ApprovedStagedReadStore):
    prefix='PREMIERE_XML_COMPARISON'
    suffix='.json'
    max_bytes=MAX_PAIR

    def get_approved_premiere_xml_comparison(self,approval_id):
        raw=self._approved_bytes(approval_id)
        try:return compare_pair(raw)
        except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
            raise ReadFault('PREMIERE_XML_COMPARISON_INVALID_OR_UNSUPPORTED') from None
