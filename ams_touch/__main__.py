import argparse
import json
import re
import sys
from pathlib import Path
from .pelorus import Pelorus
from .slots import read_slot
from .assign import assign_slot, UnverifiedWrite
from .catalog import scan, save_catalog
from .colors import suggest, load_overrides, remember, rgb
from .operations import operation_lock, OperationBusy
from .scheduler import status, approve, tick, watch

def main():
    p=argparse.ArgumentParser(description='AMS-Touch standalone integration pre-alpha')
    p.add_argument('command',choices=['read-all','read-slot','assign','refresh-catalog','suggest-color','suggest-catalog','catalog-status','approve-refresh','scheduler-tick','watch-catalog','activity','serve'])
    p.add_argument('--data-dir',default='/data')
    p.add_argument('--slot',choices=['A1','A2','A3','A4'])
    p.add_argument('--manufacturer')
    p.add_argument('--profile')
    p.add_argument('--color')
    p.add_argument('--catalog-path',default='/data/filaments.json')
    p.add_argument('--current-color')
    p.add_argument('--overrides-path',default='/data/colors.json')
    p.add_argument('--remember',action='store_true')
    p.add_argument('--apply',action='store_true')
    a=p.parse_args()
    if a.command in ('read-all','refresh-catalog') and a.slot: p.error('read-all does not take --slot')
    if a.command in ('read-slot','assign') and not a.slot: p.error('command requires --slot')
    if a.remember and (a.command!='assign' or not a.color or a.color=='auto'): p.error('--remember requires explicit RGB assignment')
    if a.command=='assign':
        if not (a.apply and a.manufacturer and a.profile and a.color and (a.color=='auto' or re.fullmatch(r'#[0-9a-fA-F]{6}',a.color))):
            p.error('assign requires --apply --manufacturer --profile --color #RRGGBB or auto')
        if not sys.stdin.isatty(): p.error('assign requires an interactive terminal (-it)')
    elif a.command=='suggest-color':
        if not (a.manufacturer and a.profile) or a.apply or a.color or a.slot: p.error('suggest-color requires manufacturer and profile')
    elif any((a.manufacturer,a.profile,a.color,a.apply)):
        p.error('write parameters are only valid with assign')
    try:
        if a.command=='serve':
            from .web import serve
            serve(a.data_dir); return 0
        if a.command=='suggest-color':
            print(json.dumps(suggest(a.manufacturer,a.profile,a.current_color,load_overrides(a.overrides_path)),indent=2)); return 0
        if a.command=='suggest-catalog':
            with open(a.catalog_path) as f: catalog=json.load(f)
            overrides=load_overrides(a.overrides_path)
            print(json.dumps([{'manufacturer':m,'profile':p,**suggest(m,p,overrides=overrides)} for m,ps in catalog['manufacturers'].items() for p in ps],indent=2)); return 0
        if a.command=='catalog-status':
            print(json.dumps(status(a.catalog_path),indent=2)); return 0
        if a.command=='approve-refresh':
            if not sys.stdin.isatty(): p.error('approve-refresh requires an interactive terminal (-it)')
            print(approve(a.data_dir,a.catalog_path,lambda: input('Printer idle, Device tab ready, and GUI reserved for refresh? [yes/no]: ').strip().lower()=='yes')); return 0
        if a.command=='scheduler-tick':
            print(tick(a.data_dir,a.catalog_path,Pelorus)); return 0
        if a.command=='watch-catalog':
            watch(a.data_dir,a.catalog_path,Pelorus); return 0
        if a.command=='activity':
            from .activity import inspect
            with operation_lock(a.data_dir):
                print(json.dumps(inspect(Pelorus()),indent=2))
            return 0
        with operation_lock(a.data_dir):
            # An intervening manual GUI operation invalidates a queued approval.
            (Path(a.data_dir)/'refresh-approval.json').unlink(missing_ok=True)
            return gui_command(a)
    except OperationBusy as exc:
        print(f'BUSY: {exc}',file=sys.stderr); return 4
    except UnverifiedWrite as exc:
        print(f'OUTCOME UNVERIFIED: {exc}',file=sys.stderr); return 2
    except Exception as exc:
        print(f'ABORTED: {exc}. Inspect Bambu Studio before retrying.',file=sys.stderr); return 1

def gui_command(a):
    client=Pelorus()
    if a.command=='refresh-catalog':
        result=scan(client)
        save_catalog(a.catalog_path,result)
        print(json.dumps({k:v for k,v in result.items() if k!='manufacturers'},indent=2))
        print(f'Catalog saved to {a.catalog_path}',file=sys.stderr)
        return 0
    if a.command=='assign':
        result=assign_slot(client,a.slot,a.manufacturer,a.profile,a.color,lambda: input('Printer idle and physical filament matches the requested profile? [yes/no]: ').strip().lower()=='yes',load_overrides(a.overrides_path) if a.color=='auto' else None)
        if a.remember and result['status'] in ('verified-readback','no-change'):
            try: remember(a.overrides_path,a.manufacturer,a.profile,a.color)
            except Exception as exc: print(f'Assignment succeeded, but override not saved: {exc}',file=sys.stderr); print(json.dumps(result,indent=2)); return 3
        print(json.dumps(result,indent=2)); return 0
    names=['A1','A2','A3','A4'] if a.command=='read-all' else [a.slot]
    results=[]
    for name in names:
        print(f'Reading {name}...',file=sys.stderr,flush=True)
        results.append(read_slot(client,name))
    print(json.dumps(results,indent=2))
    print('Read-only inspection complete. No settings submitted.',file=sys.stderr)
    return 0

if __name__=='__main__': sys.exit(main())
