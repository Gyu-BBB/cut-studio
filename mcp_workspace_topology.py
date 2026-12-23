"""UI-01 native four-panel topology from fixed app HTML/CSS and shared sizing plan."""
from html.parser import HTMLParser
from pathlib import Path
import re
from typing import Annotated,Literal
from typing_extensions import TypedDict
from pydantic import Field, TypeAdapter, ValidationError
from mcp_read_store import ReadFault
from mcp_workspace_plan import WorkspacePlanArguments,workspace_plan
from mcp_locale_catalog import get_native_locale

Language=Literal['ko','en']
PanelId=Literal['media','monitor','properties','timeline']
PanelRole=Literal['complementary','region']

class TopologyArguments(WorkspacePlanArguments):
    language:Language

class Panel(TypedDict):
    id:PanelId
    headingId:str
    label:str
    role:PanelRole
    rendered:Literal[True]
    resizeSeparatorVisible:bool

class Topology(TypedDict):
    kind:Literal['native_workspace_panel_topology']
    language:Language
    domOrder:Annotated[list[PanelId],Field(min_length=4,max_length=4)]
    visualRows:Annotated[list[list[PanelId]],Field(min_length=2,max_length=3)]
    panels:Annotated[list[Panel],Field(min_length=4,max_length=4)]
    oneWorkspace:Literal[True]
    readsLiveEditor:Literal[False]
    changesEditorState:Literal[False]

APP=Path(__file__).resolve().parent/'static'
PANEL_CLASSES={'media-panel':'media','viewer-panel':'monitor','properties-panel':'properties','timeline-panel':'timeline'}
LABELS={'media':'media','monitor':'programMonitor','properties':'properties','timeline':'timeline'}

class LayoutHTML(HTMLParser):
    def __init__(self):
        super().__init__();self.panels=[];self.headings={};self.heading=None;self.workspace_count=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);classes=set(attrs.get('class','').split())
        if tag=='main' and 'workspace' in classes:self.workspace_count+=1
        known=classes&PANEL_CLASSES.keys()
        if 'panel' in classes and known:
            if len(known)!=1 or tag not in ('aside','section') or not attrs.get('aria-labelledby'):raise ValueError()
            self.panels.append((PANEL_CLASSES[known.pop()],attrs['aria-labelledby'],'complementary' if tag=='aside' else 'region'))
        if tag=='h2' and attrs.get('id'):self.heading=attrs['id'];self.headings[self.heading]=''
    def handle_data(self,data):
        if self.heading:self.headings[self.heading]+=data
    def handle_endtag(self,tag):
        if tag=='h2':self.heading=None

def static_layout():
    html=LayoutHTML();html.feed((APP/'index.html').read_text())
    css=(APP/'styles.css').read_text()
    # Read the actual narrow grid-area declaration and fixed panel order.
    narrow=re.search(r'@media\(max-width:(\d+)px\)\{[^\n]*?\.editing-deck\{[^}]*?grid-template-areas:"viewer viewer" "media properties"\}',css)
    if narrow is None or not all(re.search(r'\.editing-deck\[data-workspace-flipped\]>\.'+k+r'\{grid-column:'+str(i)+r';grid-row:1\}',css)
          for k,i in [('properties-panel',1),('viewer-panel',2),('media-panel',3)]):
        raise ValueError()
    if html.workspace_count!=1 or [p[0] for p in html.panels]!=['media','monitor','properties','timeline'] or any(h not in html.headings for _,h,_ in html.panels):
        raise ValueError()
    if not all(re.search(r'\.'+cls+r'\{[^}]*grid-area:'+area+r'\}',css) for cls,area in [('viewer-panel','viewer'),('media-panel','media'),('properties-panel','properties')]):
        raise ValueError()
    return html,int(narrow.group(1))

def inspect_workspace_topology(**kwargs):
    try:
        a=TypeAdapter(TopologyArguments).validate_python(kwargs)
        html,breakpoint=static_layout()
        # Native grid minimums can exceed viewport size; dimensions are independent.
        language=a.pop('language')
        layout=workspace_plan(**a)
        labels={x['id']:x['label'] for x in get_native_locale(language)['labels']}
        canonical={x['id']:x['label'] for x in get_native_locale('ko')['labels']}
        panels=[]
        for pid,heading,role in html.panels:
            if html.headings[heading].strip()!=canonical[LABELS[pid]]:raise ValueError()
            resize=layout['columns'] if pid in ('media','properties') else layout['rows'] if pid=='timeline' else False
            panels.append(dict(id=pid,headingId=heading,label=labels[LABELS[pid]],role=role,rendered=True,resizeSeparatorVisible=resize))
        rows=([['monitor'],['media','properties']] if a['viewport_width']<=breakpoint else
              [['properties','monitor','media']] if layout['flipped'] else [['media','monitor','properties']])+[['timeline']]
        return TypeAdapter(Topology).validate_python(dict(kind='native_workspace_panel_topology',language=language,
            domOrder=[p[0] for p in html.panels],visualRows=rows,panels=panels,oneWorkspace=True,readsLiveEditor=False,changesEditorState=False))
    except (ValueError,OSError,ValidationError,TypeError):raise ReadFault('WORKSPACE_TOPOLOGY_UNAVAILABLE_OR_INVALID') from None
