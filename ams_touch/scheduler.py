"""Catalog cadence with explicit one-shot approval until idle telemetry exists."""
import json
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from .catalog import scan, save_catalog
from .operations import operation_lock, OperationBusy

INTERVAL=timedelta(minutes=30)
APPROVAL_TTL=timedelta(seconds=60)

def utcnow(): return datetime.now(timezone.utc)

def status(path,now=None):
    now=now or utcnow()
    try:
        with open(path) as f: data=json.load(f)
        last=datetime.fromisoformat(data['last_sync'])
        brands=data['manufacturers']
        if (last.tzinfo is None or last>now or not isinstance(brands,dict) or not brands
                or any(not isinstance(m,str) or not m.strip() or not isinstance(ps,list) or not ps
                       or any(not isinstance(p,str) or not p.strip() for p in ps)
                       for m,ps in brands.items())):
            raise ValueError('invalid catalog')
    except (OSError,ValueError,TypeError,KeyError):
        return {'due':True,'last_sync':None,'next_sync':None}
    return {'due':now>=last+INTERVAL,'last_sync':last.isoformat(),'next_sync':(last+INTERVAL).isoformat()}

def approve(data_dir,catalog_path,confirm,now=None):
    with operation_lock(data_dir):
        if not status(catalog_path,now)['due']:
            return 'not-due'
        if not confirm(): return 'cancelled'
        now=now or utcnow()
        save_catalog(Path(data_dir)/'refresh-approval.json',{'expires':(now+APPROVAL_TTL).isoformat()})
        return 'approved'

def tick(data_dir,catalog_path,client_factory,now=None):
    try:
        with operation_lock(data_dir):
            now=now or utcnow()
            approval=Path(data_dir)/'refresh-approval.json'
            due=status(catalog_path,now)['due']
            if not approval.exists(): return 'awaiting-idle-confirmation' if due else 'not-due'
            # Consume before any GUI activity. No automatic retry after errors or restart.
            try:
                expires=datetime.fromisoformat(json.loads(approval.read_text())['expires'])
            except (OSError,ValueError,TypeError,KeyError):
                expires=None
            approval.unlink()
            if not due: return 'not-due'
            if expires is None or expires.tzinfo is None or not now<expires<=now+APPROVAL_TTL:
                return 'approval-expired'
            result=scan(client_factory())
            save_catalog(catalog_path,result)
            return 'refreshed'
    except OperationBusy:
        return 'busy'

def watch(data_dir,catalog_path,client_factory):
    previous=None
    while True:
        try:
            result=tick(data_dir,catalog_path,client_factory)
        except Exception:
            # Do not log credentials/HTTP payloads. Approval is already consumed.
            result='refresh-failed; inspect Bambu Studio before approving again'
        if result!=previous:
            print(f'Catalog scheduler: {result}',file=sys.stderr,flush=True)
            previous=result
        time.sleep(5)
