"""Prepared pure Update/legacy Add tests; no runtime executed."""
import unittest
from unittest.mock import patch
import approved_private_project_copy as private
import project_notes
import shared_add_note_command as command
from qa.test_shared_add_note_command import P, SOURCE, COPY, EDIT, request

UPDATE={'action':'update','note':{'id':'prior-note','frame':75,'text':'Updated private note'}}
SECOND={'id':'second-note','frame':101,'text':'Retained private note'}

class SharedUpdate(unittest.TestCase):
    def raw(self,p,edit=UPDATE):
        return private.canonical(p),private.canonical(request(p,edit))
    def test_exact_existing_domain_and_update_preserves_order_count(self):
        p={**P,'projectNotes':P['projectNotes']+[SECOND]}
        with patch.object(project_notes,'plan',wraps=project_notes.plan) as domain:
            q=command.prepare_update(*self.raw(p));domain.assert_called_once()
        expected={**p,'id':COPY,'projectNotes':[UPDATE['note'],SECOND]}
        self.assertEqual(q.payload,private.canonical(expected))
        payload_sha=private.sha(private.canonical(expected))
        digest=private.sha(private.canonical({'kind':'private-update-note-v1','request':request(p,UPDATE),'payloadSha256':payload_sha}))
        self.assertEqual(q.confirmation,digest)
        self.assertEqual(q.publisher_approval(),(SOURCE,request(p,UPDATE)['expectedRevision'],COPY,payload_sha))
        self.assertEqual(q.receipt(),{'kind':'private_update_note_preview','confirmationDigest':digest,'fps':25,'frame':75,'noteCountBefore':2,'noteCountAfter':2,'approvalRequired':True,'nativeProjectRegistered':False,'noteTextReturned':False,'sourceWritten':False})
        self.assertEqual(p['projectNotes'],P['projectNotes']+[SECOND])
        for text in ('Updated private note','Retained private note','prior-note',SOURCE,COPY):
            self.assertNotIn(text,repr(q));self.assertNotIn(text,repr(q.receipt()))
    def test_full_capacity_update_and_exact_legacy_add(self):
        full={**P,'projectNotes':P['projectNotes']+[{'id':f'n{i}','frame':i,'text':'Keep'} for i in range(49)]}
        self.assertEqual(command.prepare_update(*self.raw(full)).receipt()['noteCountAfter'],50)
        prior=command.prepare(*self.raw(P,EDIT))
        payload=private.canonical({**P,'id':COPY,'projectNotes':P['projectNotes']+[EDIT['note']]})
        digest=private.sha(private.canonical({'kind':'private-add-note-v1','request':request(P),'payloadSha256':private.sha(payload)}))
        self.assertEqual(prior.payload,payload);self.assertEqual(prior.confirmation,digest)
        self.assertEqual(prior.receipt(),{'kind':'private_add_note_preview','confirmationDigest':digest,'fps':25,'frame':50,'noteCountBefore':1,'noteCountAfter':2,'approvalRequired':True,'nativeProjectRegistered':False,'noteTextReturned':False,'sourceWritten':False})
    def test_closed_refusals_and_different_action(self):
        for edit in (EDIT,{'action':'remove','noteId':'prior-note'},{**UPDATE,'note':{'id':'missing','frame':1,'text':'X'}},{**UPDATE,'note':P['projectNotes'][0]},{**UPDATE,'note':{**UPDATE['note'],'frame':True}},{**UPDATE,'note':{**UPDATE['note'],'text':'x'*501}}):
            with self.assertRaises(command.NoteCommandFault):command.prepare_update(*self.raw(P,edit))
        with self.assertRaises(command.NoteCommandFault):command.prepare(*self.raw(P))
        with self.assertRaises(command.NoteCommandFault):command.prepare_update(private.canonical({**P,'name':'Changed'}),self.raw(P)[1])
        with self.assertRaises(command.NoteCommandFault):command.prepare_update(*self.raw({**P,'clipGroups':[]}))
    def test_digest_binding_and_no_publish_on_wrong_approval(self):
        q=command.prepare_update(*self.raw(P))
        changed={**UPDATE,'note':{**UPDATE['note'],'text':'Changed'}}
        self.assertNotEqual(q.confirmation,command.prepare_update(*self.raw(P,changed)).confirmation)
        # Shared actual publisher type, publication method and callback mocked;
        # no filesystem, operator authentication or SDK is established here.
        pub=object.__new__(private.PrivateCopyPublisher)
        with patch.object(private.PrivateCopyPublisher,'publish',return_value={'published':True}) as publish:
            for digest in ('0'*64,command.prepare(*self.raw(P,EDIT)).confirmation):
                with self.assertRaisesRegex(command.NoteCommandFault,'NOTE_COMMAND_NOT_APPROVED'):
                    command.apply_update_approved(*self.raw(P),digest,pub,None)
            publish.assert_not_called()
            with self.assertRaisesRegex(command.NoteCommandFault,'NOTE_COMMAND_NOT_APPROVED'):
                command.apply_update_approved(*self.raw(P,changed),q.confirmation,pub,None)
            publish.assert_not_called()
            callback=lambda:request(P,UPDATE)['expectedRevision']
            self.assertEqual(command.apply_update_approved(*self.raw(P),q.confirmation,pub,callback),{'published':True,'noteTextReturned':False,'command':'update_project_note'})
            publish.assert_called_once_with(q.publisher_approval(),q.payload,callback)
