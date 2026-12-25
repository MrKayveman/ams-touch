"""Read-only optional preset identity lookup against the existing GUI catalog."""
import json
from pathlib import Path


def scalar(value):
    return value[0] if isinstance(value,list) and len(value)==1 else value


def as_temperature(value):
    v=scalar(value)
    try:
        return int(v) if type(v) in (int,str) and str(v).isdecimal() and len(str(v))<=3 else None
    except ValueError:
        return None


def system_matches(root,printer_profile,ids,brands):
    """Resolve only explicit compatible system variants through unique parent names."""
    root=Path(root)
    if not root.is_absolute() or not root.is_dir() or root.is_symlink():
        raise ValueError('invalid system preset directory')
    by_name={}; files=[]
    for path in root.glob('*.json'):
        if path.is_symlink() or not path.is_file() or path.stat().st_size>1024*1024:
            raise ValueError('unsupported system preset file')
        data=json.loads(path.read_text())
        if not isinstance(data,dict):
            raise ValueError('invalid system preset')
        name=data.get('name')
        if isinstance(name,str) and name:
            by_name.setdefault(name,[]).append(data)
            files.append(data)
    result={fid:[] for fid in ids}
    owners={fid:[d for d in files if d.get('filament_id')==fid] for fid in ids}
    keys=('filament_id','filament_vendor','filament_type','nozzle_temperature_range_low','nozzle_temperature_range_high')
    def chain(data):
        seen=set(); layers=[]
        while True:
            name=data['name']
            if name in seen or len(seen)>=32 or len(by_name[name])!=1:
                raise ValueError('ambiguous or cyclic system inheritance')
            seen.add(name); layers.append(data)
            parent=data.get('inherits')
            if parent in (None,''): break
            if not isinstance(parent,str) or len(by_name.get(parent,[]))!=1:
                raise ValueError('missing or ambiguous system parent')
            data=by_name[parent][0]
        values={}
        for layer in reversed(layers):
            for key in keys:
                if layer.get(key) is not None: values[key]=layer[key]
        return values,layers
    # Only inspect exact compatible descendants of the ID owner, not other printer models.
    for fid,defs in owners.items():
        if not defs: continue
        if len(defs)!=1:
            raise ValueError('duplicate system preset ID')
        base=defs[0]
        alias=base['name'].split(' @',1)[0]
        variants=[d for d in files if d['name'].split(' @',1)[0]==alias
                  and isinstance(d.get('compatible_printers'),list)
                  and printer_profile in d['compatible_printers']]
        if len(variants)!=1:
            raise ValueError('compatible system variant missing or ambiguous')
        values,layers=chain(variants[0])
        if not any(d is base for d in layers) or values.get('filament_id')!=fid:
            raise ValueError('compatible variant does not inherit ID')
        vendor=scalar(values.get('filament_vendor'))
        material=scalar(values.get('filament_type'))
        if not isinstance(vendor,str) or not isinstance(material,str) or brands.get(vendor,[]).count(alias)!=1:
            raise ValueError('system preset not uniquely present in GUI catalog')
        result[fid].append((vendor,alias,material,
                            as_temperature(values.get('nozzle_temperature_range_low')),
                            as_temperature(values.get('nozzle_temperature_range_high'))))
    return result


def resolve(root, catalog, report, diagnostic=None, expected_vendor=None, system_root=None, printer_profile=None):
    """Return exact GUI-catalog names or None. No guessed identities or invented profiles.

    Read only the selected account's filament directory, plus its base folder.
    Derived profiles without their own ID are not independent AMS identities.
    """
    def unavailable(reason):
        if diagnostic is not None: diagnostic(reason)
        return None
    if not report or not (root or system_root):
        return unavailable('preset mount or report unavailable')
    try:
        root=Path(root) if root else None
        if root is not None and (not root.is_absolute() or not root.is_dir()):
            return unavailable('preset directory missing or inaccessible')
        brands=json.loads(Path(catalog).read_text())['manufacturers']
        ids={row[1] for row in report['rows']}
        matches={fid:[] for fid in ids}
        for directory in (root, root/'base') if root is not None else ():
            if not directory.exists():
                continue
            if not directory.is_dir() or directory.is_symlink():
                return unavailable('preset subdirectory unsupported')
            for path in directory.glob('*.json'):
                if path.is_symlink() or not path.is_file() or path.stat().st_size>1024*1024:
                    return unavailable('unsupported preset file')
                data=json.loads(path.read_text())
                if not isinstance(data,dict):
                    return unavailable('invalid preset JSON structure')
                fid=data.get('filament_id')
                if not isinstance(fid,str) or fid not in matches:
                    continue
                name=data.get('name')
                vendor=scalar(data.get('filament_vendor'))
                material=scalar(data.get('filament_type'))
                if not isinstance(name,str) or not isinstance(vendor,str) or not isinstance(material,str):
                    return unavailable('matching preset lacks name, vendor or material metadata')
                # The tested GUI shows the alias before the printer/nozzle suffix.
                # Only accept that alias when it exists verbatim under this vendor.
                candidates=brands.get(vendor,[])
                aliases={name, name.split(' @',1)[0]}
                chosen=[p for p in candidates if p in aliases]
                if len(chosen)!=1:
                    return unavailable('matching preset not uniquely named in GUI catalog')
                matches[fid].append((vendor,chosen[0],material,
                                     as_temperature(data.get('nozzle_temperature_range_low')),
                                     as_temperature(data.get('nozzle_temperature_range_high'))))
        if system_root:
            if not printer_profile:
                return unavailable('system preset mount requires exact printer profile')
            try:
                system=system_matches(system_root,printer_profile,ids,brands)
            except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
                return unavailable('system preset lookup or inheritance not uniquely resolved')
            for fid,rows in system.items(): matches[fid].extend(rows)
        slots=[]
        for slot,fid,color,material,low,high in report['rows']:
            # Even identical duplicate ID files are ambiguous: default to the GUI.
            if len(matches[fid])!=1:
                return unavailable(f'Slot {slot+1}: '+('preset ID absent from mounted files' if not matches[fid] else 'duplicate preset ID'))
            vendor,profile,m,l,h=matches[fid][0]
            if expected_vendor is not None and vendor!=expected_vendor:
                return unavailable(f'Slot {slot+1}: reported preset vendor differs from requested manufacturer')
            if (material,low,high)!=(m,l,h):
                return unavailable(f'Slot {slot+1}: material or temperature range differs from preset')
            slots.append({'slot':'A'+str(slot+1),'profile':profile,'color':'#'+color})
        return slots
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
        return unavailable('preset or catalog could not be read/parsed')
