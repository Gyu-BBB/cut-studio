"""Read only one exact operator-approved saved project's anonymous note anchors."""
import json
import os
import stat

from mcp_read_store import (
    ID, MAX_BYTES, READ_FLAGS, REVISION, SUFFIX, ProjectStore, ReadFault, _snapshot,
    _pairs, _unknown_constant, snapshot_revision,
)
from project_notes import normalize as normalize_notes


def _approval(project_id, revision):
    return (type(project_id) is str and ID.fullmatch(project_id) is not None
            and type(revision) is str and REVISION.fullmatch(revision) is not None)


def _owned_directory(info):
    return (stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid()
            and not stat.S_IMODE(info.st_mode)&0o022)


def _owned_file(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid()
            and info.st_nlink==1 and not stat.S_IMODE(info.st_mode)&0o022
            and 0<info.st_size<=MAX_BYTES)


def _stamp(info):
    return (info.st_dev,info.st_ino,info.st_uid,info.st_mode,info.st_nlink,
            info.st_size,info.st_mtime_ns,info.st_ctime_ns)


class ApprovedProjectNoteLinksStore(ProjectStore):
    """Pin existing operator data root/project directory; no media or output FD."""

    def __init__(self,data_root,approval):
        if (type(approval) is not tuple or len(approval)!=2
                or not _approval(*approval)):
            raise ReadFault('INVALID_PROJECT_NOTE_LINKS_APPROVAL')
        super().__init__(data_root)
        try:
            if not _owned_directory(os.fstat(self._fd)):
                raise ReadFault('PROJECT_NOTE_LINKS_ROOT_NOT_OWNED')
        except (OSError,ReadFault):
            self.close()
            raise ReadFault('PROJECT_NOTE_LINKS_ROOT_NOT_OWNED') from None
        self._approval=approval

    def _approved_snapshot(self):
        """Read one held ordinary FD, using the existing native MCP snapshot parser.

        Stronger identity checks here are local to this new mode: the other
        project-reading modes and their behavior are unchanged.
        """
        if self._fd is None:
            raise ReadFault('PROJECT_NOTE_LINKS_UNAVAILABLE')
        ident,_=self._approval
        name=ident+SUFFIX
        try:
            directory=os.fstat(self._fd)
            if not _owned_directory(directory):
                raise ReadFault('PROJECT_NOTE_LINKS_ROOT_NOT_OWNED')
            fd=os.open(name,READ_FLAGS,dir_fd=self._fd)
            try:
                initial=os.fstat(fd)
                if not _owned_file(initial):
                    raise ReadFault('PROJECT_NOTE_LINKS_UNAVAILABLE')
                with os.fdopen(fd,'rb',closefd=False) as f:
                    raw=f.read(MAX_BYTES+1)
                final=os.fstat(fd)
                current=os.stat(name,dir_fd=self._fd,follow_symlinks=False)
                after_directory=os.fstat(self._fd)
                if (len(raw)!=initial.st_size or _stamp(initial)!=_stamp(final)
                        or _stamp(initial)!=_stamp(current)
                        or not _owned_directory(after_directory)
                        or (directory.st_dev,directory.st_ino)!=(after_directory.st_dev,after_directory.st_ino)):
                    raise ReadFault('PROJECT_NOTE_LINKS_SOURCE_CHANGED')
            finally:
                os.close(fd)
        except OSError:
            raise ReadFault('PROJECT_NOTE_LINKS_UNAVAILABLE') from None
        # The generic raw-project gate remains fail-closed for tagged projects.
        # This exclusive reader consumes only an already revision-approved
        # complete saved snapshot and projects anonymous coordinates locally.
        summary,_,_=_snapshot(raw,ident)
        if summary['revision']!=self._approval[1]:
            raise ReadFault('PROJECT_NOTE_LINKS_REVISION_MISMATCH')
        try:
            project=json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
            if snapshot_revision(project)!=summary['revision']:
                raise ReadFault('PROJECT_NOTE_LINKS_REVISION_MISMATCH')
            if 'assetTags' in project:
                from asset_tags import normalize as normalize_tags
                assets=project.get('assets')
                if type(assets) is not list or any(type(a) is not dict or 'id' not in a for a in assets):
                    raise ValueError('invalid tag scope')
                tags=normalize_tags(project['assetTags'],[a['id'] for a in assets])
                # Native saved shape omits empty metadata and never silently
                # normalizes malformed assignments or tag names.
                if not tags['tags'] or tags!=project['assetTags']:
                    raise ValueError('invalid tag scope')
            notes=normalize_notes(project.get('projectNotes',[]),summary['fps'])
        except (ValueError,TypeError,UnicodeError,RecursionError):
            raise ReadFault('INVALID_PROJECT_NOTE_LINKS') from None
        return summary,[row['frame'] for row in notes]

    def get_approved_project_note_links(self,project_id,expected_revision):
        if not _approval(project_id,expected_revision):
            raise ReadFault('INVALID_PROJECT_NOTE_LINKS_ARGUMENTS')
        if (project_id,expected_revision)!=self._approval:
            raise ReadFault('PROJECT_NOTE_LINKS_NOT_APPROVED')
        with self._lock:
            summary,frames=self._approved_snapshot()
            if summary['revision']!=expected_revision:
                raise ReadFault('PROJECT_NOTE_LINKS_REVISION_MISMATCH')
            # Preserve saved list order including separate notes at the same
            # frame. Never return the ID, text, paths, project name or note body.
            end=summary['durationFrames']
            return {'kind':'approved_project_note_links','fps':summary['fps'],
                    'lastClipEndFrameExclusive':end,'noteCount':len(frames),
                    'links':[{'ordinal':n,'frame':frame,
                              'afterLastClipEnd':frame>end}
                             for n,frame in enumerate(frames,1)],
                    'noteTextReturned':False,'mediaRead':False,'projectWritten':False}
