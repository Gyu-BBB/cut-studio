/* Separate app-owned synthetic gain processor plus edit controller (QA only). Official generated ABI header only. */
#include "vst3_c_api.h"
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdbool.h>
#include <CoreFoundation/CoreFoundation.h>

typedef Steinberg_tresult R;
typedef Steinberg_uint32 U;
typedef Steinberg_int32 I;
typedef Steinberg_Vst_IComponent C;
typedef Steinberg_Vst_IAudioProcessor P;
typedef Steinberg_Vst_IEditController E;
typedef Steinberg_Vst_SpeakerArrangement A;
#define OK Steinberg_kResultOk
#define BAD Steinberg_kInvalidArgument
#define NO Steinberg_kNoInterface
#define FALSE_R Steinberg_kResultFalse
#define SAME(a,b) (memcmp((a),(b),sizeof(Steinberg_TUID))==0)
#define AUDIO Steinberg_Vst_MediaTypes_kAudio
#define IN Steinberg_Vst_BusDirections_kInput
#define OUT Steinberg_Vst_BusDirections_kOutput
#define OFF Steinberg_Vst_ProcessModes_kOffline
#define F32 Steinberg_Vst_SymbolicSampleSizes_kSample32

static const Steinberg_Vst_ParamID GAIN_PARAM=0x01020304U;
static const Steinberg_TUID CID=SMTG_INLINE_UID(0x91D09C91,0xCA16480C,0xBBA78421,0x1956D903);
static const Steinberg_TUID CONTROLLER_ID=SMTG_INLINE_UID(0x91D09C91,0xCA16480C,0xBBA78421,0x1956D904);
typedef struct { C component; P processor; U refs; unsigned gain; int initialized,setup,active,processing,in_on,out_on; } Gain;
static Gain *from_c(void *x){return x;}
static Gain *from_p(void *x){return (Gain*)((char*)x - offsetof(Gain,processor));}
static U retain(Gain *g){return ++g->refs;}
static U release(Gain *g){U n=--g->refs;if(!n)free(g);return n;}
static R interface(Gain*g,const Steinberg_TUID iid,void**out){
 if(!out)return BAD;*out=NULL;
 if(SAME(iid,Steinberg_FUnknown_iid)||SAME(iid,Steinberg_IPluginBase_iid)||SAME(iid,Steinberg_Vst_IComponent_iid))*out=&g->component;
 else if(SAME(iid,Steinberg_Vst_IAudioProcessor_iid))*out=&g->processor;
 else return NO;
 retain(g);return OK;
}
static R c_q(void*x,const Steinberg_TUID i,void**o){return interface(from_c(x),i,o);}
static U c_a(void*x){return retain(from_c(x));}
static U c_r(void*x){return release(from_c(x));}
static R p_q(void*x,const Steinberg_TUID i,void**o){return interface(from_p(x),i,o);}
static U p_a(void*x){return retain(from_p(x));}
static U p_r(void*x){return release(from_p(x));}
static R init(void*x,Steinberg_FUnknown*host){Gain*g=from_c(x);if(g->initialized||!host)return BAD;g->initialized=1;return OK;}
static R term(void*x){Gain*g=from_c(x);if(g->active||g->processing||!g->initialized)return BAD;g->initialized=0;return OK;}
static R controller(void*x,Steinberg_TUID id){if(!id||!from_c(x)->initialized)return BAD;memcpy(id,CONTROLLER_ID,sizeof(CONTROLLER_ID));return OK;}
static R io_mode(void*x,Steinberg_Vst_IoMode mode){return from_c(x)->initialized && mode==Steinberg_Vst_IoModes_kOfflineProcessing?OK:BAD;}
static I bus_count(void*x,Steinberg_Vst_MediaType type,Steinberg_Vst_BusDirection dir){(void)x;return type==AUDIO&&(dir==IN||dir==OUT)?1:0;}
static R bus_info(void*x,Steinberg_Vst_MediaType type,Steinberg_Vst_BusDirection dir,I idx,struct Steinberg_Vst_BusInfo*b){
 if(!b||idx||!bus_count(x,type,dir))return BAD;memset(b,0,sizeof(*b));b->mediaType=AUDIO;b->direction=dir;b->channelCount=2;b->busType=Steinberg_Vst_BusTypes_kMain;b->flags=Steinberg_Vst_BusInfo_BusFlags_kDefaultActive;
 const char*n=dir==IN?"Input":"Output";for(int k=0;n[k];k++)b->name[k]=(Steinberg_char16)n[k];return OK;
}
static R routing(void*x,struct Steinberg_Vst_RoutingInfo*in,struct Steinberg_Vst_RoutingInfo*out){(void)x;(void)in;(void)out;return Steinberg_kNotImplemented;}
static R activate_bus(void*x,Steinberg_Vst_MediaType t,Steinberg_Vst_BusDirection d,I idx,Steinberg_TBool on){
 Gain*g=from_c(x);if(!g->initialized||idx||!bus_count(x,t,d)||on>1)return BAD;if(d==IN)g->in_on=on;else g->out_on=on;return OK;
}
static R active(void*x,Steinberg_TBool on){Gain*g=from_c(x);if(!g->initialized||on>1||g->processing||(on&&(!g->setup||!g->in_on||!g->out_on)))return BAD;g->active=on;return OK;}
/* State format belongs to this app-owned test plug-in, not a vendor format. */
static R set_state(void*x,Steinberg_IBStream*s){
 Gain*g=from_c(x);unsigned char b[8];I n=0;if(!g->initialized||g->active||!s)return BAD;
 if(s->lpVtbl->read(s,b,8,&n)!=OK||n!=8||memcmp(b,"CSG1",4)||b[4]<1||b[4]>4||b[5]||b[6]||b[7])return BAD;
 g->gain=b[4];return OK;
}
static R get_state(void*x,Steinberg_IBStream*s){
 Gain*g=from_c(x);unsigned char b[8]={'C','S','G','1',(unsigned char)g->gain,0,0,0};I n=0;
 return g->initialized&&!g->active&&s&&s->lpVtbl->write(s,b,8,&n)==OK&&n==8?OK:BAD;
}
static A stereo(void){return Steinberg_Vst_kSpeakerL|Steinberg_Vst_kSpeakerR;}
static R set_arr(void*x,A*i,I ni,A*o,I no){return from_p(x)->initialized&&i&&o&&ni==1&&no==1&&i[0]==stereo()&&o[0]==stereo()?OK:BAD;}
static R get_arr(void*x,Steinberg_Vst_BusDirection d,I idx,A*a){(void)x;if(!a||idx||(d!=IN&&d!=OUT))return BAD;*a=stereo();return OK;}
static R sample_size(void*x,I n){(void)x;return n==F32?OK:FALSE_R;}
static U zero(void*x){(void)x;return 0;}
static R setup(void*x,struct Steinberg_Vst_ProcessSetup*s){Gain*g=from_p(x);if(!g->initialized||g->active||!s||s->sampleRate!=48000||s->processMode!=OFF||s->symbolicSampleSize!=F32||s->maxSamplesPerBlock!=256)return BAD;g->setup=1;return OK;}
static R processing(void*x,Steinberg_TBool on){Gain*g=from_p(x);if(!g->active||on>1)return BAD;g->processing=on;return OK;}
/* One authored discrete parameter. A borrowed host queue is copied to a bounded
 * stack plan and fully validated before any state or output changes. There is
 * no interpolation of these discrete points. Its separate authored controller
 * publishes the same discrete declaration; the host forwards values explicitly. */
#define QUEUE_MAX 4
static unsigned normalized_ordinal(Steinberg_Vst_ParamValue v){
 const double normalized[]={0.,1./3.,2./3.,1.};
 for(unsigned k=0;k<4;k++)if(v==normalized[k])return k+1;
 return 0;
}
static R process(void*x,struct Steinberg_Vst_ProcessData*d){
 Gain*g=from_p(x);if(!g->processing||!d||d->processMode!=OFF||d->symbolicSampleSize!=F32||d->numSamples<1||d->numSamples>256||d->numInputs!=1||d->numOutputs!=1||!d->inputs||!d->outputs||d->outputParameterChanges||d->inputEvents||d->outputEvents)return BAD;
 struct Steinberg_Vst_AudioBusBuffers*i=&d->inputs[0],*o=&d->outputs[0];
 if(i->numChannels!=2||o->numChannels!=2||!i->Steinberg_Vst_AudioBusBuffers_channelBuffers32||!o->Steinberg_Vst_AudioBusBuffers_channelBuffers32)return BAD;
 float**ins=i->Steinberg_Vst_AudioBusBuffers_channelBuffers32;
 float**outs=o->Steinberg_Vst_AudioBusBuffers_channelBuffers32;
 if(!ins[0]||!ins[1]||!outs[0]||!outs[1])return BAD;
 I offsets[QUEUE_MAX]={0}; unsigned ordinals[QUEUE_MAX]={0}; I count=0;
 Steinberg_Vst_IParameterChanges*changes=d->inputParameterChanges;
 if(changes){
   if(!changes->lpVtbl||!changes->lpVtbl->getParameterCount||!changes->lpVtbl->getParameterData)return BAD;
   I queues=changes->lpVtbl->getParameterCount(changes);
   if(queues<0||queues>1)return BAD;
   if(queues==1){
     Steinberg_Vst_IParamValueQueue*q=changes->lpVtbl->getParameterData(changes,0);
     if(!q||!q->lpVtbl||!q->lpVtbl->getParameterId||!q->lpVtbl->getPointCount||!q->lpVtbl->getPoint)return BAD;
     if(q->lpVtbl->getParameterId(q)!=GAIN_PARAM)return BAD;
     count=q->lpVtbl->getPointCount(q);if(count<1||count>QUEUE_MAX)return BAD;
     for(I n=0;n<count;n++){
       Steinberg_Vst_ParamValue v=0.;
       if(q->lpVtbl->getPoint(q,n,&offsets[n],&v)!=OK||offsets[n]<0||offsets[n]>=d->numSamples||
          (n&&offsets[n]<=offsets[n-1]))return BAD;
       ordinals[n]=normalized_ordinal(v);if(!ordinals[n])return BAD;
     }
   }
 }
 /* All rejected queue shapes above leave both component state and output
  * buses untouched. At valid offsets apply a discrete gain immediately,
  * retaining the last ordinal for the next block. */
 unsigned current=g->gain;I next=0;
 for(I k=0;k<d->numSamples;k++){
   if(next<count&&offsets[next]==k)current=ordinals[next++];
   float gain=(float)current*.25f;
   outs[0][k]=ins[0][k]*gain;outs[1][k]=ins[1][k]*gain;
 }
 o->silenceFlags=i->silenceFlags;g->gain=current;
 return OK;
}
static Steinberg_Vst_IComponentVtbl C_V={c_q,c_a,c_r,init,term,controller,io_mode,bus_count,bus_info,routing,activate_bus,active,set_state,get_state};
static Steinberg_Vst_IAudioProcessorVtbl P_V={p_q,p_a,p_r,set_arr,get_arr,sample_size,zero,setup,processing,process,zero};

/* Independent edit-controller class. Its editable/display state is separate
 * from the audio component; host synchronization is explicit through component
 * state and normalized queue points. No UI/view or host edit callbacks. */
typedef struct {E api;U refs;unsigned gain;int initialized;} Editor;
static const double normalized[]={0.,1./3.,2./3.,1.};
static const char*display_values[]={"0.25","0.50","0.75","1.00"};
static Editor*editor(void*x){return x;}
static R e_query(void*x,const Steinberg_TUID i,void**o){
 if(!o)return BAD;*o=NULL;if(!SAME(i,Steinberg_FUnknown_iid)&&!SAME(i,Steinberg_IPluginBase_iid)&&!SAME(i,Steinberg_Vst_IEditController_iid))return NO;
 *o=x;editor(x)->refs++;return OK;
}
static U e_add(void*x){return ++editor(x)->refs;}
static U e_release(void*x){Editor*e=editor(x);U n=--e->refs;if(!n)free(e);return n;}
static R e_init(void*x,Steinberg_FUnknown*host){Editor*e=editor(x);if(e->initialized||!host)return BAD;e->initialized=1;return OK;}
static R e_term(void*x){Editor*e=editor(x);if(!e->initialized)return BAD;e->initialized=0;return OK;}
static R e_read_state(void*x,Steinberg_IBStream*stream,const char*magic){
 Editor*e=editor(x);if(!e->initialized||!stream||!stream->lpVtbl||!stream->lpVtbl->read||
    !stream->lpVtbl->seek||!stream->lpVtbl->tell)return BAD;
 Steinberg_int64 pos=-1,end=-1;unsigned char data[8];I n=0;
 if(stream->lpVtbl->tell(stream,&pos)!=OK||pos!=0||
    stream->lpVtbl->seek(stream,0,Steinberg_IBStream_IStreamSeekMode_kIBSeekEnd,&end)!=OK||end!=8||
    stream->lpVtbl->seek(stream,0,Steinberg_IBStream_IStreamSeekMode_kIBSeekSet,&pos)!=OK||pos!=0||
    stream->lpVtbl->read(stream,data,8,&n)!=OK||n!=8||memcmp(data,magic,4)||data[4]<1||data[4]>4||
    data[5]||data[6]||data[7])return BAD;
 e->gain=data[4];return OK;
}
static R e_component_state(void*x,Steinberg_IBStream*s){return e_read_state(x,s,"CSG1");}
static R e_set_state(void*x,Steinberg_IBStream*s){return e_read_state(x,s,"CSE1");}
static R e_get_state(void*x,Steinberg_IBStream*s){
 Editor*e=editor(x);unsigned char b[8]={'C','S','E','1',(unsigned char)e->gain,0,0,0};I n=0;
 if(!e->initialized||!s||!s->lpVtbl||!s->lpVtbl->write)return BAD;
 return s->lpVtbl->write(s,b,8,&n)==OK&&n==8?OK:BAD;
}
static I e_count(void*x){return editor(x)->initialized?1:0;}
static void text128(Steinberg_Vst_String128 target,const char*text){
 memset(target,0,sizeof(Steinberg_Vst_String128));
 for(int k=0;k<127&&text[k];k++)target[k]=(Steinberg_char16)(unsigned char)text[k];
}
static R e_info(void*x,I index,struct Steinberg_Vst_ParameterInfo*info){
 if(!editor(x)->initialized||index!=0||!info)return BAD;
 memset(info,0,sizeof(*info));info->id=GAIN_PARAM;text128(info->title,"Gain");
 text128(info->shortTitle,"Gain");text128(info->units,"x");info->stepCount=3;
 info->defaultNormalizedValue=1.;info->unitId=Steinberg_Vst_kRootUnitId;
 info->flags=Steinberg_Vst_ParameterInfo_ParameterFlags_kCanAutomate|Steinberg_Vst_ParameterInfo_ParameterFlags_kIsList;
 return OK;
}
static bool e_known(void*x,Steinberg_Vst_ParamID id){return editor(x)->initialized&&id==GAIN_PARAM;}
static R e_string(void*x,Steinberg_Vst_ParamID id,Steinberg_Vst_ParamValue value,Steinberg_Vst_String128 text){
 unsigned ordinal=normalized_ordinal(value);if(!e_known(x,id)||!ordinal||!text)return BAD;
 text128(text,display_values[ordinal-1]);return OK;
}
static R e_parse(void*x,Steinberg_Vst_ParamID id,Steinberg_Vst_TChar*text,Steinberg_Vst_ParamValue*value){
 if(!e_known(x,id)||!text||!value)return BAD;
 for(unsigned i=0;i<4;i++){
   const char*expected=display_values[i];unsigned k=0;
   for(;k<4;k++)if(text[k]!=(Steinberg_Vst_TChar)expected[k])break;
   if(k==4&&text[4]==0){*value=normalized[i];return OK;}
 }
 return BAD;
}
static Steinberg_Vst_ParamValue e_to_plain(void*x,Steinberg_Vst_ParamID id,Steinberg_Vst_ParamValue v){
 unsigned ordinal=normalized_ordinal(v);return e_known(x,id)&&ordinal?ordinal*.25:0.;
}
static Steinberg_Vst_ParamValue e_to_norm(void*x,Steinberg_Vst_ParamID id,Steinberg_Vst_ParamValue v){
 if(e_known(x,id))for(unsigned i=0;i<4;i++)if(v==(i+1)*.25)return normalized[i];
 return 0.;
}
static Steinberg_Vst_ParamValue e_get(void*x,Steinberg_Vst_ParamID id){
 return e_known(x,id)?normalized[editor(x)->gain-1]:0.;
}
static R e_set(void*x,Steinberg_Vst_ParamID id,Steinberg_Vst_ParamValue value){
 unsigned ordinal=normalized_ordinal(value);if(!e_known(x,id)||!ordinal)return BAD;
 editor(x)->gain=ordinal;return OK;
}
static R e_handler(void*x,Steinberg_Vst_IComponentHandler*h){return editor(x)->initialized&&!h?OK:BAD;}
static Steinberg_IPlugView*e_view(void*x,Steinberg_FIDString name){(void)x;(void)name;return NULL;}
static Steinberg_Vst_IEditControllerVtbl EDIT={e_query,e_add,e_release,e_init,e_term,e_component_state,e_set_state,e_get_state,e_count,e_info,e_string,e_parse,e_to_plain,e_to_norm,e_get,e_set,e_handler,e_view};

static U factory_refs=0;
static R f_q(void*x,const Steinberg_TUID i,void**o){if(!o)return BAD;*o=NULL;if(!SAME(i,Steinberg_IPluginFactory_iid)&&!SAME(i,Steinberg_FUnknown_iid))return NO;*o=x;factory_refs++;return OK;}
static U f_a(void*x){(void)x;return ++factory_refs;}
static U f_r(void*x){(void)x;return factory_refs?--factory_refs:0;}
static R f_info(void*x,struct Steinberg_PFactoryInfo*i){(void)x;if(!i)return BAD;memset(i,0,sizeof(*i));strcpy(i->vendor,"Cut Studio controller QA");return OK;}
static I f_count(void*x){(void)x;return 2;}
static R f_class(void*x,I index,struct Steinberg_PClassInfo*i){
 (void)x;if(index<0||index>=2||!i)return BAD;memset(i,0,sizeof(*i));
 memcpy(i->cid,index?CONTROLLER_ID:CID,sizeof(CID));i->cardinality=Steinberg_PClassInfo_ClassCardinality_kManyInstances;
 strcpy(i->category,index?"Component Controller Class":"Audio Module Class");
 strcpy(i->name,index?"Synthetic discrete gain controller":"Synthetic controller gain component");return OK;
}
static R f_create(void*x,Steinberg_FIDString cid,Steinberg_FIDString iid,void**o){
 (void)x;if(!o)return BAD;*o=NULL;if(!cid||!iid)return NO;
 if(SAME(cid,CONTROLLER_ID)){
   Editor*e=calloc(1,sizeof(*e));if(!e)return Steinberg_kOutOfMemory;
   e->api.lpVtbl=&EDIT;e->refs=1;e->gain=4;R result=e_query(e,iid,o);e_release(e);return result;
 }
 if(!SAME(cid,CID))return NO;
 Gain*g=calloc(1,sizeof(*g));if(!g)return Steinberg_kOutOfMemory;g->component.lpVtbl=&C_V;g->processor.lpVtbl=&P_V;g->gain=4;g->refs=1;
 R result=interface(g,iid,o);release(g);return result;
}
static Steinberg_IPluginFactoryVtbl FACTORY_V={f_q,f_a,f_r,f_info,f_count,f_class,f_create};
static Steinberg_IPluginFactory FACTORY={&FACTORY_V};
static bool entered=false;
__attribute__((visibility("default"))) bool bundleEntry(CFBundleRef bundle){if(!bundle||entered)return false;entered=true;return true;}
__attribute__((visibility("default"))) bool bundleExit(void){if(!entered||factory_refs)return false;entered=false;return true;}
__attribute__((visibility("default"))) Steinberg_IPluginFactory* GetPluginFactory(void){if(!entered)return NULL;return f_a(&FACTORY),&FACTORY;}
