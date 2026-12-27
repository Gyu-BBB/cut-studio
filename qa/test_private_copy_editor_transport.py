"""Prepared transport tests; no actual HTTP/browser/runtime."""
import base64,json,unittest
from unittest.mock import patch
from uuid import UUID
import private_copy_editor_transport as t
import approved_private_project_copy as private
from qa.test_private_copy_native_import import envelope,validator,P

def request(raw=envelope(),**extra):
    return json.dumps({'profile':t.PROFILE,'envelopeBase64':base64.b64encode(raw).decode(),**extra}).encode()

class Transport(unittest.TestCase):
    def test_preview_no_id_lookup_and_exact_confirm(self):
        seen=[]
        def available(i):seen.append(i);return True
        r=t.dispatch(request(),validator,available,confirmed=False)
        self.assertEqual(seen,[]);self.assertFalse(r['operatorAuthenticated'])
        with patch('private_copy_editor_transport.uuid4',return_value=UUID(hex='d'*32)):
            q=t.dispatch(request(confirmationDigest=r['confirmationDigest'],acknowledged=True,activeProjectId='active'),validator,available,confirmed=True)
        draft=base64.b64decode(q['draftBase64'],validate=True);self.assertEqual(draft,private.canonical({**P,'id':'d'*32}));self.assertEqual(q['draftSha256'],private.sha(draft));self.assertNotIn('project',q);self.assertEqual(seen,['d'*32]*2)
        self.assertFalse(q['projectSaved']);self.assertFalse(q['idReserved'])
    def test_refuses_stale_bad_acks_and_collision(self):
        r=t.dispatch(request(),validator,None,confirmed=False)
        good={'confirmationDigest':r['confirmationDigest'],'acknowledged':True,'activeProjectId':'active'}
        for bad in ({**good,'acknowledged':False},{**good,'confirmationDigest':'0'*64},{**good,'activeProjectId':'d'*32},{**good,'activeProjectId':'../bad'}):
            with patch('private_copy_editor_transport.uuid4',return_value=UUID(hex='d'*32)):
                with self.assertRaisesRegex(ValueError,'^PRIVATE_COPY_EDITOR_REFUSED$'):t.dispatch(request(**bad),validator,lambda _:True,confirmed=True)
        with self.assertRaisesRegex(ValueError,'^PRIVATE_COPY_EDITOR_REFUSED$'):t.dispatch(request(**good),validator,lambda _:False,confirmed=True)
        with self.assertRaisesRegex(ValueError,'^PRIVATE_COPY_EDITOR_REFUSED$'):t.dispatch(request(raw=envelope()+b' ',**good),validator,lambda _:True,confirmed=True)
    def test_static_registration(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        self.assertIn("'private-copy-envelope.js'",(root/'server.py').read_text())
        self.assertIn('/private-copy-envelope.js',(root/'static/index.html').read_text())
        self.assertIn('CutStudioPrivateCopyEnvelope?.mount',(root/'static/exchange.js').read_text())
        ui=(root/'static/private-copy-envelope.js').read_text()
        self.assertIn('equal(p,{...j.original,id:p.id})',ui)
        self.assertIn('exactDraftBytes(j.payload,j.original.id,p.id,bytes)',ui)
        self.assertIn('URL.createObjectURL',ui)
        for forbidden in ('openUnsavedProject','loadProject','/api/save','safeToChange'):
            self.assertNotIn(forbidden,ui)
