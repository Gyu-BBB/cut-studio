"""Caption languages on the server.

Keeps the language, style and export choice of caption tracks in the project, draws only the chosen
languages into the picture and writes the others next to the finished export.  The file writer gives
the same text as ``static/caption-formats.js``; ``qa/test_caption_tracks_pure.py`` compares the two.
"""
import math
import re

import title_typography

FORMATS=('srt','vtt','sbv','ass')
OUTPUTS=('view','burn','file','both','off')
MAX_STYLES=32
MAX_LAYER=9999
TAG=re.compile(r'([a-z]{2,3})(?:-([a-z]{4}))?(?:-([a-z]{2}|[0-9]{3}))?((?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*)((?:-x(?:-[a-z0-9]{1,8})+)?)')
COLOR=re.compile(r'#[0-9A-Fa-f]{6}')
ASS_COLOR=re.compile(r'&H[0-9A-F]{8}')
ASS_NUMBER=re.compile(r'-?(?:0|[1-9][0-9]{0,4})(?:\.[0-9]{1,3})?')
STYLE_FIELDS=('Name','Fontname','Fontsize','PrimaryColour','SecondaryColour','OutlineColour','BackColour','Bold','Italic',
    'Underline','StrikeOut','ScaleX','ScaleY','Spacing','Angle','BorderStyle','Outline','Shadow','Alignment','MarginL','MarginR','MarginV','Encoding')
EVENT_FIELDS=('Layer','Start','End','Style','Name','MarginL','MarginR','MarginV','Effect','Text')
KEPT={'SecondaryColour':'&H000000FF','OutlineColour':'&H00000000','BackColour':'&H00000000','Bold':'0','Italic':'0','Underline':'0','StrikeOut':'0',
    'ScaleX':'100','ScaleY':'100','Spacing':'0','BorderStyle':'1','Outline':'0','Shadow':'0','MarginL':'0','MarginR':'0','MarginV':'0','Encoding':'1'}
CENTRED={'left':4,'center':5,'right':6}
INVALID='자막 언어 설정이 올바르지 않아요.'
INVALID_STYLE='자막 스타일이 올바르지 않아요.'


# -- Project fields ---------------------------------------------------------
def language_tag(value):
    """Canonical BCP 47 tag, or None."""
    text=value.strip().replace('_','-').lower() if isinstance(value,str) else ''
    m=TAG.fullmatch(text) if len(text)<=35 else None
    if not m:return None
    language,script,region,variants,private=m.groups()
    return language+('-'+script.capitalize() if script else '')+('-'+region.upper() if region else '')+variants+private


def is_name(value):
    return isinstance(value,str) and 0<len(value)<=64 and value==value.strip() and not re.search(r'[\x00-\x1f\x7f,]',value)


def normalize_track(value,track,context=None):
    if track.get('role')!='caption':return None
    if type(value) is not dict or not set(value)<={'language','style','output','format'}:raise ValueError(INVALID)
    language=language_tag(value.get('language'))
    style,output,form=value.get('style',''),value.get('output','view'),value.get('format','srt')
    if not language or style!='' and not is_name(style) or output not in OUTPUTS or form not in FORMATS:raise ValueError(INVALID)
    row={'language':language}
    if style:row['style']=style
    if output!='view':row['output']=output
    if form!='srt':row['format']=form
    return row


def is_number(value,low,high):
    return type(value) in (int,float) and math.isfinite(value) and low<=value<=high


def normalize_ass(value):
    if type(value) is not dict or not set(value)<={*KEPT,'Alignment','Fontname'}:raise ValueError(INVALID_STYLE)
    for key,text in value.items():
        if key=='Fontname':fits=is_name(text)
        else:
            pattern=ASS_COLOR if key.endswith('Colour') else re.compile('[1-9]') if key=='Alignment' else ASS_NUMBER
            fits=isinstance(text,str) and pattern.fullmatch(text) is not None
        if not fits:raise ValueError(INVALID_STYLE)
    return dict(value)


def normalize_style(value):
    needed={'name','fontFamily','fontSize','color','opacity','rotation','lineSpacing','x','y','textAlign'}
    if type(value) is not dict or not needed<=set(value)<=needed|{'ass'}:raise ValueError(INVALID_STYLE)
    if not (is_name(value['name']) and value['fontFamily']==title_typography.family_name(value['fontFamily'])
            and type(value['fontSize']) is int and 16<=value['fontSize']<=240
            and isinstance(value['color'],str) and COLOR.fullmatch(value['color'])
            and is_number(value['opacity'],0,1) and is_number(value['rotation'],-180,180)
            and type(value['lineSpacing']) is int and 0<=value['lineSpacing']<=120
            and is_number(value['x'],0,1) and is_number(value['y'],0,1) and value['textAlign'] in CENTRED):
        raise ValueError(INVALID_STYLE)
    row=dict(value)
    if 'ass' in row:row['ass']=normalize_ass(row['ass'])
    return row


def normalize_styles(value,context=None):
    if type(value) is not list or len(value)>MAX_STYLES:raise ValueError(INVALID_STYLE)
    rows=[normalize_style(row) for row in value]
    if len({row['name'] for row in rows})!=len(rows):raise ValueError(INVALID_STYLE)
    return rows


def normalize_clip_style(value,clip,context=None):
    if not is_name(value):raise ValueError(INVALID_STYLE)
    return value


def normalize_layer(value,clip,context=None):
    if type(value) is not int or not 0<=value<=MAX_LAYER:raise ValueError('자막 레이어 번호가 올바르지 않아요.')
    return value or None


# -- What the export does with each language ---------------------------------
def caption_tracks(project):
    return [track for track in project['tracks'] if track['type']=='visual' and track.get('role')=='caption']


def output_of(track):
    return (track.get('caption') or {}).get('output','view')


def prepare(project,options=None):
    """The renderer draws every track that is not muted, so the export choice becomes the mute state."""
    chosen={track['id']:output_of(track) not in ('burn','both') for track in caption_tracks(project) if output_of(track)!='view'}
    if all(track['muted'] is chosen.get(track['id'],track['muted']) for track in project['tracks']):return project
    return {**project,'tracks':[{**track,'muted':chosen.get(track['id'],track['muted'])} for track in project['tracks']]}


# -- Text geometry -----------------------------------------------------------
def line_count(text):
    return min(16,text.count('\n')+1)


def block_height(lines,look):
    return lines*look['fontSize']+(lines-1)*look['lineSpacing']


def unit(value):
    return math.floor(min(1,max(0,value))*1e6+.5)/1e6


def look_of(clip,project):
    keys=clip.get('motionKeys')
    start=keys[0] if keys else clip
    return {'fontFamily':clip['fontFamily'],'fontSize':max(9,math.floor(clip['fontSize']*clip['scale']+.5)),'color':clip['color'],
        'opacity':clip['opacity'],'rotation':clip['rotation'],'lineSpacing':clip['lineSpacing'],'x':start['x'],'y':start['y'],'textAlign':clip['textAlign']}


def plain_look(project):
    return {'fontFamily':title_typography.DEFAULT_FONT,'fontSize':max(24,math.floor(project['height']*.052+.5)),'color':'#ffffff','opacity':1,
        'rotation':0,'lineSpacing':8,'x':.5,'y':.83,'textAlign':'center'}


def centre(x,y,align,look,lines,size):
    side,half,angle=1-(align-1)//3,block_height(lines,look)/2,look['rotation']*math.pi/180
    return {'x':unit((x+side*half*math.sin(angle))/size['width']),'y':unit((y-side*half*math.cos(angle))/size['height']),
        'textAlign':('left','center','right')[(align-1)%3]}


def place(style,lines,size):
    ass=style.get('ass') or {}
    align=int(ass.get('Alignment','0'))
    if not align:return {'x':style['x'],'y':style['y'],'textAlign':style['textAlign']}
    left,right,edge=float(ass.get('MarginL','0')),size['width']-float(ass.get('MarginR','0')),float(ass.get('MarginV','0'))
    return centre((left,(left+right)/2,right)[(align-1)%3],(size['height']-edge,size['height']/2,edge)[(align-1)//3],align,style,lines,size)


def near(a,b,size):
    return abs(a['x']-b['x'])*size['width']<.5 and abs(a['y']-b['y'])*size['height']<.5 and a['textAlign']==b['textAlign']


def stack(rows,size,choose):
    """Walk the cues in time order like a caption player: automatic ones move away from each other."""
    taken=[]
    for row in rows:
        lines=line_count(row['text'])
        taken=[other for other in taken if other['end']>row['begin']]
        def settle(look):
            home=place(look,lines,size);half=block_height(lines,look)/2;start=home['y']*size['height'];down=home['y']<.5
            others=[other for other in taken if other['layer']==row['layer'] and other['begin']<row['end']]
            y=start
            while hit:=next((other for other in others if y-half<other['bottom']-.01 and y+half>other['top']+.01),None):
                y=hit['bottom']+half if down else hit['top']-half
            moved=y!=start and y-half>=0 and y+half<=size['height']
            return {'place':{**home,'y':unit(y/size['height'])} if moved else home,'half':half}
        at=choose(row,settle)
        if at:
            y=at['place']['y']*size['height']
            taken.append({'begin':row['begin'],'end':row['end'],'layer':row['layer'],'top':y-at['half'],'bottom':y+at['half']})


# -- File formats ------------------------------------------------------------
def frame_of(seconds,fps):
    return math.floor(seconds*fps+.5+1e-8)


def to_ms(frame,fps):
    return (frame*2000+fps)//(2*fps)


def to_cs(frame,fps):
    return (frame*200+fps)//(2*fps)


def stamp(total,hours,mark,digits):
    seconds,rest=divmod(total,10**digits)
    return f'{seconds//3600:0{hours}d}:{seconds//60%60:02d}:{seconds%60:02d}{mark}{rest:0{digits}d}'


def short(value):
    n=math.floor(abs(value)*1000+.5)
    fraction=f'{n%1000:03d}'.rstrip('0')
    return ('-' if value<0 and n else '')+str(n//1000)+('.'+fraction if fraction else '')


def solid(text):
    return '\n'.join(line if line.strip() else '\u00a0' for line in text.split('\n'))


def rows_of(project,track,region):
    rows=[]
    for clip in project['clips']:
        if clip['trackId']!=track['id'] or clip['kind']!='text' or not clip['text'].strip():continue
        begin=frame_of(clip['start'],project['fps']);end=begin+frame_of(clip['duration'],project['fps'])
        if region:begin,end=max(begin,region[0])-region[0],min(end,region[1])-region[0]
        if end>begin:rows.append({'clip':clip,'begin':begin,'end':end,'text':clip['text'],'layer':clip.get('captionLayer',0)})
    return sorted(rows,key=lambda row:row['begin'])


def vtt_settings(row,project):
    look,share=look_of(row['clip'],project),lambda value:short(math.floor(value*1e4+.5)/100)+'%'
    if near(look,plain_look(project),project):return ''
    top=look['y']-block_height(line_count(row['text']),look)/2/project['height']
    return f" line:{share(max(0,top))} position:{share(look['x'])} align:{look['textAlign']}"


def bgr(color):
    return (color[5:7]+color[3:5]+color[1:3]).upper()


def alpha(opacity):
    return f'{math.floor((1-opacity)*255+.5):02X}'


def ass_font(name):
    return re.sub(r'[\x00-\x1f\x7f,]',' ',name).strip()[:64].strip()


def ass_style(style):
    return {**KEPT,'Fontname':ass_font(style['fontFamily']),'Alignment':str(CENTRED[style['textAlign']]),**(style.get('ass') or {})}


def style_line(style):
    row={**ass_style(style),'Name':style['name'],'Fontsize':str(style['fontSize']),
        'PrimaryColour':'&H'+alpha(style['opacity'])+bgr(style['color']),'Angle':short(-style['rotation'])}
    return 'Style: '+','.join(row[key] for key in STYLE_FIELDS)


def ass_text(text):
    guarded=re.sub(r'\\(?=[Nnh{}])','\\\\\u2060',text)
    return re.sub(r'[{}]',lambda m:'\\'+m[0],guarded).replace('\n','\\N')


def moves(clip):
    return not clip.get('motionKeys') and (clip.get('endX') is not None and clip['endX']!=clip['x'] or clip.get('endY') is not None and clip['endY']!=clip['y'])


def alignment_of(event,settle,project):
    style,own=event['style'],event['own']
    first=int((style.get('ass') or {}).get('Alignment','0'))
    if not first or moves(event['clip']):return 0,None
    for align in (first,1,2,3,4,5,6,7,8,9):
        at=settle({**style,'fontSize':own['fontSize'],'lineSpacing':own['lineSpacing'],'rotation':own['rotation'],'ass':{**style['ass'],'Alignment':str(align)}})
        if near(own,at['place'],project):return align,at
    return 0,None


def cue_tags(event,project):
    clip,style,own=event['clip'],event['style'],event['own']
    pixel=lambda x,y:short(x*project['width'])+','+short(y*project['height'])
    wanted=event['align'] or CENTRED[own['textAlign']]
    tags='' if wanted==int(ass_style(style)['Alignment']) else f'\\an{wanted}'
    if not event['align']:
        last=[clip[key] if clip.get(end) is None else clip[end] for key,end in (('x','endX'),('y','endY'))]
        tags+=f"\\move({pixel(own['x'],own['y'])},{pixel(*last)})" if moves(clip) else f"\\pos({pixel(own['x'],own['y'])})"
    if own['fontFamily']!=style['fontFamily']:tags+='\\fn'+ass_font(own['fontFamily'])
    if own['fontSize']!=style['fontSize']:tags+=f"\\fs{own['fontSize']}"
    if own['color']!=style['color']:tags+=f"\\c&H{bgr(own['color'])}&"
    if own['opacity']!=style['opacity']:tags+=f"\\alpha&H{alpha(own['opacity'])}&"
    if own['rotation']!=style['rotation']:tags+='\\frz'+short(-own['rotation'])
    fades=[math.floor(clip.get(key,0)*1000+.5) for key in ('fadeIn','fadeOut')]
    if any(clip.get(key,0)>0 for key in ('fadeIn','fadeOut')):tags+='\\fad({},{})'.format(*fades)
    return '{'+tags+'}' if tags else ''


def first_free(names,base,limit):
    base=base[:limit-4];name=base;number=1
    while name in names:number+=1;name=f'{base} {number}'
    return name


def write_ass(rows,project,track):
    styles={style['name']:style for style in project.get('captionStyles',[])}
    named=lambda clip:styles.get(clip.get('captionStyle',(track.get('caption') or {}).get('style','')))
    used=list(styles.values()) if any(named(row['clip']) for row in rows) else []
    bare=next((row for row in rows if not named(row['clip'])),None)
    if bare:
        look=look_of(bare['clip'],project)
        base={**look,'name':first_free([style['name'] for style in used],'Default',64),'fontSize':min(240,max(16,look['fontSize'])),
            'x':unit(look['x']),'y':unit(look['y'])}
        used.append(base)
    events=[{**row,'style':named(row['clip']) or base,'own':look_of(row['clip'],project)} for row in rows]
    def choose(event,settle):
        event['align'],at=alignment_of(event,settle,project)
        return at
    stack(events,project,choose)
    time=lambda frame:stamp(to_cs(frame,project['fps']),1,'.',2)
    title=re.sub(r'[\r\n]',' ',track['name'])
    lines=['[Script Info]','; Cut Studio','Title: '+title,'ScriptType: v4.00+','WrapStyle: 2','ScaledBorderAndShadow: yes',
        f"PlayResX: {project['width']}",f"PlayResY: {project['height']}",'','[V4+ Styles]','Format: '+', '.join(STYLE_FIELDS),*map(style_line,used),'',
        '[Events]','Format: '+', '.join(EVENT_FIELDS)]
    for event in events:
        lines.append(f"Dialogue: {event['layer']},{time(event['begin'])},{time(event['end'])},{event['style']['name']},,0,0,0,,{cue_tags(event,project)}{ass_text(event['text'])}")
    return '\ufeff'+'\n'.join(lines)+'\n'


def encode(project,track,form,region=None):
    """One caption track as the text of a file, or '' when no cue lies in the range."""
    rows=rows_of(project,track,region)
    if not rows:return ''
    if form=='ass':return write_ass(rows,project,track)
    def span(row,hours,mark,arrow):
        return stamp(to_ms(row['begin'],project['fps']),hours,mark,3)+arrow+stamp(to_ms(row['end'],project['fps']),hours,mark,3)
    if form=='srt':return '\n'.join(f"{index}\n{span(row,2,',',' --> ')}\n{solid(row['text'])}\n" for index,row in enumerate(rows,1))
    if form=='sbv':return '\n'.join(f"{span(row,1,'.',',')}\n{solid(row['text'])}\n" for row in rows)
    escaped=lambda text:solid(text.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'))
    return 'WEBVTT\n\n'+'\n'.join(f"{span(row,2,'.',' --> ')}{vtt_settings(row,project)}\n{escaped(row['text'])}\n" for row in rows)


def sidecars(project,region=None):
    """``[(ending, text)]`` for every language that is saved as a file, the front one first."""
    files=[]
    for track in reversed(caption_tracks(project)):
        if output_of(track) not in ('file','both'):continue
        form=track['caption'].get('format','srt');text=encode(project,track,form,region)
        if not text:continue
        base='' if track['caption']['language']=='und' else '.'+track['caption']['language']
        ending=base+'.'+form;number=1
        while any(ending==other for other,_ in files):number+=1;ending=f'{base}.{number}.{form}'
        files.append((ending,text))
    return files


def register(registry):
    registry.track_field('caption',normalize_track)
    registry.root_field('captionStyles',normalize_styles)
    registry.clip_field('captionStyle',normalize_clip_style)
    registry.clip_field('captionLayer',normalize_layer)
    registry.prepare(prepare,order=10)
    app=registry.app
    def companions(project,options):
        audio_only=options.export_format in (app.WAV_EXPORT,app.audio_stems.PRESET,app.flac_export.PRESET)
        return [] if audio_only else sidecars(project,options.region)
    registry.companions(companions)
