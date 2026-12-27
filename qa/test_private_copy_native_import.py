"""Prepared source-only tests, trusted validator identity mock not actual native acceptance."""
import unittest
from unittest.mock import patch
import approved_private_project_copy as private
import private_copy_native_import as imp

SOURCE='a'*32;COPY='b'*32;DRAFT='c'*32
P={'version':1,'id':COPY,'name':'Fixed copy','width':720,'height':720,'fps':25,
   'tracks':[{'id':'visual','name':'Visual','type':'visual'}], 'assets':[],'clips':[],
   'markers':[{'id':'marker','name':'Fixed marker','time':1}], 'exportRange':{},
   'projectNotes':[{'id':'note','frame':25,'text':'Private synthetic text'}]}
def envelope(p=P):return private.body(private.canonical(p),SOURCE,COPY)
def validator(p,*,isolated_assets):
    if isolated_assets!={}:raise AssertionError('unexpected media access')
    return p

class NativeDraft(unittest.TestCase):
    def test_redacted_exact_preview_and_distinct_unsaved_confirm(self):
        raw=envelope();expected={**P,'id':DRAFT}
        preview=imp.preview(raw,validator)
        self.assertEqual(preview['noteCount'],1);self.assertFalse(preview['sourceAuthenticated']);self.assertFalse(preview['operatorAuthenticated'])
        self.assertNotIn('Private synthetic text',repr(preview));self.assertNotIn(COPY,repr(preview))
        result=imp.confirm(raw,preview['confirmationDigest'],True,validator,new_id=DRAFT)
        self.assertEqual(result['project'],expected);self.assertFalse(result['projectSaved'])
        self.assertEqual(P['id'],COPY)
    def test_invalid_or_changed_bytes_and_acknowledgement(self):
        raw=envelope();digest=imp.preview(raw,validator)['confirmationDigest']
        for bad in (raw[:-1],raw+b' ',b'BAD'+raw,raw.replace(b'Private',b'Changed')):
            with self.assertRaises(imp.ImportFault):imp.preview(bad,validator)
        other=envelope({**P,'projectNotes':[{'id':'note','frame':25,'text':'Other text'}]})
        with self.assertRaisesRegex(imp.ImportFault,'NOT_APPROVED'):imp.confirm(other,digest,True,validator,new_id=DRAFT)
        for ack in (False,1,'true'):
            with self.assertRaisesRegex(imp.ImportFault,'NOT_APPROVED'):imp.confirm(raw,digest,ack,validator,new_id=DRAFT)
        for collision in (COPY,'marker','note'):
            with self.assertRaises(imp.ImportFault):imp.confirm(raw,digest,True,validator,new_id=collision)
    def test_native_normalization_and_unknown_scope_refused(self):
        raw=envelope()
        with self.assertRaisesRegex(imp.ImportFault,'NATIVE_MISMATCH'):imp.preview(raw,lambda p,**kw:{**p,'name':'Changed'})
        def fault(*a,**kw):raise LookupError('private exception')
        with self.assertRaisesRegex(imp.ImportFault,'^PRIVATE_COPY_IMPORT_NATIVE_INVALID$'):imp.preview(raw,fault)
        def counterfeit(*a,**kw):raise imp.ImportFault('private path or text')
        with self.assertRaisesRegex(imp.ImportFault,'^PRIVATE_COPY_IMPORT_NATIVE_INVALID$') as exc:imp.preview(raw,counterfeit)
        self.assertNotIn('private path',str(exc.exception))
        for p in ({**P,'unknown':{}},{**P,'clips':[{}]},{**P,'projectNotes':[]}):
            with self.assertRaises(imp.ImportFault):imp.preview(envelope(p),validator)
