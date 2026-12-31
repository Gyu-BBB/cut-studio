"""Project-local timestamped plain notes and a read-only edit planner."""
import json
import re
import unicodedata
from marker_placement import MAX_MARKERS, frame_bounds

FPS=(24,25,30,50,60)
MAX_SECONDS=1800
MAX_NOTES=50
MAX_TEXT=500
MAX_BODY=128*1024
_ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
_LINK=re.compile(r'(?<![0-9:])([0-9]{2}):([0-5][0-9]):([0-9]{2})(?![0-9:])')
ERROR='프로젝트 노트 내용 또는 시간 링크가 올바르지 않아요.'
LIMIT='프로젝트 노트는 50개까지 추가할 수 있어요.'
MARKER_LIMIT='마커는 100개까지 추가할 수 있어요.'
LABEL_ERROR='저장된 노트의 마커 이름으로 쓸 문구를 선택하세요. 한 줄의 80자까지 사용할 수 있어요.'


def _need(ok,error=ERROR):
    if not ok:raise ValueError(error)


def _id(value):
    return type(value) is str and _ID.fullmatch(value) is not None


def _fps(value):
    return type(value) is int and value in FPS


def _frame(fps,value):
    return type(value) is int and 0<=value<=fps*MAX_SECONDS


def _text(value):
    return (type(value) is str and 1<=len(value)<=MAX_TEXT and bool(value.strip())
            # Not str.isprintable(): it refuses joined emoji and characters newer than this Python.
            and all(c=='\n' or unicodedata.category(c) not in ('Cc','Cs','Zl','Zp') for c in value))


def links(text,fps):
    """Frames of the time codes (minutes:seconds:frames) written in a note."""
    found=[]
    for m in _LINK.finditer(text):
        frame=(int(m[1])*60+int(m[2]))*fps+int(m[3])
        if int(m[3])<fps and _frame(fps,frame):found.append(frame)
    return found


def normalize(value,fps):
    """Strict validate, preserving exact labels, text, link positions and order."""
    _need(_fps(fps) and type(value) is list and len(value)<=MAX_NOTES)
    result=[];seen=set()
    for row in value:
        _need(type(row) is dict and set(row)=={'id','frame','text'})
        _need(_id(row['id']) and row['id'] not in seen and _frame(fps,row['frame']) and _text(row['text']))
        seen.add(row['id'])
        result.append({k:row[k] for k in ('id','frame','text')})
    return result


def decode_request(raw):
    """Bounded JSON with no ambiguous duplicate keys."""
    _need(type(raw) is bytes and 0<len(raw)<=MAX_BODY)
    def pairs(rows):
        result={}
        for key,val in rows:
            _need(key not in result);result[key]=val
        return result
    try:return json.loads(raw.decode('utf-8','strict'),object_pairs_hook=pairs)
    except (ValueError,UnicodeError,RecursionError):raise ValueError(ERROR) from None


def plan(request,*,marker_name):
    """Pure plan for a supplied draft snapshot; caller owns revision/commit.

    Nothing is read from or written to storage. Marker label validation
    deliberately reuses the native marker slug policy supplied by the caller.
    The result never changes a track, clip, asset or existing marker.
    """
    _need(type(request) is dict and set(request)=={'fps','notes','markerIds','edit'})
    fps=request['fps'];notes=normalize(request['notes'],fps);ids=request['markerIds'];edit=request['edit']
    _need(type(ids) is list and len(ids)<=MAX_MARKERS and all(_id(i) for i in ids))
    _need(len(set(ids))==len(ids) and type(edit) is dict)
    action=edit.get('action')
    if action in ('add','update'):
        _need(set(edit)=={'action','note'})
        [note]=normalize([edit['note']],fps)
        index=next((i for i,n in enumerate(notes) if n['id']==note['id']),None)
        if action=='add':
            _need(len(notes)<MAX_NOTES,LIMIT);_need(index is None)
            return {'notes':notes+[note],'changed':True}
        _need(index is not None)
        if notes[index]==note:return {'notes':notes,'changed':False}
        notes[index]=note
        return {'notes':notes,'changed':True}
    if action=='remove':
        _need(set(edit)=={'action','noteId'} and _id(edit['noteId']))
        result=[n for n in notes if n['id']!=edit['noteId']]
        _need(len(result)==len(notes)-1)
        return {'notes':result,'changed':True}
    if action=='marker':
        _need(set(edit)-{'frame'}=={'action','noteId','markerId','label'} and _id(edit['noteId']) and _id(edit['markerId']))
        note=next((n for n in notes if n['id']==edit['noteId']),None)
        _need(note is not None and edit['markerId'] not in ids)
        # A time written in the note may place the marker instead of the note's own link.
        at=edit.get('frame',note['frame']);_need(_frame(fps,at) and at in (note['frame'],*links(note['text'],fps)))
        label=edit['label']
        _need(type(label) is str and 1<=len(label)<=80 and label.strip()==label
              and all(c.isprintable() for c in label) and label in note['text']
              and callable(marker_name),LABEL_ERROR)
        _need(marker_name(label)==label,LABEL_ERROR)
        error=frame_bounds(len(ids),fps,at,'plain')
        _need(error is None,MARKER_LIMIT if error=='MARKER_LIMIT' else ERROR)
        return {'notes':notes,'changed':True,'marker':{'id':edit['markerId'],'name':label,'time':at/fps}}
    raise ValueError(ERROR)
