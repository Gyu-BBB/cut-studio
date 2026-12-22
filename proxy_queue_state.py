"""Shared native proxy FIFO mechanics. Call with the owning queue lock held."""
import contextlib


def pop_queued_proxy(pending, tasks):
    while pending:
        row=pending.popleft()
        if row['state']=='queued' and tasks.get(row['assetId']) is row:
            return row
    return None


def cancel_queued_proxies(rows, pending, tasks, requested=None):
    for row in rows:
        asset_id=row['assetId']
        if row['state']!='queued' or requested is not None and asset_id!=requested:
            continue
        row['state']='cancelled'
        if tasks.get(asset_id) is row:tasks.pop(asset_id,None)
        with contextlib.suppress(ValueError):pending.remove(row)
