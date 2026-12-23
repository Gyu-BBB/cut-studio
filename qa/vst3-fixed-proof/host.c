/* App-owned fixed test host. No scan, no caller-supplied plugin path. */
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
#define FRAMES 24000
#define CHECK(x) do{if(!(x)){fprintf(stderr,"fixed host check failed at %d\n",__LINE__);return 71;}}while(0)
#define RC(x) CHECK((x)==OK)
static const Steinberg_TUID CID=SMTG_INLINE_UID(0x91D09C91,0xCA16480C,0xBBA78421,0x1956D901);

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
static R h_name(void*x,Steinberg_Vst_String128 n){(void)x;memset(n,0,sizeof(Steinberg_Vst_String128));const char*t="Fixed synthetic host";for(int k=0;t[k];k++)n[k]=t[k];return OK;}
static R h_create(void*x,Steinberg_TUID c,Steinberg_TUID i,void**o){(void)x;(void)c;(void)i;if(o)*o=NULL;return NO;}
static Steinberg_Vst_IHostApplicationVtbl HOST_V={h_q,h_a,h_r,h_name,h_create};
static Steinberg_Vst_IHostApplication HOST={&HOST_V};

static float outputs[3][FRAMES][2];
static float copy_input[FRAMES][2];
static int run(Steinberg_IPluginFactory*f,Memory*state,Memory*save,int run_id,const float (*provided)[2]){
 C*c=NULL;P*p=NULL;RC(f->lpVtbl->createInstance(f,CID,Steinberg_Vst_IComponent_iid,(void**)&c));CHECK(c);
 RC(c->lpVtbl->initialize(c,(Steinberg_FUnknown*)&HOST));
 RC(c->lpVtbl->queryInterface(c,Steinberg_Vst_IAudioProcessor_iid,(void**)&p));CHECK(p);
 RC(c->lpVtbl->setIoMode(c,Steinberg_Vst_IoModes_kOfflineProcessing));
 CHECK(c->lpVtbl->getBusCount(c,AUDIO,IN)==1&&c->lpVtbl->getBusCount(c,AUDIO,OUT)==1);
 struct Steinberg_Vst_BusInfo bi,bo;RC(c->lpVtbl->getBusInfo(c,AUDIO,IN,0,&bi));RC(c->lpVtbl->getBusInfo(c,AUDIO,OUT,0,&bo));CHECK(bi.channelCount==2&&bo.channelCount==2);
 Steinberg_Vst_SpeakerArrangement ar=Steinberg_Vst_kSpeakerL|Steinberg_Vst_kSpeakerR;
 RC(p->lpVtbl->setBusArrangements(p,&ar,1,&ar,1));RC(p->lpVtbl->canProcessSampleSize(p,F32));
 struct Steinberg_Vst_ProcessSetup setup={OFF,F32,256,48000};
 RC(p->lpVtbl->setupProcessing(p,&setup));RC(c->lpVtbl->activateBus(c,AUDIO,IN,0,1));RC(c->lpVtbl->activateBus(c,AUDIO,OUT,0,1));
 if(state){state->pos=0;RC(c->lpVtbl->setState(c,&state->api));}
 RC(c->lpVtbl->setActive(c,1));RC(p->lpVtbl->setProcessing(p,1));
 for(int offset=0;offset<FRAMES;offset+=256){
  int count=FRAMES-offset<256?FRAMES-offset:256;
  float in[2][256],out[2][256];float*in_p[]={in[0],in[1]},*out_p[]={out[0],out[1]};
  for(int k=0;k<count;k++){int n=offset+k;in[0][k]=provided?provided[n][0]:(float)((n*17%511)-255)/256.f;in[1][k]=provided?provided[n][1]:(float)((n*31%509)-254)/256.f;out[0][k]=out[1][k]=12345.f;}
  struct Steinberg_Vst_AudioBusBuffers ib={0},ob={0};ib.numChannels=ob.numChannels=2;ib.Steinberg_Vst_AudioBusBuffers_channelBuffers32=in_p;ob.Steinberg_Vst_AudioBusBuffers_channelBuffers32=out_p;
  struct Steinberg_Vst_ProcessData d={0};d.processMode=OFF;d.symbolicSampleSize=F32;d.numSamples=count;d.numInputs=d.numOutputs=1;d.inputs=&ib;d.outputs=&ob;
  RC(p->lpVtbl->process(p,&d));
  for(int k=0;k<count;k++)for(int ch=0;ch<2;ch++)outputs[run_id][offset+k][ch]=out[ch][k];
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
 CHECK(argc==2);
 const bool native_copy=!strcmp(argv[1],"copy")||!strcmp(argv[1],"copy-fail")||!strcmp(argv[1],"copy-timeout");
 CHECK(native_copy||!strcmp(argv[1],"proof")||!strcmp(argv[1],"fail-after-output")||!strcmp(argv[1],"timeout-after-output"));
 if(native_copy)CHECK(fread(copy_input,1,sizeof(copy_input),stdin)==sizeof(copy_input)&&fgetc(stdin)==EOF);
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
 Memory desired={{&STREAM},1,{'C','S','G','1',2,0,0,0},0,8};
 Memory saved={{&STREAM},1,{0},0,0};
 if(native_copy)CHECK(run(f,&desired,&saved,0,copy_input)==0);
 else{CHECK(run(f,NULL,NULL,0,NULL)==0);CHECK(run(f,&desired,&saved,1,NULL)==0);CHECK(run(f,&saved,NULL,2,NULL)==0);
   CHECK(!memcmp(outputs[1],outputs[2],sizeof(outputs[1])));}
 CHECK(!memcmp(saved.bytes,desired.bytes,8));
 CHECK(f->lpVtbl->release(f)==0);CHECK(exit_module());CFBundleUnloadExecutable(bundle);CFRelease(bundle);
 const size_t output_size=native_copy?sizeof(outputs[0]):sizeof(outputs);
 CHECK(fwrite(saved.bytes,1,8,stdout)==8&&fwrite(outputs,1,output_size,stdout)==output_size);CHECK(fflush(stdout)==0);
 if(!strcmp(argv[1],"fail-after-output")||!strcmp(argv[1],"copy-fail"))_exit(73);
 if(!strcmp(argv[1],"timeout-after-output")||!strcmp(argv[1],"copy-timeout")){struct timespec t={8,0};nanosleep(&t,NULL);_exit(74);}
 return 0;
}
