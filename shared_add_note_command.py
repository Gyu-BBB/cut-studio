"""Private typed Add/Update Note proposals; same native planner used by the UI.

No transport or registry route. Initial deliberately narrow no-media, empty
ordinary timeline. A later consumer must still prove native import/reopen.
"""
from dataclasses import dataclass, field
import json
import math
import re

import approved_private_project_copy as private
import project_authored_metadata
import project_notes

MAX_REQUEST = 4096
ROOT = {'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
OPTIONAL = {'projectNotes','projectMetadata'}
TRACK_REQUIRED = {'id','name','type'}
TRACK_OPTIONAL = {'muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget'}
# Conservative fixed profile; not a new general native schema validator.
PROFILES = {(720,720),(1280,720),(720,1280),(1920,1080),(1080,1920)}
ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,79}\Z')

class NoteCommandFault(ValueError):
    pass


def need(ok, code='NOTE_COMMAND_INVALID'):
    if not ok:raise NoteCommandFault(code)


def read(raw, cap):
    need(type(raw) is bytes and 0 < len(raw) <= cap)
    try:
        return json.loads(raw.decode('utf8','strict'), object_pairs_hook=private.pairs,
                          parse_constant=lambda _:need(False))
    except (ValueError, UnicodeError, RecursionError, TypeError):
        raise NoteCommandFault('NOTE_COMMAND_INVALID') from None


def name(v):
    return type(v) is str and LABEL.fullmatch(v) is not None and v.strip() == v


def ident(v):return type(v) is str and ID.fullmatch(v) is not None


def frame(v,fps):
    if type(v) not in (int,float):return False
    try:return math.isfinite(v) and 0<=v<=1800 and abs(v*fps-round(v*fps))<1e-6
    except OverflowError:return False


def scope(p):
    need(type(p) is dict and ROOT<=set(p)<=ROOT|OPTIONAL and type(p['version']) is int and p['version']==1
         and type(p['id']) is str and private.ID.fullmatch(p['id']) and name(p['name'])
         and type(p['width']) is int and type(p['height']) is int and (p['width'],p['height']) in PROFILES
         and type(p['fps']) is int and p['fps'] in project_notes.FPS
         and type(p['assets']) is list and not p['assets'] and type(p['clips']) is list and not p['clips'], 'NOTE_COMMAND_SCOPE')
    fps=p['fps'];tracks=p['tracks'];markers=p['markers'];bounds=p['exportRange']
    need(type(tracks) is list and 1<=len(tracks)<=16 and type(markers) is list and len(markers)<=project_notes.MAX_MARKERS
         and type(bounds) is dict and set(bounds)<={'in','out'} and all(frame(v,fps) for v in bounds.values()),'NOTE_COMMAND_SCOPE')
    reserved={p['id']}
    for t in tracks:
        need(type(t) is dict and TRACK_REQUIRED<=set(t)<=TRACK_REQUIRED|TRACK_OPTIONAL and ident(t['id']) and t['id'] not in reserved
             and name(t['name']) and type(t['type']) is str and t['type'] in ('visual','audio'),'NOTE_COMMAND_SCOPE')
        need(all(type(t[k]) is bool for k in ('muted','locked','syncRipple','audioSolo','editOff','insertTarget') if k in t),'NOTE_COMMAND_SCOPE')
        if 'audioGainDb' in t:
            need(type(t['audioGainDb']) in (int,float) and math.isfinite(t['audioGainDb']) and t['audioGainDb']==0,'NOTE_COMMAND_SCOPE')
        reserved.add(t['id'])
    for r in markers:
        need(type(r) is dict and set(r)=={'id','name','time'} and ident(r['id']) and r['id'] not in reserved
             and name(r['name']) and frame(r['time'],fps),'NOTE_COMMAND_SCOPE');reserved.add(r['id'])
    if 'projectMetadata' in p:
        meta=project_authored_metadata.normalize(p['projectMetadata']);need(meta and meta==p['projectMetadata'],'NOTE_COMMAND_SCOPE')
    notes=project_notes.normalize(p.get('projectNotes',[]),fps)
    for r in notes:
        need(r['id'] not in reserved,'NOTE_COMMAND_SCOPE');reserved.add(r['id'])
    return reserved,notes


@dataclass(frozen=True)
class Proposal:
    # Sensitive graph and note text never have a repr or public receipt field.
    source_id: str = field(repr=False)
    source_revision: str = field(repr=False)
    copy_id: str = field(repr=False)
    payload: bytes = field(repr=False)
    payload_sha: str = field(repr=False)
    confirmation: str = field(repr=False)
    fps: int
    anchor: int
    before_count: int
    action: str = 'add'

    def receipt(self):
        return {'kind':f'private_{self.action}_note_preview','confirmationDigest':self.confirmation,'fps':self.fps,
                'frame':self.anchor,'noteCountBefore':self.before_count,'noteCountAfter':self.before_count+(1 if self.action=='add' else 0),
                'approvalRequired':True,'nativeProjectRegistered':False,'noteTextReturned':False,'sourceWritten':False}

    def publisher_approval(self):return self.source_id,self.source_revision,self.copy_id,self.payload_sha


def _prepare(source_raw, request_raw, action):
    """Pure plan from exact read-captured source and operator-staged request.

    `project_notes.plan` is the actual UI HTTP native domain planner. Do not
    duplicate its note limits or ADD/UPDATE behavior. Here authority/scope checks are
    intentionally narrower, including cross-family ID collisions.
    """
    try:
        project=read(source_raw,private.MAX_BYTES);request=read(request_raw,MAX_REQUEST)
        need(type(request) is dict and set(request)=={'sourceId','expectedRevision','copyId','edit'})
        source,revision,copy_id=request['sourceId'],request['expectedRevision'],request['copyId']
        need(type(source) is str and private.ID.fullmatch(source) and type(revision) is str and private.REV.fullmatch(revision)
             and type(copy_id) is str and private.ID.fullmatch(copy_id))
        source_bytes=private.canonical(project)
        need(len(source_bytes)<=private.MAX_BYTES and type(project) is dict and project.get('id')==source
             and 'sha256:'+private.sha(source_bytes)==revision,'NOTE_COMMAND_REVISION_MISMATCH')
        reserved,notes=scope(project)
        edit=request['edit']
        need(type(edit) is dict and set(edit)=={'action','note'} and type(edit['action']) is str and edit['action']==action)
        need(type(edit['note']) is dict and ident(edit['note'].get('id'))
             and copy_id not in reserved and copy_id!=edit['note']['id'],'NOTE_COMMAND_ID_CONFLICT')
        if action=='add':
            need(edit['note']['id'] not in reserved,'NOTE_COMMAND_ID_CONFLICT')
        else:
            need(any(n['id']==edit['note']['id'] for n in notes),'NOTE_COMMAND_ID_CONFLICT')
        # This exact domain command is what the existing HTTP editor invokes.
        result=project_notes.plan({'fps':project['fps'],'notes':notes,'markerIds':[m['id'] for m in project['markers']],
                                   'edit':edit},marker_name=None)
        need(result['changed'] is True)
        copied={**project,'id':copy_id,'projectNotes':result['notes']}
        payload=private.canonical(copied);private.body(payload,source,copy_id)
        # Versioned confirmation binds source revision, typed command, new ID,
        # and exact full result digest; never authorizes a different payload.
        payload_sha=private.sha(payload)
        confirmation=private.sha(private.canonical({'kind':f'private-{action}-note-v1','request':request,'payloadSha256':payload_sha}))
        return Proposal(source,revision,copy_id,payload,payload_sha,confirmation,project['fps'],edit['note']['frame'],len(notes),action)
    except NoteCommandFault:raise
    except (ValueError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        raise NoteCommandFault('NOTE_COMMAND_INVALID') from None


def prepare(source_raw,request_raw):
    """Existing exact Add Note command; no UPDATE accepted here."""
    return _prepare(source_raw,request_raw,'add')


def prepare_update(source_raw,request_raw):
    """Update exactly one existing note, preserving its ID/list order/count."""
    return _prepare(source_raw,request_raw,'update')


def _apply(proposed,confirmation,publisher,current_revision):
    """Internal only: recompute exact plan, then invoke the held publisher.

    The operator, not the client, must supply confirmation and initialize the
    publisher with the approved tuple; no caller-controlled path or CLI text.
    A trusted caller must recapture the saved source, supply current_revision
    from its held descriptor checks and later independently verify/import the
    complete private envelope. No source reader, API or MCP route here.
    """
    need(type(confirmation) is str and private.HEX.fullmatch(confirmation) and confirmation==proposed.confirmation,
         'NOTE_COMMAND_NOT_APPROVED')
    need(type(publisher) is private.PrivateCopyPublisher,'NOTE_COMMAND_NOT_APPROVED')
    result=publisher.publish(proposed.publisher_approval(),proposed.payload,current_revision)
    return {**result,'noteTextReturned':False,'command':f'{proposed.action}_project_note'}


def apply_approved(source_raw,request_raw,confirmation,publisher,current_revision):
    """Existing exact Add Note private publisher contract."""
    return _apply(prepare(source_raw,request_raw),confirmation,publisher,current_revision)


def apply_update_approved(source_raw,request_raw,confirmation,publisher,current_revision):
    """Internal only; explicit separate digest and one-shot private copy."""
    return _apply(prepare_update(source_raw,request_raw),confirmation,publisher,current_revision)
