"""Local counts of verified, changed profile/RGB selections; never printer analytics."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from .catalog import save_catalog


def load(path):
    try:
        data = json.loads(Path(path).read_text())
        if not isinstance(data, dict) or data.get('version') != 1:
            return []
        rows = data['entries']
        if not isinstance(rows, list):
            return []
    except (OSError, ValueError, TypeError, KeyError):
        return []
    result = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            m, p, c, count, stamp = (row[k] for k in
                ('manufacturer', 'profile', 'color', 'count', 'last_used'))
            if not all(isinstance(x, str) and x.strip() for x in (m, p, c, stamp)):
                continue
            if not re.fullmatch(r'#[0-9A-F]{6}', c) or type(count) is not int or count < 1:
                continue
            dt = datetime.fromisoformat(stamp)
            if dt.tzinfo is None or dt > datetime.now(timezone.utc):
                continue
            key = (m, p, c)
            if key in seen:
                continue
            seen.add(key)
            result.append(dict(manufacturer=m, profile=p, color=c, count=count,
                               last_used=dt.astimezone(timezone.utc).isoformat()))
        except (ValueError, TypeError, KeyError, OverflowError):
            continue
    return result


def ranked(rows):
    # Stable ties: exact catalog identity, then most recent, then count.
    rows = sorted(rows, key=lambda r: (r['manufacturer'], r['profile'], r['color']))
    rows.sort(key=lambda r: r['last_used'], reverse=True)
    rows.sort(key=lambda r: r['count'], reverse=True)
    return rows


def record(path, manufacturer, profile, color):
    """Call only under the shared GUI operation lock after verified change."""
    if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?', color):
        raise ValueError('Invalid verified color')
    color = color[:7].upper()
    rows = load(path)
    row = next((r for r in rows if (r['manufacturer'], r['profile'], r['color']) ==
                (manufacturer, profile, color)), None)
    if row is None:
        row = dict(manufacturer=manufacturer, profile=profile, color=color, count=0)
        rows.append(row)
    row['count'] += 1
    row['last_used'] = datetime.now(timezone.utc).isoformat()
    save_catalog(path, {'version':1, 'entries':rows})


def reset(path):
    save_catalog(path, {'version':1, 'entries':[]})
