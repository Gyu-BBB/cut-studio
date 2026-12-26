// Pure ownership registry: no process launch, network or filesystem operations.
class SessionRegistry {
  constructor(){this.live=new Set();}
  own(stop){
    let once;
    const cleanup=()=>{
      if(!once)once=Promise.resolve().then(stop).then(()=>{this.live.delete(cleanup);});
      return once;
    };
    this.live.add(cleanup);
    return cleanup;
  }
  async drain(){
    const settled=await Promise.allSettled([...this.live].map(stop=>stop()));
    if(settled.some(x=>x.status==='rejected')||this.live.size)throw Error('owned session cleanup unverified');
  }
  async launch(start){
    try{return await start();}
    catch(error){await this.drain();throw error;}
  }
}
module.exports={SessionRegistry};
