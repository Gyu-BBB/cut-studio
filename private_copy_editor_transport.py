"""Bounded local explicit private-envelope preview/confirm; no filesystem reads."""
import base64
import binascii
import json
from uuid import uuid4

import approved_private_project_copy as private
import private_copy_native_import as importer

MAX_REQUEST=4*((importer.MAX_ENVELOPE+2)//3)+1024
PROFILE=importer.PROFILE
ERROR='PRIVATE_COPY_EDITOR_REFUSED'


def dispatch(raw,validate,available,*,confirmed):
    """Trusted local server supplies native validator and fresh-ID availability.

    Integrity/digest and explicit acknowledgement are not authentication.
    No path, registry mutation, automatic save or ID reservation here.
    """
    try:
        if type(raw) is not bytes or not 0<len(raw)<=MAX_REQUEST or type(confirmed) is not bool:
            raise ValueError()
        request=json.loads(raw.decode('utf8','strict'),object_pairs_hook=private.pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        fields={'profile','envelopeBase64'}
        if confirmed:fields|={'confirmationDigest','acknowledged','activeProjectId'}
        if type(request) is not dict or set(request)!=fields or request['profile']!=PROFILE:
            raise ValueError()
        encoded=request['envelopeBase64']
        if type(encoded) is not str or not 0<len(encoded)<=4*((importer.MAX_ENVELOPE+2)//3):
            raise ValueError()
        envelope=base64.b64decode(encoded,validate=True)
        if base64.b64encode(envelope).decode('ascii')!=encoded or len(envelope)>importer.MAX_ENVELOPE:
            raise ValueError()
        if not confirmed:return importer.preview(envelope,validate)
        ack=request['acknowledged'];digest=request['confirmationDigest'];active=request['activeProjectId']
        if type(ack) is not bool or ack is not True or type(digest) is not str or not private.HEX.fullmatch(digest):
            raise ValueError()
        # Existing ordinary editor IDs may be hyphenated UUIDs.
        if type(active) is not str or not 1<=len(active)<=64 or not all(c in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in active):
            raise ValueError()
        fresh=uuid4().hex
        if fresh==active or available(fresh) is not True:raise ValueError()
        result=importer.confirm(envelope,digest,ack,validate,new_id=fresh)
        if available(fresh) is not True:raise ValueError()
        # Return exact canonical bytes for local download, never a graph for
        # installation in the active editor. Browser verifies full graph.
        draft=private.canonical(result['project'])
        if not 0<len(draft)<=private.MAX_BYTES:raise ValueError()
        return {k:v for k,v in result.items() if k!='project'}|{
            'confirmationDigest':digest,'idReserved':False,
            'draftBase64':base64.b64encode(draft).decode('ascii'),
            'draftSha256':private.sha(draft)}
    except Exception:
        raise ValueError(ERROR) from None
