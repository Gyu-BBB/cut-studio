"""Explicit authored project metadata; no source metadata or automatic identity."""
import json
import unicodedata

BAD='프로젝트 메타데이터 형식이나 길이가 올바르지 않아요.'
SCOPE='작성자 메타데이터를 포함하려면 일반 MP4 또는 MOV 합성 출력을 선택하세요.'
VERIFY='출력 메타데이터가 일치하지 않아 파일을 저장하지 않았어요.'
KEYS=('author','description','copyright')
LIMITS={'author':(120,480),'description':(600,2400),'copyright':(120,480)}
MOV_FORMATS=frozenset(('mp4','hevc','prores422','prores4444Alpha'))


def normalize(value):
    """Sparse canonical object; empty fields are removed; unknown fields refused."""
    if type(value)is not dict or not value.keys()<=set(KEYS)|{'includeInExport'}:
        raise ValueError(BAD)
    enabled=value.get('includeInExport',False)
    if type(enabled)is not bool:raise ValueError(BAD)
    out={}
    for key in KEYS:
        if key not in value:continue
        text=value[key];chars,bytes_=LIMITS[key]
        if type(text)is not str or len(text)>chars:raise ValueError(BAD)
        if not text:continue
        if not text.strip() or any((unicodedata.category(c).startswith('C') or unicodedata.category(c) in ('Zl','Zp'))
                                   and not (key=='description' and c=='\n') for c in text):
            raise ValueError(BAD)
        if len(text.encode('utf8'))>bytes_:raise ValueError(BAD)
        out[key]=text
    if not out:
        if enabled:raise ValueError(BAD)
        return {}
    out['includeInExport']=enabled
    return out


def selected(project):
    meta=normalize(project['projectMetadata']) if 'projectMetadata' in project else {}
    return {k:meta[k] for k in KEYS if meta.get('includeInExport') and k in meta}


def require_standard(project,*,isolated=False,special=False):
    if selected(project) and (isolated or special):raise ValueError(SCOPE)


def mux_args(project,format_):
    # Each fixed key=value is a single argv element. No shell, filter
    # expression, filename, option key or response file from user text.
    tags=selected(project)
    if not tags or format_ not in MOV_FORMATS:return ()
    return ('-map_metadata','-1','-movflags','+use_metadata_tags',
            *(item for key in KEYS if key in tags for item in ('-metadata:g',key+'='+tags[key])))


def probe_args(ffprobe,path):
    # Fixed own staged MOV/MP4 only. Read back only the three authored tags.
    return [ffprobe,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0',
            '-show_entries','format_tags=author,description,copyright','-of','json',str(path)]


def verify(raw,project):
    """Refuse mismatches, omitted tags, or unrequested authored keys."""
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):raise ValueError(VERIFY)
        return result
    def bad_constant(_):raise ValueError(VERIFY)
    try:
        if type(raw)is not bytes or not 0<len(raw)<=16384:raise ValueError(VERIFY)
        data=json.loads(raw,object_pairs_hook=unique,parse_constant=bad_constant)
        expected=selected(project)
        if (not expected or type(data)is not dict or data.keys()!={'format'}
            or type(data['format'])is not dict or data['format'].keys()!={'tags'}
            or type(data['format']['tags'])is not dict or data['format']['tags']!=expected):
            raise ValueError(VERIFY)
    except (ValueError,UnicodeError,TypeError,RecursionError):raise ValueError(VERIFY) from None
