/* Separate app-owned component+edit-controller QA host. No scan, no caller-supplied plugin path. */
#include "vst3_c_api.h"
#include <CoreFoundation/CoreFoundation.h>
#include <stdbool.h>
#include <errno.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <unistd.h>
#include <signal.h>
#include <time.h>
#include <math.h>
typedef Steinberg_tresult R;typedef Steinberg_uint32 U;typedef Steinberg_int32 I;
typedef Steinberg_Vst_IComponent C;typedef Steinberg_Vst_IAudioProcessor P;typedef Steinberg_Vst_IEditController E;
#define SAME(a,b) (memcmp((a),(b),sizeof(Steinberg_TUID))==0)
#define OK Steinberg_kResultOk
#define BAD Steinberg_kInvalidArgument
#define NO Steinberg_kNoInterface
#define AUDIO Steinberg_Vst_MediaTypes_kAudio
#define IN Steinberg_Vst_BusDirections_kInput
#define OUT Steinberg_Vst_BusDirections_kOutput
#define OFF Steinberg_Vst_ProcessModes_kOffline
#define F32 Steinberg_Vst_SymbolicSampleSizes_kSample32
#define FRAMES 1024
#define BLOCK 256
#define QUEUE_MAX 4
#define CHECK(x) do{if(!(x)){fprintf(stderr,"fixed host check failed at %d\n",__LINE__);return 71;}}while(0)
#define RC(x) CHECK((x)==OK)
static const Steinberg_Vst_ParamID GAIN_PARAM=0x01020304U;
static const Steinberg_TUID CID=SMTG_INLINE_UID(0x91D09C91,0xCA16480C,0xBBA78421,0x1956D903);
static const Steinberg_TUID CONTROLLER_ID=SMTG_INLINE_UID(0x91D09C91,0xCA16480C,0xBBA78421,0x1956D904);

typedef struct { Steinberg_IBStream api; U refs; unsigned char bytes[8]; I pos,used; } Memory;
static R s_q(void*x,const Steinberg_TUID id,void**o){if(!o)return BAD;*o=NULL;if(!SAME(id,Steinberg_FUnknown_iid)&&!SAME(id,Steinberg_IBStream_iid))return NO;*o=x;((Memory*)x)->refs++;return OK;}
static U s_a(void*x){return ++((Memory*)x)->refs;}
static U s_r(void*x){return --((Memory*)x)->refs;}
static R s_read(void*x,void*b,I n,I*out){Memory*s=x;if(!b||n<0||n>s->used-s->pos)return BAD;memcpy(b,s->bytes+s->pos,n);s->pos+=n;if(out)*out=n;return OK;}
static R s_write(void*x,void*b,I n,I*out){Memory*s=x;if(!b||n<0||n>8-s->pos)return BAD;memcpy(s->bytes+s->pos,b,n);s->pos+=n;if(s->pos>s->used)s->used=s->pos;if(out)*out=n;return OK;}
static R s_seek(void*x,Steinberg_int64 offset,I mode,Steinberg_int64*out){Memory*s=x;Steinberg_int64 p=offset+(mode==1?s->pos:mode==2?s->used:0);if(mode<0||mode>2||p<0||p>s->used)return BAD;s->pos=(I)p;if(out)*out=p;return OK;}
static R s_tell(void*x,Steinberg_int64*out){if(!out)return BAD;*out=((Memory*)x)->pos;return OK;}
static Steinberg_IBStreamVtbl STREAM={s_q,s_a,s_r,s_read,s_write,s_seek,s_tell};
static U h_refs=1;
static R h_q(void*x,const Steinberg_TUID id,void**o){if(!o)return BAD;*o=NULL;if(!SAME(id,Steinberg_FUnknown_iid)&&!SAME(id,Steinberg_Vst_IHostApplication_iid))return NO;*o=x;h_refs++;return OK;}
static U h_a(void*x){(void)x;return ++h_refs;}
static U h_r(void*x){(void)x;return --h_refs;}
static R h_name(void*x,Steinberg_Vst_String128 n){(void)x;memset(n,0,sizeof(Steinberg_Vst_String128));const char*t="Controller QA host";for(int k=0;t[k];k++)n[k]=t[k];return OK;}
static R h_create(void*x,Steinberg_TUID c,Steinberg_TUID i,void**o){(void)x;(void)c;(void)i;if(o)*o=NULL;return NO;}
static Steinberg_Vst_IHostApplicationVtbl HOST_V={h_q,h_a,h_r,h_name,h_create};
static Steinberg_Vst_IHostApplication HOST={&HOST_V};

typedef struct {Steinberg_Vst_IParamValueQueue api;U refs;Steinberg_Vst_ParamID id;I count,fail_index;
 I offsets[QUEUE_MAX];Steinberg_Vst_ParamValue values[QUEUE_MAX];} Queue;
typedef struct {Steinberg_Vst_IParameterChanges api;U refs;I count;Queue*queue;} Changes;
static R q_query(void*x,const Steinberg_TUID i,void**o){
 if(!o)return BAD;*o=NULL;if(!SAME(i,Steinberg_FUnknown_iid)&&!SAME(i,Steinberg_Vst_IParamValueQueue_iid))return NO;
 *o=x;((Queue*)x)->refs++;return OK;
}
static U q_addref(void*x){return ++((Queue*)x)->refs;}
static U q_release(void*x){return --((Queue*)x)->refs;}
static Steinberg_Vst_ParamID q_id(void*x){return ((Queue*)x)->id;}
static I q_count(void*x){return ((Queue*)x)->count;}
static R q_point(void*x,I index,I*offset,Steinberg_Vst_ParamValue*v){
 Queue*q=x;if(!offset||!v||index<0||index>=q->count||index>=QUEUE_MAX||index==q->fail_index)return BAD;
 *offset=q->offsets[index];*v=q->values[index];return OK;
}
static R q_addpoint(void*x,I offset,Steinberg_Vst_ParamValue v,I*i){(void)x;(void)offset;(void)v;(void)i;return BAD;}
static Steinberg_Vst_IParamValueQueueVtbl QUEUE={q_query,q_addref,q_release,q_id,q_count,q_point,q_addpoint};
static R changes_query(void*x,const Steinberg_TUID i,void**o){
 if(!o)return BAD;*o=NULL;if(!SAME(i,Steinberg_FUnknown_iid)&&!SAME(i,Steinberg_Vst_IParameterChanges_iid))return NO;
 *o=x;((Changes*)x)->refs++;return OK;
}
static U changes_addref(void*x){return ++((Changes*)x)->refs;}
static U changes_release(void*x){return --((Changes*)x)->refs;}
static I changes_count(void*x){return ((Changes*)x)->count;}
static Steinberg_Vst_IParamValueQueue*changes_data(void*x,I i){
 Changes*c=x;return i==0&&c->count&&c->queue?&c->queue->api:NULL;
}
static Steinberg_Vst_IParamValueQueue*changes_add(void*x,const Steinberg_Vst_ParamID*i,I*idx){(void)x;(void)i;(void)idx;return NULL;}
static Steinberg_Vst_IParameterChangesVtbl CHANGES={changes_query,changes_addref,changes_release,changes_count,changes_data,changes_add};

static float outputs[3][FRAMES][2];
static int run(Steinberg_IPluginFactory*f,Memory*state,Memory*save,int run_id,bool with_queue,double selected){
 C*c=NULL;P*p=NULL;RC(f->lpVtbl->createInstance(f,CID,Steinberg_Vst_IComponent_iid,(void**)&c));CHECK(c);
 RC(c->lpVtbl->initialize(c,(Steinberg_FUnknown*)&HOST));
 RC(c->lpVtbl->queryInterface(c,Steinberg_Vst_IAudioProcessor_iid,(void**)&p));CHECK(p);
 RC(c->lpVtbl->setIoMode(c,Steinberg_Vst_IoModes_kOfflineProcessing));
 CHECK(c->lpVtbl->getBusCount(c,AUDIO,IN)==1&&c->lpVtbl->getBusCount(c,AUDIO,OUT)==1);
 struct Steinberg_Vst_BusInfo bi,bo;RC(c->lpVtbl->getBusInfo(c,AUDIO,IN,0,&bi));RC(c->lpVtbl->getBusInfo(c,AUDIO,OUT,0,&bo));CHECK(bi.channelCount==2&&bo.channelCount==2);
 Steinberg_Vst_SpeakerArrangement ar=Steinberg_Vst_kSpeakerL|Steinberg_Vst_kSpeakerR;
 RC(p->lpVtbl->setBusArrangements(p,&ar,1,&ar,1));RC(p->lpVtbl->canProcessSampleSize(p,F32));
 struct Steinberg_Vst_ProcessSetup setup={OFF,F32,BLOCK,48000};
 RC(p->lpVtbl->setupProcessing(p,&setup));RC(c->lpVtbl->activateBus(c,AUDIO,IN,0,1));RC(c->lpVtbl->activateBus(c,AUDIO,OUT,0,1));
 if(state){state->pos=0;RC(c->lpVtbl->setState(c,&state->api));}
 RC(c->lpVtbl->setActive(c,1));RC(p->lpVtbl->setProcessing(p,1));
 for(int offset=0;offset<FRAMES;offset+=BLOCK){
  float in[2][BLOCK],out[2][BLOCK];float*in_p[]={in[0],in[1]},*out_p[]={out[0],out[1]};
  for(int k=0;k<BLOCK;k++){int n=offset+k;in[0][k]=(float)((n*17%511)-255)/256.f;in[1][k]=(float)((n*31%509)-254)/256.f;out[0][k]=out[1][k]=12345.f;}
  struct Steinberg_Vst_AudioBusBuffers ib={0},ob={0};ib.numChannels=ob.numChannels=2;ib.Steinberg_Vst_AudioBusBuffers_channelBuffers32=in_p;ob.Steinberg_Vst_AudioBusBuffers_channelBuffers32=out_p;
  struct Steinberg_Vst_ProcessData d={0};d.processMode=OFF;d.symbolicSampleSize=F32;d.numSamples=BLOCK;d.numInputs=d.numOutputs=1;d.inputs=&ib;d.outputs=&ob;
  Queue queue={{&QUEUE},1,GAIN_PARAM,4,-1,{0,64,128,192},{0.,1./3.,2./3.,1.}};
  Changes changes={{&CHANGES},1,1,&queue};
  if(selected>=0.&&offset==0){queue.count=1;queue.offsets[0]=0;queue.values[0]=selected;d.inputParameterChanges=&changes.api;}
  else if(with_queue&&offset==0){
    // Reject every malformed queue before changing the bus or component state.
    // Each one includes a first valid point (except deliberate shape failure)
    // followed by an invalid item, so partial consumption would be caught.
    for(int fault=0;fault<14;fault++){
      Queue bad=queue;Changes cb=changes;cb.queue=&bad;
      switch(fault){
        case 0:bad.id=GAIN_PARAM+1;break;
        case 1:bad.offsets[1]=0;break;
        case 2:bad.offsets[1]=-1;break;
        case 3:bad.offsets[3]=BLOCK;break;
        case 4:bad.offsets[2]=32;break;
        case 5:bad.values[2]=.25;break;
        case 6:bad.values[2]=NAN;break;
        case 7:bad.values[2]=INFINITY;break;
        case 8:bad.values[2]=1.01;break;
        case 9:bad.count=QUEUE_MAX+1;break;
        case 10:bad.count=0;break;
        case 11:bad.fail_index=2;break;
        case 12:cb.count=2;break;
        case 13:cb.queue=NULL;break;
      }
      d.inputParameterChanges=&cb.api;ob.silenceFlags=99;
      CHECK(p->lpVtbl->process(p,&d)==BAD);
      CHECK(ob.silenceFlags==99&&bad.refs==1&&cb.refs==1);
      for(int k=0;k<BLOCK;k++)CHECK(out[0][k]==12345.f&&out[1][k]==12345.f);
      // Check initial unity immediately after each refusal, rather than only
      // after the last one (which could hide a transient state change).
      d.inputParameterChanges=NULL;RC(p->lpVtbl->process(p,&d));CHECK(ob.silenceFlags==ib.silenceFlags);
      for(int k=0;k<BLOCK;k++){CHECK(out[0][k]==in[0][k]&&out[1][k]==in[1][k]);out[0][k]=out[1][k]=12345.f;}
    }
    d.inputParameterChanges=&changes.api;
  }else if(with_queue&&offset==2*BLOCK){
    queue.count=2;queue.offsets[0]=0;queue.offsets[1]=128;queue.values[0]=1./3.;queue.values[1]=2./3.;
    d.inputParameterChanges=&changes.api;
  }
  RC(p->lpVtbl->process(p,&d));CHECK(queue.refs==1&&changes.refs==1);
  for(int k=0;k<BLOCK;k++)for(int ch=0;ch<2;ch++)outputs[run_id][offset+k][ch]=out[ch][k];
 }
 RC(p->lpVtbl->setProcessing(p,0));RC(c->lpVtbl->setActive(c,0));
 if(save){save->pos=save->used=0;RC(c->lpVtbl->getState(c,&save->api));CHECK(save->used==8);}
 RC(c->lpVtbl->activateBus(c,AUDIO,IN,0,0));RC(c->lpVtbl->activateBus(c,AUDIO,OUT,0,0));RC(c->lpVtbl->terminate(c));
 CHECK(p->lpVtbl->release(p)==1);CHECK(c->lpVtbl->release(c)==0);return 0;
}
static bool text_equal(const Steinberg_Vst_String128 a,const char*b){
 unsigned i=0;for(;i<127&&b[i];i++)if(a[i]!=(Steinberg_char16)(unsigned char)b[i])return false;
 return !b[i]&&a[i]==0;
}
static int open_editor(Steinberg_IPluginFactory*f,E**out){
 C*c=NULL;Steinberg_TUID id={0};E*e=NULL;
 RC(f->lpVtbl->createInstance(f,CID,Steinberg_Vst_IComponent_iid,(void**)&c));CHECK(c);
 RC(c->lpVtbl->initialize(c,(Steinberg_FUnknown*)&HOST));
 RC(c->lpVtbl->getControllerClassId(c,id));CHECK(SAME(id,CONTROLLER_ID));
 RC(c->lpVtbl->terminate(c));CHECK(c->lpVtbl->release(c)==0);
 RC(f->lpVtbl->createInstance(f,id,Steinberg_Vst_IEditController_iid,(void**)&e));CHECK(e);
 RC(e->lpVtbl->initialize(e,(Steinberg_FUnknown*)&HOST));*out=e;return 0;
}
static int editor_checks(E*e){
 CHECK(e->lpVtbl->getParameterCount(e)==1);
 struct Steinberg_Vst_ParameterInfo info={0};
 RC(e->lpVtbl->getParameterInfo(e,0,&info));
 CHECK(info.id==GAIN_PARAM&&info.stepCount==3&&info.defaultNormalizedValue==1.&&info.unitId==Steinberg_Vst_kRootUnitId);
 CHECK(info.flags==(Steinberg_Vst_ParameterInfo_ParameterFlags_kCanAutomate|Steinberg_Vst_ParameterInfo_ParameterFlags_kIsList));
 CHECK(text_equal(info.title,"Gain")&&text_equal(info.shortTitle,"Gain")&&text_equal(info.units,"x"));
 CHECK(e->lpVtbl->getParameterInfo(e,1,&info)==BAD);
 CHECK(e->lpVtbl->getParamNormalized(e,GAIN_PARAM)==1.);
 RC(e->lpVtbl->setComponentHandler(e,NULL));CHECK(!e->lpVtbl->createView(e,"editor"));
 const double values[]={0.,1./3.,2./3.,1.};
 const char*strings[]={"0.25","0.50","0.75","1.00"};
 for(I k=0;k<4;k++){
   Steinberg_Vst_String128 text={0};double decoded=-1.;
   RC(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,values[k]));
   CHECK(e->lpVtbl->getParamNormalized(e,GAIN_PARAM)==values[k]);
   CHECK(e->lpVtbl->normalizedParamToPlain(e,GAIN_PARAM,values[k])==(k+1)*.25);
   CHECK(e->lpVtbl->plainParamToNormalized(e,GAIN_PARAM,(k+1)*.25)==values[k]);
   RC(e->lpVtbl->getParamStringByValue(e,GAIN_PARAM,values[k],text));
   CHECK(text_equal(text,strings[k]));RC(e->lpVtbl->getParamValueByString(e,GAIN_PARAM,text,&decoded));CHECK(decoded==values[k]);
 }
 CHECK(e->lpVtbl->setParamNormalized(e,GAIN_PARAM+1,0.)==BAD);
 CHECK(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,.25)==BAD);
 CHECK(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,NAN)==BAD);
 CHECK(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,INFINITY)==BAD);
 CHECK(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,-.1)==BAD);
 CHECK(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,1.1)==BAD);
 Steinberg_Vst_String128 malformed={'0','.','5',0};double untouched=-5.;
 CHECK(e->lpVtbl->getParamValueByString(e,GAIN_PARAM,malformed,&untouched)==BAD&&untouched==-5.);
 CHECK(e->lpVtbl->getParamNormalized(e,GAIN_PARAM)==1.);
 // Reject malformed and wrong-schema streams without changing the controller.
 Memory bad={{&STREAM},1,{'C','S','G','1',0,0,0,0},0,8};
 CHECK(e->lpVtbl->setComponentState(e,&bad.api)==BAD);
 bad.pos=0;bad.bytes[4]=2;bad.used=7;CHECK(e->lpVtbl->setComponentState(e,&bad.api)==BAD);
 bad.pos=0;bad.used=8;CHECK(e->lpVtbl->setState(e,&bad.api)==BAD); // component vs editor type
 bad.pos=0;bad.bytes[5]=1;CHECK(e->lpVtbl->setComponentState(e,&bad.api)==BAD);
 CHECK(e->lpVtbl->getParamNormalized(e,GAIN_PARAM)==1.);
 return 0;
}

static int probe(char*port_text){
 int port=atoi(port_text);CHECK(port>0&&port<65536);
 errno=0;FILE*f=fopen("../outside-sentinel","rb");int read_errno=errno;if(f)fclose(f);
 errno=0;f=fopen("forbidden-write","wb");int write_errno=errno;if(f)fclose(f);
 int fd=socket(AF_INET,SOCK_STREAM,0),net_errno=errno;
 if(fd>=0){struct sockaddr_in dest={0};dest.sin_len=sizeof(dest);dest.sin_family=AF_INET;dest.sin_port=htons((unsigned short)port);
   dest.sin_addr.s_addr=htonl(INADDR_LOOPBACK);errno=0;int res=connect(fd,(struct sockaddr*)&dest,sizeof(dest));net_errno=res==0?0:errno;close(fd);}
 CHECK((read_errno==EPERM||read_errno==EACCES)&&(write_errno==EPERM||write_errno==EACCES)&&(net_errno==EPERM||net_errno==EACCES));
 printf("read=%d write=%d connect=%d\n",read_errno,write_errno,net_errno);return 0;
}
int main(int argc,char**argv){
 if(argc==3&&!strcmp(argv[1],"probe-denials"))return probe(argv[2]);
 CHECK(argc==2);
 CHECK(!strcmp(argv[1],"proof")||!strcmp(argv[1],"fail-after-output")||!strcmp(argv[1],"timeout-after-output"));
 // Exact known bundle relative to sandbox-pinned cwd; no scan or argument paths.
 char cwd[4096],bundle_path[4096];CHECK(getcwd(cwd,sizeof(cwd)));
 CHECK(snprintf(bundle_path,sizeof(bundle_path),"%s/GainProof.vst3",cwd)<sizeof(bundle_path));
 CFURLRef url=CFURLCreateFromFileSystemRepresentation(kCFAllocatorDefault,(const UInt8*)bundle_path,strlen(bundle_path),true);CHECK(url);
 CFBundleRef bundle=CFBundleCreate(kCFAllocatorDefault,url);CFRelease(url);CHECK(bundle);
 CHECK(CFBundleLoadExecutable(bundle));
 bool(*entry)(CFBundleRef)=(void*)CFBundleGetFunctionPointerForName(bundle,CFSTR("bundleEntry"));
 bool(*exit_module)(void)=(void*)CFBundleGetFunctionPointerForName(bundle,CFSTR("bundleExit"));
 Steinberg_IPluginFactory*(*factory)(void)=(void*)CFBundleGetFunctionPointerForName(bundle,CFSTR("GetPluginFactory"));
 CHECK(entry&&exit_module&&factory&&entry(bundle));
 Steinberg_IPluginFactory*f=factory();CHECK(f&&f->lpVtbl->countClasses(f)==2);
 struct Steinberg_PClassInfo ci;RC(f->lpVtbl->getClassInfo(f,0,&ci));CHECK(SAME(ci.cid,CID)&&!strcmp(ci.category,"Audio Module Class"));
 RC(f->lpVtbl->getClassInfo(f,1,&ci));CHECK(SAME(ci.cid,CONTROLLER_ID)&&!strcmp(ci.category,"Component Controller Class"));
 E*e=NULL;CHECK(open_editor(f,&e)==0&&editor_checks(e)==0);
 Memory expected={{&STREAM},1,{'C','S','G','1',3,0,0,0},0,8};
 Memory saved={{&STREAM},1,{0},0,0};
 CHECK(run(f,NULL,&saved,0,true,-1.)==0);
 CHECK(!memcmp(saved.bytes,expected.bytes,8));
 // Explicit component->controller synchronization from the actual saved component state.
 saved.pos=0;RC(e->lpVtbl->setComponentState(e,&saved.api));
 CHECK(e->lpVtbl->getParamNormalized(e,GAIN_PARAM)==2./3.);
 // Changing the controller alone must not change the saved processor state;
 // fresh replay from the existing component state remains .75.
 RC(e->lpVtbl->setParamNormalized(e,GAIN_PARAM,1./3.));
 CHECK(run(f,&saved,NULL,1,false,-1.)==0);
 CHECK(!memcmp(saved.bytes,expected.bytes,8));
 // Host forwards the actual controller readback via the normalized ABI queue.
 double selected=e->lpVtbl->getParamNormalized(e,GAIN_PARAM);CHECK(selected==1./3.);
 Memory final_component={{&STREAM},1,{0},0,0};
 CHECK(run(f,&saved,&final_component,2,false,selected)==0);
 CHECK(!memcmp(final_component.bytes,"CSG1\x02\0\0\0",8));
 final_component.pos=0;RC(e->lpVtbl->setComponentState(e,&final_component.api));
 CHECK(e->lpVtbl->getParamNormalized(e,GAIN_PARAM)==selected);
 Memory final_editor={{&STREAM},1,{0},0,0};RC(e->lpVtbl->getState(e,&final_editor.api));
 CHECK(final_editor.used==8&&!memcmp(final_editor.bytes,"CSE1\x02\0\0\0",8));
 RC(e->lpVtbl->terminate(e));CHECK(e->lpVtbl->release(e)==0);
 E*restored=NULL;CHECK(open_editor(f,&restored)==0);CHECK(restored->lpVtbl->getParamNormalized(restored,GAIN_PARAM)==1.);
 final_editor.pos=0;RC(restored->lpVtbl->setState(restored,&final_editor.api));
 CHECK(restored->lpVtbl->getParamNormalized(restored,GAIN_PARAM)==selected);
 RC(restored->lpVtbl->terminate(restored));CHECK(restored->lpVtbl->release(restored)==0);
 CHECK(f->lpVtbl->release(f)==0);CHECK(exit_module());CFBundleUnloadExecutable(bundle);CFRelease(bundle);
 CHECK(fwrite(saved.bytes,1,8,stdout)==8&&fwrite(final_component.bytes,1,8,stdout)==8&&fwrite(final_editor.bytes,1,8,stdout)==8&&fwrite(outputs,1,sizeof(outputs),stdout)==sizeof(outputs));CHECK(fflush(stdout)==0);
 if(!strcmp(argv[1],"fail-after-output"))_exit(73);
 if(!strcmp(argv[1],"timeout-after-output")){struct timespec t={8,0};nanosleep(&t,NULL);_exit(74);}
 return 0;
}
