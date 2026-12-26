"""Bounded hosted-only owned process observation; no native worker ABI or policy."""
import os,signal,subprocess,time

class Unverified(RuntimeError):pass

def need(x):
    if not x: raise Unverified('owned process proof refused')

def rows():
    p=subprocess.run(['/bin/ps','-axo','pid=,ppid=,pgid=,uid=,stat=,lstart='],capture_output=True,timeout=3,check=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(len(p.stdout)<=1048576 and not p.stderr)
    out=[]
    for line in p.stdout.decode('ascii','strict').splitlines():
        v=line.split(None,5);need(len(v)==6);a,b,c,d=map(int,v[:4]);out.append((a,b,c,d%(2**32),v[4],v[5]))
    need(bool(out) and len({x[0] for x in out})==len(out));return out

def identity(r):return (r[0],r[3],r[5])
def live(r):return not r[4].startswith('Z')

def peek(proc):
    s=os.waitid(os.P_PID,proc.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
    if s is None or s.si_pid==0:return None
    need(s.si_pid==proc.pid);return s.si_status if s.si_code==os.CLD_EXITED else -s.si_status

class Owned:
    def __init__(self,proc):self.proc=proc;self.pid=proc.pid;self.uid=os.getuid();self.known=set();self.confirmed=False
    def confirm(self):
        # The unreaped child is the new session/group leader. No group signal
        # until identity and session are proven by both kernel and ps.
        need(os.getpgid(self.pid)==os.getsid(self.pid)==self.pid)
        r=rows();leader=[x for x in r if x[0]==self.pid and x[2]==self.pid and x[3]==self.uid and x[1]==os.getpid()];need(len(leader)==1)
        self.known.add(identity(leader[0]));self.confirmed=True
        return self.observe(r)
    def observe(self,sample=None):
        need(self.confirmed)
        sample=rows() if sample is None else sample
        leader=[x for x in sample if x[0]==self.pid];need(len(leader)==1 and identity(leader[0]) in self.known and leader[0][2]==self.pid)
        members=[x for x in sample if x[2]==self.pid];need(all(x[3]==self.uid for x in members))
        self.known.update(identity(x) for x in members)
        parents={x[0] for x in sample if identity(x) in self.known}
        while True:
            new=[x for x in sample if x[1] in parents and x[0] not in parents];need(all(x[3]==self.uid for x in new))
            if not new:break
            self.known.update(identity(x) for x in new);parents.update(x[0] for x in new)
        return [x for x in members if x[0]!=self.pid and live(x)],[x for x in sample if identity(x) in self.known and x[2]!=self.pid and live(x)]
    def normal(self):
        members,escaped=self.observe();need(not members and not escaped and len(self.known)==1)
    def signal(self,sig):
        members,escaped=self.observe()
        if peek(self.proc) is None or members:
            try:os.killpg(self.pid,sig)
            except ProcessLookupError:pass
        for old in escaped:
            current=next((x for x in rows() if identity(x)==identity(old) and live(x)),None)
            if current is not None:
                try:os.kill(current[0],sig)
                except ProcessLookupError:pass
    def cleanup(self):
        # Direct leader must remain unreaped through the final identity check.
        if not self.confirmed:
            # Unconfirmed group: only signal our still-owned direct child, never
            # its numerical pgid or guessed descendants. Proof still fails.
            if peek(self.proc) is None:
                try:os.kill(self.pid,signal.SIGKILL)
                except ProcessLookupError:pass
            self.proc.wait(timeout=3);return False
        for sig,seconds in ((signal.SIGTERM,1),(signal.SIGKILL,2)):
            m,e=self.observe()
            if peek(self.proc) is not None and not m and not e:break
            self.signal(sig);end=time.monotonic()+seconds
            while time.monotonic()<end:
                m,e=self.observe()
                if peek(self.proc) is not None and not m and not e:break
                time.sleep(.05)
        m,e=self.observe();status=peek(self.proc)
        if status is None or m or e:return False
        self.proc.wait(timeout=2)
        final=rows()
        return not any(x[2]==self.pid or identity(x) in self.known for x in final)
