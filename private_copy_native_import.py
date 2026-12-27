"""Internal exact private-copy envelope to a fresh UNSAVED native draft.

No path, file access, registry lookup/write or transport. The envelope digest
checks integrity only, never authenticates an operator or source. The caller
must be an explicitly authorized local workflow and provide the native
validator and a fresh opaque draft identity; ordinary save is separate.
"""
import json
from uuid import uuid4

import approved_private_project_copy as private
import project_notes
import shared_add_note_command as notes

PROFILE='cut-studio-private-copy-unsaved-v1'
MAX_ENVELOPE=private.MAX_BYTES+len(private.MAGIC)+65

class ImportFault(ValueError):pass


def need(ok,code='PRIVATE_COPY_IMPORT_INVALID'):
    if not ok:raise ImportFault(code)


def parse(raw):
    """Verify the exact full non-native envelope; reject truncation/trailing bytes."""
    need(type(raw) is bytes and len(private.MAGIC)+65<len(raw)<=MAX_ENVELOPE and raw.startswith(private.MAGIC))
    head=len(private.MAGIC);digest=raw[head:head+64];payload=raw[head+65:]
    need(raw[head+64:head+65]==b'\n')
    try:
        text=digest.decode('ascii','strict');need(private.HEX.fullmatch(text) and private.sha(payload)==text)
        project=notes.read(payload,private.MAX_BYTES)
        need(type(project) is dict and private.canonical(project)==payload)
        notes.scope(project)
        # The initial producer always appends one note to its private copy.
        need(type(project.get('projectNotes')) is list and 1<=len(project['projectNotes'])<=project_notes.MAX_NOTES)
    except ImportFault:raise
    except (ValueError,UnicodeError,TypeError,KeyError,OverflowError,RecursionError):raise ImportFault('PRIVATE_COPY_IMPORT_INVALID') from None
    return project,text


def native_exact(project,validate):
    """Call trusted already-selected native validator without media access."""
    need(callable(validate))
    try:
        before=private.canonical(project)
        detached=json.loads(before)
    except Exception:raise ImportFault('PRIVATE_COPY_IMPORT_NATIVE_INVALID') from None
    # A trusted callback may nonetheless raise any exception subtype. Never
    # forward its error, even if it happens to use our own ImportFault class.
    try:normalized=validate(detached,isolated_assets={})
    except Exception:raise ImportFault('PRIVATE_COPY_IMPORT_NATIVE_INVALID') from None
    try:
        normalized_bytes=private.canonical(normalized) if type(normalized) is dict else None
        current_bytes=private.canonical(project)
    except Exception:raise ImportFault('PRIVATE_COPY_IMPORT_NATIVE_INVALID') from None
    # Our own fixed mismatch condition is distinct from foreign exceptions.
    need(normalized_bytes==before and current_bytes==before,'PRIVATE_COPY_IMPORT_NATIVE_MISMATCH')
    return json.loads(before)


def _preview(raw,validate):
    project,payload_sha=parse(raw)
    normalized=native_exact(project,validate)
    digest=private.sha(private.canonical({'profile':PROFILE,'envelopeSha256':private.sha(raw),'payloadSha256':payload_sha}))
    return normalized,{'profile':PROFILE,'confirmationDigest':digest,'fps':normalized['fps'],'noteCount':len(normalized['projectNotes']),
                       'nativeGraphExact':True,'approvalRequired':True,'sourceAuthenticated':False,'operatorAuthenticated':False,
                       'noteTextReturned':False,'projectSaved':False}


def preview(raw,validate):
    """Redacted pure proposal, not authorization."""
    _,receipt=_preview(raw,validate)
    return receipt


def confirm(raw,confirmation,acknowledged,validate,*,new_id=None):
    """Recheck exact bytes + native graph; local caller receives unsaved draft.

    `acknowledged` describes explicit synthetic/operator consent, not an
    authenticated approval mechanism. New ID is a trusted host choice or
    generated here; no existence check or native save is performed. No old
    ID is carried into the draft, and an ordinary save needs its own policy.
    """
    need(type(acknowledged) is bool and acknowledged is True and type(confirmation) is str and private.HEX.fullmatch(confirmation),'PRIVATE_COPY_IMPORT_NOT_APPROVED')
    project,receipt=_preview(raw,validate)
    need(confirmation==receipt['confirmationDigest'],'PRIVATE_COPY_IMPORT_NOT_APPROVED')
    reserved,_=notes.scope(project)
    new_id=uuid4().hex if new_id is None else new_id
    need(type(new_id) is str and private.ID.fullmatch(new_id) and new_id not in reserved,'PRIVATE_COPY_IMPORT_ID_CONFLICT')
    draft=native_exact({**project,'id':new_id},validate)
    # New draft is intentionally private local data; do not call this via a
    # generic MCP/remote tool or expose/print its note text in a receipt.
    return {'profile':PROFILE,'project':draft,'projectSaved':False,'sourceAuthenticated':False,'operatorAuthenticated':False}
