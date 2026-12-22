"""One local, exact two-source native proxy queue with queued-only cancellation."""
from collections import deque
import os
import threading
from uuid import uuid4

from mcp_approved_render import _private
from mcp_approved_short_proxy import ApprovedShortProxyStore
from mcp_read_store import ProjectStore, ReadFault, _id
from proxy_queue_state import cancel_queued_proxies, pop_queued_proxy


class ApprovedProxyBatchStore(ProjectStore):
    def __init__(self,root,approval):
        pid,revision,first,first_hash,second,second_hash=approval
        _id(first);_id(second)
        if first==second:raise ReadFault('INVALID_PROXY_BATCH_APPROVAL')
        super().__init__(root,pin_media=True)
        self._children={}
        self._approval=(pid,revision)
        self._rows=[]
        self._tasks={}
        self._pending=deque()
        self._id=None
        self._worker=None
        self._closed=False
        self._start_requested=False
        try:
            self._privacy()
            for aid,h in ((first,first_hash),(second,second_hash)):
                child=ApprovedShortProxyStore(root,(pid,aid,revision,h))
                self._children[aid]=child
                # Do not re-open any project or media root during batch execution.
                for a,b in ((self._fd,child._fd),(self._media_fd,child._media_fd)):
                    left,right=os.fstat(a),os.fstat(b)
                    if (left.st_dev,left.st_ino)!=(right.st_dev,right.st_ino):
                        raise ReadFault('PROXY_BATCH_ROOT_CHANGED')
        except (OSError,ReadFault):
            self.close()
            raise ReadFault('INVALID_PROXY_BATCH_APPROVAL') from None

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('PROXY_BATCH_ROOT_NOT_PRIVATE')

    def _check_batch(self,batch_id):
        if self._closed or self._id is None or batch_id!=self._id:raise ReadFault('PROXY_BATCH_UNAVAILABLE')

    def _state(self):
        return {'ok':True,'kind':'approved_proxy_batch','batchId':self._id,
                'phase':('complete' if all(r['state'] not in ('queued','running') for r in self._rows)
                         else 'running' if self._start_requested else 'held'),
                'items':[dict(r) for r in self._rows]}

    def queue(self,project_id,expected_revision):
        if (project_id,expected_revision)!=self._approval:raise ReadFault('PROXY_BATCH_NOT_APPROVED')
        with self._lock:
            if self._closed or self._id is not None:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            if not all(any(isinstance(a,dict) and a.get('id')==aid for a in project['assets'])
                       and any(c.get('kind')=='video' and c.get('assetId')==aid for c in project['clips'])
                       for aid in self._children):
                raise ReadFault('PROXY_BATCH_SCOPE')
            self._id=uuid4().hex
            self._rows=[dict(assetId=aid,state='queued') for aid in self._children]
            self._tasks={r['assetId']:r for r in self._rows}
            self._pending.extend(self._rows)
            return self._state()

    def start(self,batch_id):
        with self._lock:
            self._check_batch(batch_id)
            if self._start_requested:raise ReadFault('PROXY_BATCH_ALREADY_STARTED')
            self._start_requested=True
            if self._pending:
                self._worker=threading.Thread(target=self._drain,name='cut-approved-proxy-batch')
                try:self._worker.start()
                except RuntimeError:
                    self._worker=None
                    for row in self._rows:
                        if row['state']=='queued':row['state']='failed'
                    self._pending.clear()
                    self._tasks.clear()
                    raise ReadFault('PROXY_BATCH_WORKER_UNAVAILABLE') from None
            return self._state()

    def status(self,batch_id):
        with self._lock:
            self._check_batch(batch_id)
            return self._state()

    def cancel(self,batch_id,asset_id):
        with self._lock:
            self._check_batch(batch_id)
            if asset_id not in self._children:raise ReadFault('PROXY_BATCH_NOT_APPROVED')
            row=next(r for r in self._rows if r['assetId']==asset_id)
            if row['state']!='queued':raise ReadFault('PROXY_BATCH_ITEM_NOT_QUEUED')
            cancel_queued_proxies(self._rows,self._pending,self._tasks,asset_id)
            return self._state()

    def _drain(self):
        while True:
            with self._lock:
                if self._closed:return
                row=pop_queued_proxy(self._pending,self._tasks)
                if row is None:return
                row['state']='running'
            aid=row['assetId']
            pid,revision=self._approval
            terminal='failed'
            try:
                self._children[aid].apply_approved_short_proxy(pid,aid,revision)
                terminal='complete'
            except Exception:
                # Do not disclose toolchain details or strand the next approved row.
                pass
            finally:
                with self._lock:
                    row['state']=terminal
                    self._tasks.pop(aid,None)

    def close(self):
        with self._lock:
            self._closed=True
            cancel_queued_proxies(self._rows,self._pending,self._tasks)
            worker=self._worker
        if worker is not None:worker.join()
        for child in self._children.values():child.close()
        super().close()
