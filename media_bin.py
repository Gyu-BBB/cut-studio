"""Project-local collection metadata; never resolves or modifies a media path."""
import re
import unicodedata

MAX_FOLDERS=40
MAX_MEDIA=500
MAX_NAME=48
_ID=re.compile(r'^[A-Za-z0-9_-]{1,64}$')
_RESERVED={'all','unfiled'}

def folder_name(value):
    if not isinstance(value,str):return ''
    return ''.join(c for c in unicodedata.normalize('NFC',value).strip() if c.isprintable()).strip()[:MAX_NAME]

def normalize(value, asset_ids):
    if not isinstance(value,dict):return {}
    declared=value.get('folders')
    if not isinstance(declared,list):return {}
    folders={}
    names=set()
    for entry in declared[:MAX_FOLDERS]:
        if not isinstance(entry,dict):continue
        i=entry.get('id');name=folder_name(entry.get('name'))
        if (not isinstance(i,str) or not _ID.fullmatch(i) or i in _RESERVED or i in folders
            or not name or name.lower() in names):continue
        folders[i]={'id':i,'name':name}
        names.add(name.lower())
    if not folders:return {}
    assigned=value.get('assignments')
    if not isinstance(assigned,dict):assigned={}
    assignments={}
    # Iterate through already-validated media IDs, never supplied keys or filesystem paths.
    for index,aid in enumerate(asset_ids):
        if index>=MAX_MEDIA:break
        folder=assigned.get(aid)
        if isinstance(folder,str) and folder in folders:
            assignments[aid]=folder
    return {'folders':list(folders.values()),'assignments':assignments}
