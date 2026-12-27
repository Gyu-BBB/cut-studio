"""Prepared pure command contract, no actual runtime/transport."""
import unittest
from unittest.mock import patch
import approved_private_project_copy as private
import project_notes
import shared_note_marker_command as marker
import shared_add_note_command as add
from qa.test_shared_add_note_command import P, SOURCE, COPY, request, EDIT

EDIT_MARKER={'action':'marker','noteId':'prior-note','markerId':'new-marker','label':'Existing private'}

def args(p=P,edit=EDIT_MARKER,copy=COPY):
    return private.canonical(p),private.canonical(request(p,edit,copy))

class NoteMarker(unittest.TestCase):
    def test_exact_editor_domain_full_graph_and_redaction(self):
        with patch.object(project_notes,'plan',wraps=project_notes.plan) as common:
            plan=marker.prepare(*args());common.assert_called_once()
        expected={**P,'id':COPY,'markers':[P['markers'][0],{'id':'new-marker','name':'Existing private','time':.2}]}
        payload=private.canonical(expected);sha=private.sha(payload)
        digest=private.sha(private.canonical({'kind':'private-note-marker-v1','request':request(P,EDIT_MARKER),'payloadSha256':sha}))
        self.assertEqual(plan.payload,payload)
        self.assertEqual(plan.publisher_approval(),(SOURCE,request(P,EDIT_MARKER)['expectedRevision'],COPY,sha))
        self.assertEqual(plan.receipt(),{'kind':'private_note_marker_preview','confirmationDigest':digest,'fps':25,'frame':5,'markerCountBefore':1,'markerCountAfter':2,'approvalRequired':True,'nativeProjectRegistered':False,'sourceWritten':False,'noteTextReturned':False,'markerLabelReturned':False})
        self.assertEqual(P['markers'],[{'id':'marker','name':'Keep marker','time':1}])
        for value in ('Existing private','prior-note','new-marker',SOURCE,COPY):
            self.assertNotIn(value,repr(plan));self.assertNotIn(value,repr(plan.receipt()))
    def test_supported_clocks_exact_frame_and_capacity(self):
        for fps in (24,25,30,50,60):
            p={**P,'fps':fps,'projectNotes':[{'id':'prior-note','frame':101,'text':'Existing private'}]}
            q=marker.prepare(*args(p));self.assertEqual(q.anchor,101)
            self.assertEqual(q.payload,private.canonical({**p,'id':COPY,'markers':p['markers']+[{'id':'new-marker','name':'Existing private','time':101/fps}]}))
        almost={**P,'markers':[{'id':f'm{i}','name':'Keep','time':i} for i in range(99)]}
        self.assertEqual(marker.prepare(*args(almost)).receipt()['markerCountAfter'],100)
        full={**almost,'markers':almost['markers']+[{'id':'m99','name':'Keep','time':99}]}
        with self.assertRaises(marker.MarkerCommandFault):marker.prepare(*args(full))
    def test_refusals_scope_and_cross_family(self):
        for edit in (EDIT,{**EDIT_MARKER,'label':'Unknown wording'},{**EDIT_MARKER,'label':'Existing private '},
                     {**EDIT_MARKER,'label':'Existing/private'},{**EDIT_MARKER,'noteId':'marker'},
                     {**EDIT_MARKER,'markerId':'visual'},{**EDIT_MARKER,'markerId':'prior-note'},
                     {**EDIT_MARKER,'markerId':COPY},{**EDIT_MARKER,'frame':1}):
            with self.assertRaises(marker.MarkerCommandFault):marker.prepare(*args(edit=edit))
        with self.assertRaises(marker.MarkerCommandFault):marker.prepare(*args(copy=SOURCE))
        with self.assertRaises(marker.MarkerCommandFault):marker.prepare(*args({**P,'clipGroups':[]}))
        with self.assertRaises(marker.MarkerCommandFault):marker.prepare(private.canonical({**P,'name':'Changed'}),args()[1])
    def test_separate_approval_no_publication_on_mismatch(self):
        q=marker.prepare(*args());pub=object.__new__(private.PrivateCopyPublisher)
        old=add.prepare(*args(edit=EDIT))
        with patch.object(private.PrivateCopyPublisher,'publish',return_value={'published':True}) as publish:
            for digest in ('0'*64,old.confirmation):
                with self.assertRaisesRegex(marker.MarkerCommandFault,'NOTE_MARKER_NOT_APPROVED'):marker.apply_approved(*args(),digest,pub,None)
            with self.assertRaisesRegex(marker.MarkerCommandFault,'NOTE_MARKER_NOT_APPROVED'):
                marker.apply_approved(*args(edit={**EDIT_MARKER,'label':'Existing'}),q.confirmation,pub,None)
            publish.assert_not_called()
            callback=lambda:request(P,EDIT_MARKER)['expectedRevision']
            self.assertEqual(marker.apply_approved(*args(),q.confirmation,pub,callback),{'published':True,'command':'create_marker_from_note','noteTextReturned':False,'markerLabelReturned':False})
            publish.assert_called_once_with(q.publisher_approval(),q.payload,callback)
