#!/usr/bin/env python3
"""Opt-in Cut Studio MCP read server using the official stdio transport."""
import argparse
import logging
import sys
from typing import Annotated, Literal
from typing_extensions import TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from mcp_read_store import ProjectStore, ReadFault

ProjectId=Annotated[str,Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9_-]{1,64}$',strict=True)]
Revision=Annotated[str,Field(min_length=71,max_length=71,pattern=r'^sha256:[a-f0-9]{64}$',strict=True)]
ListLimit=Annotated[int,Field(ge=1,le=25,strict=True)]
ClipLimit=Annotated[int,Field(ge=1,le=100,strict=True)]
ClipOffset=Annotated[int,Field(ge=0,le=180,strict=True)]
Frame=Annotated[int,Field(ge=0,le=108000,strict=True)]

class ProjectSummary(TypedDict):
    projectId: str
    revision: str
    width: int
    height: int
    fps: int
    durationFrames: int
    trackCount: int
    clipCount: int
    videoClipCount: int
    audioClipCount: int
    imageClipCount: int
    textClipCount: int

class ProjectPage(TypedDict):
    schemaVersion: Literal[1]
    items: list[ProjectSummary]
    nextAfterProjectId: str | None
    skippedInvalid: int

class TimelineRange(TypedDict):
    startFrame: int
    endFrameExclusive: int

class Track(TypedDict):
    trackId: str
    type: Literal['audio','visual']
    muted: bool
    locked: bool

class Clip(TypedDict):
    clipId: str
    trackId: str
    kind: Literal['video','audio','image','text']
    startFrame: int
    endFrameExclusive: int
    durationFrames: int
    sourceInFrame: int

class Timeline(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    width: int
    height: int
    durationFrames: int
    range: TimelineRange
    tracks: list[Track]
    clips: list[Clip]
    totalClipsInRange: int
    nextOffset: int | None

class PreviewRow(TypedDict):
    role: Literal['original','left','right']
    clipId: str | None
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int

class SplitPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['split_preview']
    projectId: str
    revision: str
    clipId: str
    atFrame: int
    fps: int
    before: PreviewRow
    changes: list[PreviewRow]

def create_server(store:ProjectStore):
    server=MCPServer('Cut Studio Read Only',version='1.0',log_level=None,
        instructions='Read approved local Cut Studio project IDs. Tools return only technical timeline metadata, not names, media, or project contents.')
    safety=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)

    @server.tool(annotations=safety)
    def list_projects(limit:ListLimit=10,after_project_id:ProjectId|None=None)->ProjectPage:
        """List a bounded page of saved projects in lexical project-ID order. No titles or files."""
        try:return store.list_projects(limit,after_project_id)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_timeline(project_id:ProjectId,start_frame:Frame=0,end_frame_exclusive:Frame|None=None,
                     limit:ClipLimit=50,offset:ClipOffset=0,expected_revision:Revision|None=None)->Timeline:
        """Read saved tracks and time windows. Frames are zero-based and ranges are [start, end)."""
        try:return store.get_timeline(project_id,start_frame,end_frame_exclusive,limit,offset,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def preview_split(project_id:ProjectId,clip_id:ProjectId,at_frame:Frame,
                      expected_revision:Revision)->SplitPreview:
        """Preview a guarded split of saved local media. Does not write or apply an edit."""
        try:result=store.preview_split(project_id,clip_id,at_frame,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
        if not result['ok']:
            error=result['error']  # Fixed, non-sensitive planner contract.
            raise ToolError(error['code']+': '+error['message'])
        return result

    return server

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',required=True,help='Absolute, operator-selected Cut Studio data directory (not projects itself).')
    args=parser.parse_args()
    logging.basicConfig(stream=sys.stderr,level=logging.WARNING,force=True)
    try:store=ProjectStore(args.data_root)
    except ReadFault:
        print('Cut Studio MCP: PROJECT_ROOT_UNAVAILABLE',file=sys.stderr)
        return 2
    try:create_server(store).run(transport='stdio')
    finally:store.close()
    return 0

if __name__=='__main__':
    raise SystemExit(main())
