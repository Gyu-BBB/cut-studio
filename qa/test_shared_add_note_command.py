"""Prepared pure domain and private publication contract tests, not executed."""
import json
import unittest
from unittest.mock import patch
import approved_private_project_copy as private
import project_notes
import shared_add_note_command as cmd

SOURCE='a'*32; COPY='b'*32
P={'version':1,'id':SOURCE,'name':'Fixed project','width':720,'height':720,'fps':25,'tracks':[{'id':'visual','name':'Visual','type':'visual'}],
   'assets':[],'clips':[],'markers':[{'id':'marker','name':'Keep marker','time':1}], 'exportRange':{},
   'projectNotes':[{'id':'prior-note','frame':5,'text':'Existing private'}], 'projectMetadata':{'author':'Fixed author','includeInExport':False}}
EDIT={'action':'add','note':{'id':'added-note','frame':50,'text':'Private text'}}
def request(p=P,edit=EDIT,copy=COPY):return {'sourceId':SOURCE,'expectedRevision':'sha256:'+private.sha(private.canonical(p)),'copyId':copy,'edit':edit}
def plan(p=P,r=None):return cmd.prepare(private.canonical(p),private.canonical(request(p) if r is None else r))

class SharedNote(unittest.TestCase):
    def test_exact_actual_ui_planner_and_redaction(self):
        ui=project_notes.plan({'fps':25,'notes':P['projectNotes'],'markerIds':['marker'],'edit':EDIT},marker_name=None)
        with patch.object(project_notes,'plan',wraps=project_notes.plan) as common:
            proposed=plan();common.assert_called_once()
        expected={**P,'id':COPY,'projectNotes':ui['notes']}
        self.assertEqual(proposed.payload,private.canonical(expected))
        self.assertEqual(proposed.receipt()['noteCountAfter'],2)
        self.assertNotIn('Private text',repr(proposed));self.assertNotIn('Existing private',repr(proposed.receipt()))
        self.assertEqual(P['projectNotes'],[{'id':'prior-note','frame':5,'text':'Existing private'}])
        changed=plan(r=request(edit={'action':'add','note':{**EDIT['note'],'text':'Different'}}))
        self.assertNotEqual(proposed.confirmation,changed.confirmation)
    def test_unknown_scope_and_conflicts(self):
        for p in ( {**P,'version':2},{**P,'clipGroups':[]},{**P,'unknown':{}},{**P,'assets':[{}]}, {**P,'clips':[{}]}, {**P,'projectNotes':[{'id':'marker','frame':0,'text':'Collision'}]} ):
            with self.assertRaises(cmd.NoteCommandFault):plan(p)
        for edit in ({**EDIT,'note':{**EDIT['note'],'id':'marker'}},{**EDIT,'note':{**EDIT['note'],'id':'prior-note'}},{**EDIT,'note':{**EDIT['note'],'frame':45001}},{**EDIT,'note':{**EDIT['note'],'text':'x'*501}}):
            with self.assertRaises(cmd.NoteCommandFault):plan(r=request(edit=edit))
        with self.assertRaises(cmd.NoteCommandFault):plan(r=request(copy=SOURCE))
        full={**P,'projectNotes':[{'id':f'n{i}','frame':0,'text':'Full'} for i in range(50)]}
        with self.assertRaises(cmd.NoteCommandFault):plan(full)
    def test_stale_digest_and_bad_json_refused(self):
        with self.assertRaisesRegex(cmd.NoteCommandFault,'NOTE_COMMAND_REVISION_MISMATCH'):plan({**P,'name':'Changed project'},request())
        with self.assertRaises(cmd.NoteCommandFault):cmd.prepare(private.canonical(P),b'{"sourceId":"x","sourceId":"y"}')
        with self.assertRaisesRegex(cmd.NoteCommandFault,'NOTE_COMMAND_NOT_APPROVED'):
            cmd.apply_approved(private.canonical(P),private.canonical(request()),'0'*64,None,None)
