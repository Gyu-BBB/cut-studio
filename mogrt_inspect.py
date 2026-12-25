"""Read only the bounded definition.json of a known MOGRT manifest family."""
import io
import json
import math
import re
import stat
import zipfile
import zlib

MAX_BYTES = 16 * 1024**2
MAX_DEFINITION = 128 * 1024
MAX_DECLARED = 64 * 1024**2
WARNING = 'MOGRT 정의를 확인할 수 없어요. 지원되는 Adobe After Effects 템플릿 메타데이터만 읽습니다.'


def reject():
    raise ValueError(WARNING)


def unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            reject()
        data[key] = value
    return data


def string(value, limit=100):
    if not isinstance(value, str) or len(value) > limit:
        reject()
    if any((ord(c) < 32 and c not in '\t\n\r') or 0xd800 <= ord(c) <= 0xdfff for c in value):
        reject()
    return value


def localized_rows(value, limit):
    if type(value) is not dict or type(rows := value.get('strDB')) is not list or not 1 <= len(rows) <= 32:
        reject()
    texts = {}
    for row in rows:
        if type(row) is not dict:
            reject()
        locale = string(row.get('localeString'), 24)
        if not re.fullmatch(r'[A-Za-z0-9_-]+', locale) or locale in texts:
            reject()
        texts[locale] = string(row.get('str'), limit)
    return texts


def localized(value, limit):
    texts=localized_rows(value,limit)
    return texts.get('en_US', next(iter(texts.values())))


def strings(values):
    if type(values) is not list or len(values) > 64:
        reject()
    return [string(v) for v in values]


def number(v):
    if type(v) not in (int, float) or not -1e9 <= v <= 1e9 or not math.isfinite(v):
        reject()
    return v


def inspect(raw,*,localized_values=False):
    if not (0 < len(raw) <= MAX_BYTES and raw.startswith(b'PK\x03\x04')):
        reject()
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            items = archive.infolist()
            names = [i.orig_filename for i in items]
            if (not 1 <= len(items) <= 32 or len(set(names)) != len(names)
                    or sum(i.file_size for i in items) > MAX_DECLARED):
                reject()
            # This confirmed family uses one root manifest and one opaque AE
            # project. Only the manifest bytes are loaded, never other members.
            if set(names) - {'definition.json', 'project.aegraphic', 'thumb.png'} or not {'definition.json', 'project.aegraphic'} <= set(names):
                reject()
            if any(i.is_dir() or stat.S_ISLNK(i.external_attr >> 16) or i.flag_bits & 1 for i in items):
                reject()
            member = archive.getinfo('definition.json')
            if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or not 1 <= member.file_size <= MAX_DEFINITION:
                reject()
            with archive.open(member) as stream:
                body = stream.read(MAX_DEFINITION + 1)
        if len(body) != member.file_size:
            reject()
        data = json.loads(body.decode('utf-8'), object_pairs_hook=unique, parse_constant=lambda _: reject())
    except (zipfile.BadZipFile, UnicodeError, OSError, EOFError, RuntimeError, RecursionError, zlib.error, NotImplementedError) as exc:
        raise ValueError(WARNING) from exc
    except ValueError as exc:
        raise ValueError(WARNING) from exc
    if type(data) is not dict or data.get('apiVersion') not in ('1.5','1.7') or data.get('authorApp') != 'aefx':
        reject()
    version = data['apiVersion']
    controls = data.get('clientControls')
    if type(controls) is not list or len(controls) > 64:
        reject()
    rows, ids = [], set()
    for row in controls:
        if type(row) is not dict or type(k := row.get('type')) is not int or not 0 <= k <= 255:
            reject()
        control_id = string(row.get('id'), 64)
        if not control_id or control_id in ids:
            reject()
        ids.add(control_id)
        name = localized(row.get('uiName'), 160)
        if k == 6:
            texts=localized_rows(row.get('value'),8192)
            default='en_US' if 'en_US' in texts else next(iter(texts))
            item={'label':name,'type':k,'kind':'text','value':texts[default]}
            if localized_values:
                item.update(defaultLocale=default,localizations=[{'locale':locale,'text':text} for locale,text in texts.items()])
            rows.append(item)
        elif k == 4 and version == '1.7':
            raw_value=row.get('value')
            if type(raw_value) is not list or len(raw_value)!=4:
                reject()
            rgba=[number(component) for component in raw_value]
            if any(not 0<=v<=1 for v in rgba):
                reject()
            swatch='#'+''.join(f'{int(v*255+.5):02x}' for v in rgba[:3])
            rows.append({'label':name,'type':k,'kind':'declared-color','rgba':rgba,'swatch':swatch})
        elif k == 2:
            low, high, value = (number(row.get(key)) for key in ('min', 'max', 'value'))
            if not low <= value <= high:
                reject()
            rows.append({'label': name, 'type': k, 'kind': 'slider', 'value': value, 'min': low, 'max': high})
        else:
            rows.append({'label': name, 'type': k, 'kind': 'unsupported'})
    fonts = data.get('usedFontsLocalized')
    if type(fonts) is not dict or len(fonts) > 32:
        reject()
    return {
        'name': string(data.get('capsuleName'), 160), 'apiVersion': version, 'controls': rows,
        'fonts': sorted({label for ln, labels in fonts.items() if string(ln, 24) for label in strings(labels)}),
        'effects': strings(data.get('usedEffects')), 'fileTypes': strings(data.get('usedFileTypes')),
        'renderers': strings(data.get('usedCompRenderers')), 'mode': 'metadata-only',
    }
