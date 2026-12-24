/* Separate app-owned parameter-copy candidate host.  No scan, no caller-supplied plugin path. */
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
typedef Steinberg_Vst_IComponent C;typedef Steinberg_Vst_IAudioProcessor P;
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
#define COPY_FRAMES 24000
#define BLOCK 256
#define QUEUE_MAX 4
#define CHECK(x) do{if(!(x)){fprintf(stderr,"fixed host check failed at %d\n",__LINE__);return 71;}}while(0)
#define RC(x) CHECK((x)==OK)
static const Steinberg_Vst_ParamID GAIN_PARAM=0x01020304U;
static const Steinberg_TUID CID=SMTG_INLINE_UID(0x91D09C91,0xCA16480C,0xBBA78421,0x1956D902);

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
static R h_name(void*x,Steinberg_Vst_String128 n){(void)x;memset(n,0,sizeof(Steinberg_Vst_String128));const char*t="Parameter QA host";for(int k=0;t[k];k++)n[k]=t[k];return OK;}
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

static float outputs[2][FRAMES][2];
static float copy_input[COPY_FRAMES][2],copy_output[COPY_FRAMES][2];
static int run(Steinberg_IPluginFactory*f,Memory*state,Memory*save,float (*target)[2],I frames,bool with_queue,const float (*provided)[2],I selected){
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
 for(int offset=0;offset<frames;offset+=BLOCK){
  I samples=frames-offset<BLOCK?frames-offset:BLOCK;
  float in[2][BLOCK],out[2][BLOCK];float*in_p[]={in[0],in[1]},*out_p[]={out[0],out[1]};
  for(int k=0;k<samples;k++){int n=offset+k;in[0][k]=provided?provided[n][0]:(float)((n*17%511)-255)/256.f;in[1][k]=provided?provided[n][1]:(float)((n*31%509)-254)/256.f;out[0][k]=out[1][k]=12345.f;}
  struct Steinberg_Vst_AudioBusBuffers ib={0},ob={0};ib.numChannels=ob.numChannels=2;ib.Steinberg_Vst_AudioBusBuffers_channelBuffers32=in_p;ob.Steinberg_Vst_AudioBusBuffers_channelBuffers32=out_p;
  struct Steinberg_Vst_ProcessData d={0};d.processMode=OFF;d.symbolicSampleSize=F32;d.numSamples=samples;d.numInputs=d.numOutputs=1;d.inputs=&ib;d.outputs=&ob;
  Queue queue={{&QUEUE},1,GAIN_PARAM,4,-1,{0,64,128,192},{0.,1./3.,2./3.,1.}};
  Changes changes={{&CHANGES},1,1,&queue};
  if(selected>=0&&offset==0){
    const double normalized[]={0.,1./3.,2./3.,1.};CHECK(selected<=3);
    queue.count=1;queue.offsets[0]=0;queue.values[0]=normalized[selected];
    d.inputParameterChanges=&changes.api;
  }else if(with_queue&&offset==0){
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
  for(int k=0;k<samples;k++)for(int ch=0;ch<2;ch++)target[offset+k][ch]=out[ch][k];
 }
 RC(p->lpVtbl->setProcessing(p,0));RC(c->lpVtbl->setActive(c,0));
 if(save){save->pos=save->used=0;RC(c->lpVtbl->getState(c,&save->api));CHECK(save->used==8);}
 RC(c->lpVtbl->activateBus(c,AUDIO,IN,0,0));RC(c->lpVtbl->activateBus(c,AUDIO,OUT,0,0));RC(c->lpVtbl->terminate(c));
 CHECK(p->lpVtbl->release(p)==1);CHECK(c->lpVtbl->release(c)==0);return 0;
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
 const bool copy=argc==3&&(!strcmp(argv[1],"copy-step")||!strcmp(argv[1],"copy-step-fail")||!strcmp(argv[1],"copy-step-timeout"));
 CHECK(copy||(argc==2&&(!strcmp(argv[1],"proof")||!strcmp(argv[1],"fail-after-output")||!strcmp(argv[1],"timeout-after-output"))));
 I selected=-1;
 if(copy){
   CHECK(argv[2][0]>='0'&&argv[2][0]<='3'&&argv[2][1]=='\0');selected=argv[2][0]-'0';
   CHECK(fread(copy_input,1,sizeof(copy_input),stdin)==sizeof(copy_input)&&fgetc(stdin)==EOF);
   for(I i=0;i<COPY_FRAMES;i++)for(I ch=0;ch<2;ch++)
     CHECK(isfinite(copy_input[i][ch])&&copy_input[i][ch]>=-1.f&&copy_input[i][ch]<=32767.f/32768.f&&
           copy_input[i][ch]*32768.f==(float)((int)(copy_input[i][ch]*32768.f)));
 }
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
 Steinberg_IPluginFactory*f=factory();CHECK(f&&f->lpVtbl->countClasses(f)==1);
 struct Steinberg_PClassInfo ci;RC(f->lpVtbl->getClassInfo(f,0,&ci));CHECK(SAME(ci.cid,CID)&&!strcmp(ci.category,"Audio Module Class"));
 Memory expected={{&STREAM},1,{'C','S','G','1',3,0,0,0},0,8};
 Memory saved={{&STREAM},1,{0},0,0};
 if(copy){
   expected.bytes[4]=(unsigned char)(selected+1);
   CHECK(run(f,NULL,&saved,copy_output,COPY_FRAMES,false,copy_input,selected)==0);
 }else{
   CHECK(run(f,NULL,&saved,outputs[0],FRAMES,true,NULL,-1)==0);
   CHECK(run(f,&saved,NULL,outputs[1],FRAMES,false,NULL,-1)==0);
 }
 CHECK(!memcmp(saved.bytes,expected.bytes,8));
 CHECK(f->lpVtbl->release(f)==0);CHECK(exit_module());CFBundleUnloadExecutable(bundle);CFRelease(bundle);
 const size_t bytes=copy?sizeof(copy_output):sizeof(outputs);
 CHECK(fwrite(saved.bytes,1,8,stdout)==8&&fwrite(copy?(void*)copy_output:(void*)outputs,1,bytes,stdout)==bytes);CHECK(fflush(stdout)==0);
 if(!strcmp(argv[1],"fail-after-output")||!strcmp(argv[1],"copy-step-fail"))_exit(73);
 if(!strcmp(argv[1],"timeout-after-output")||!strcmp(argv[1],"copy-step-timeout")){struct timespec t={8,0};nanosleep(&t,NULL);_exit(74);}
 return 0;
}
