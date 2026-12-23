"""Exact owner-staged tiny MOGRT definition assessment; never opens AE project."""
import re
import mogrt_inspect as native
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

# Browser nativeText works in UTF-16 code units and JS trim whitespace set.
JS_WHITESPACE = '\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff'
def native_text_eligible(value):
    value=value.replace('\r\n','\n').replace('\r','\n')
    return (bool(value.strip(JS_WHITESPACE)) and len(value.encode('utf-16-le'))<=480
            and value.count('\n')<=15 and not re.search(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]',value))


def assess(raw):
    d=native.inspect(raw);rows=d['controls']
    titles=sum(c['kind']=='text' and native_text_eligible(c['value']) for c in rows)
    return {'kind':'mogrt_declaration_assessment','apiVersion':d['apiVersion'],'controlCount':len(rows),
            'nativePlainTitleCount':titles,
            'opaqueSwatchCount':sum(c['kind']=='declared-color' and c['rgba'][3]==1 for c in rows) if titles else 0,
            'unsupportedControlCount':sum(c['kind']=='unsupported' for c in rows),
            'sliderCount':sum(c['kind']=='slider' for c in rows),
            'declaredFontCount':len(d['fonts']),'declaredEffectCount':len(d['effects']),
            'declaredFileTypeCount':len(d['fileTypes']),'declaredRendererCount':len(d['renderers']),
            'directCompatibility':'unsupported','executionAttempted':False,'projectWritten':False}


class ApprovedMogrtDeclarationStore(ApprovedStagedReadStore):
    prefix='MOGRT_DECLARATIONS'
    suffix='.mogrt'
    max_bytes=16*1024

    def get_approved_mogrt_declarations(self,approval_id):
        data=self._approved_bytes(approval_id)
        try:return assess(data)
        except (ValueError,TypeError,OverflowError):raise ReadFault('MOGRT_DECLARATIONS_UNSUPPORTED') from None
