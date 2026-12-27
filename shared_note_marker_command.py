"""Internal revision-bound marker from saved note; no transport or registry."""
from dataclasses import dataclass, field
import approved_private_project_copy as private
import shared_add_note_command as notes
import project_notes


class MarkerCommandFault(ValueError):
    pass


def need(ok,code='NOTE_MARKER_INVALID'):
    if not ok:
        raise MarkerCommandFault(code)


def marker_name(label):
    # Exact restricted subset unchanged by the editor's native slug:
    # ASCII alphanumeric first, then letters/digits/space/_/-, length <=80,
    # no trailing spaces. No new normalization or inferred wording.
    need(notes.name(label))
    return label


@dataclass(frozen=True)
class Proposal:
    source_id: str = field(repr=False)
    source_revision: str = field(repr=False)
    copy_id: str = field(repr=False)
    payload: bytes = field(repr=False)
    payload_sha: str = field(repr=False)
    confirmation: str = field(repr=False)
    fps: int
    anchor: int
    marker_count: int

    def receipt(self):
        return {'kind':'private_note_marker_preview','confirmationDigest':self.confirmation,
                'fps':self.fps,'frame':self.anchor,'markerCountBefore':self.marker_count,
                'markerCountAfter':self.marker_count+1,'approvalRequired':True,
                'nativeProjectRegistered':False,'sourceWritten':False,
                'noteTextReturned':False,'markerLabelReturned':False}

    def publisher_approval(self):
        return self.source_id,self.source_revision,self.copy_id,self.payload_sha


def prepare(source_raw,request_raw):
    """Use actual editor domain; copy only adds that planned marker and new ID."""
    try:
        project=notes.read(source_raw,private.MAX_BYTES)
        request=notes.read(request_raw,notes.MAX_REQUEST)
        need(type(request) is dict and set(request)=={'sourceId','expectedRevision','copyId','edit'})
        source,revision,copy_id=request['sourceId'],request['expectedRevision'],request['copyId']
        need(type(source) is str and private.ID.fullmatch(source) and
             type(revision) is str and private.REV.fullmatch(revision) and
             type(copy_id) is str and private.ID.fullmatch(copy_id))
        source_bytes=private.canonical(project)
        need(len(source_bytes)<=private.MAX_BYTES and type(project) is dict and project.get('id')==source
             and 'sha256:'+private.sha(source_bytes)==revision,'NOTE_MARKER_REVISION_MISMATCH')
        reserved,saved_notes=notes.scope(project)
        edit=request['edit']
        need(type(edit) is dict and set(edit)=={'action','noteId','markerId','label'}
             and type(edit['action']) is str and edit['action']=='marker'
             and notes.ident(edit['noteId']) and notes.ident(edit['markerId']) and notes.name(edit['label']))
        need(copy_id not in reserved and edit['markerId'] not in reserved
             and copy_id!=edit['markerId'],'NOTE_MARKER_ID_CONFLICT')
        selected=next((row for row in saved_notes if row['id']==edit['noteId']),None)
        need(selected is not None,'NOTE_MARKER_UNAVAILABLE')
        plan=project_notes.plan({'fps':project['fps'],'notes':saved_notes,
                    'markerIds':[m['id'] for m in project['markers']],'edit':edit},
                    marker_name=marker_name)
        expected={'id':edit['markerId'],'name':edit['label'],'time':selected['frame']/project['fps']}
        need(plan=={'notes':saved_notes,'changed':True,'marker':expected})
        copied={**project,'id':copy_id,'markers':project['markers']+[plan['marker']]}
        payload=private.canonical(copied)
        private.body(payload,source,copy_id)
        payload_sha=private.sha(payload)
        confirmation=private.sha(private.canonical({'kind':'private-note-marker-v1','request':request,
                                                     'payloadSha256':payload_sha}))
        return Proposal(source,revision,copy_id,payload,payload_sha,confirmation,project['fps'],
                        selected['frame'],len(project['markers']))
    except MarkerCommandFault:
        raise
    except (ValueError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        raise MarkerCommandFault('NOTE_MARKER_INVALID') from None


def apply_approved(source_raw,request_raw,confirmation,publisher,current_revision):
    """Local trusted caller supplies approval and held revision callback."""
    proposed=prepare(source_raw,request_raw)
    need(type(confirmation) is str and private.HEX.fullmatch(confirmation)
         and confirmation==proposed.confirmation and type(publisher) is private.PrivateCopyPublisher,
         'NOTE_MARKER_NOT_APPROVED')
    result=publisher.publish(proposed.publisher_approval(),proposed.payload,current_revision)
    return {**result,'command':'create_marker_from_note','noteTextReturned':False,'markerLabelReturned':False}
