"""Hosted-runner process identity checks; does not launch work by import."""
import os,signal,subprocess,time
class OwnershipError(RuntimeError):pass
def need(ok,msg):
    if not ok:raise OwnershipError(msg)
def process_rows():
    p=subprocess.run(['/bin/ps','-axo','pid=,ppid=,pgid=,uid=,stat=,lstart='],capture_output=True,timeout=3,check=True,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    need(len(p.stdout)<=1048576,'process sample cap');out=[]
    for line in p.stdout.decode('ascii','strict').splitlines():
        v=line.split(None,5);need(len(v)==6,'process sample schema');pid,parent,group,uid=map(int,v[:4]);out.append((pid,parent,group,uid%(2**32),v[4],v[5]))
    need(bool(out),'process sample missing');return out
def identity(row):return (row[0],row[3],row[5])
def live(row):return not row[4].startswith('Z')
class Ownership:
    def __init__(self,pid,uid):self.pid=pid;self.uid=uid;self.known=set();self.confirmed=False
    def confirm(self,rows):
        leaders=[r for r in rows if r[0]==r[2]==self.pid and r[3]==self.uid];need(len(leaders)==1,'owned group unconfirmed')
        self.known.add(identity(leaders[0]));self.confirmed=True;return self.observe(rows)
    def observe(self,rows):
        need(self.confirmed,'owned group unconfirmed')
        members=[r for r in rows if r[2]==self.pid];need(all(r[3]==self.uid for r in members),'owned group uid changed')
        need(not members or any(identity(r) in self.known for r in members),'owned group identity changed')
        self.known.update(identity(r) for r in members)
        parents={r[0] for r in rows if identity(r) in self.known}
        while True:
            children=[r for r in rows if r[1] in parents and r[0] not in parents];need(all(r[3]==self.uid for r in children),'owned child uid changed')
            if not children:break
            self.known.update(identity(r) for r in children);parents.update(r[0] for r in children)
        return [r for r in members if live(r)], [r for r in rows if identity(r) in self.known and r[2]!=self.pid and live(r)]
    def remaining(self,rows):return any(self.observe(rows))
    def signal(self,sig):
        members,escaped=self.observe(process_rows())
        if members:
            try:os.killpg(self.pid,sig)
            except ProcessLookupError:pass
        for old in escaped:
            current=next((r for r in process_rows() if identity(r)==identity(old) and live(r)),None)
            if current:
                try:os.kill(current[0],sig)
                except ProcessLookupError:pass

def peek(proc):
    # Retain direct leader unreaped until its observed group closes.
    status=os.waitid(os.P_PID,proc.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
    if status is None or status.si_pid==0:return None
    return status.si_status if status.si_code==os.CLD_EXITED else -status.si_status

def cleanup_owned(proc,owner):
    if not owner.confirmed:return False
    for sig,wait in ((signal.SIGTERM,1.0),(signal.SIGKILL,2.0)):
        if not owner.remaining(process_rows()):break
        owner.signal(sig);until=time.monotonic()+wait
        while time.monotonic()<until:
            if not owner.remaining(process_rows()):break
            time.sleep(.08)
    if owner.remaining(process_rows()):return False
    try:proc.wait(timeout=2)
    except subprocess.TimeoutExpired:return False
    return not owner.remaining(process_rows())
