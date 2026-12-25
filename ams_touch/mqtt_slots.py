"""Conservative passive slot snapshots. Never publish, merge deltas, or infer identities."""
import json
import re

SLOT_TTL = 90
FIELDS = ('tray_info_idx', 'tray_color', 'tray_type', 'nozzle_temp_min', 'nozzle_temp_max')


def slot_id(value):
    return int(value) if type(value) in (str, int) and str(value) in ('0','1','2','3') else None


def parse_tray(row):
    if not isinstance(row, dict):
        return None
    slot = slot_id(row.get('id'))
    fid, color, material, low, high = (row.get(k) for k in FIELDS)
    if slot is None or not isinstance(fid, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', fid):
        return None
    if not isinstance(color, str) or not re.fullmatch(r'[A-Fa-f0-9]{6}[Ff]{2}', color):
        return None
    if not isinstance(material, str) or not material or len(material)>64:
        return None
    def temperature(v):
        try:
            return int(v) if type(v) in (int,str) and re.fullmatch(r'[0-9]{1,3}', str(v)) else -1
        except ValueError:
            return -1
    low, high = temperature(low), temperature(high)
    if not 0 < low <= high <= 400:
        return None
    return (slot, fid, color.upper(), material, low, high)


class SlotReport:
    """Only a complete four-tray report can set a snapshot, under Telemetry's lock."""
    def __init__(self):
        self.clear()

    def clear(self,reason="no complete tray report received"):
        self.reason=reason
        self.rows = None
        self.received_at = None
        self.timestamp = None

    def ingest(self, payload, now, received):
        if len(payload)>1048576:
            return
        try:
            ams=json.loads(payload)['print']['ams']
        except (ValueError, KeyError, TypeError, RecursionError):
            return
        if not isinstance(ams, dict):
            self.clear('invalid AMS report structure'); return
        # A reported missing/extra unit, empty tray or reading RFID invalidates the snapshot.
        for field, allowed in [('ams_exist_bits', {'1'}), ('tray_exist_bits', {'f'}), ('tray_reading_bits', {'0'})]:
            if field in ams and str(ams[field]).lower() not in allowed:
                self.clear('AMS unit, tray presence or RFID reading state incompatible'); return
        if 'ams' not in ams:
            return
        units=ams['ams']
        if not isinstance(units,list) or len(units)!=1 or not isinstance(units[0],dict) or type(units[0].get('id')) not in (int,str) or str(units[0]['id'])!='0':
            self.clear('expected exactly one AMS unit with ID 0'); return
        if 'tray' not in units[0]:
            return
        trays=units[0]['tray']
        if not isinstance(trays,list) or len(trays)!=4:
            self.clear('partial tray report (expected four trays)'); return
        rows=[parse_tray(row) for row in trays]
        if any(row is None for row in rows):
            # Report field names only, never the raw values or payload.
            invalid=[str(i+1) for i,row in enumerate(rows) if row is None]
            self.clear('tray record incomplete or invalid at report position(s) '+', '.join(invalid)); return
        if {row[0] for row in rows}!=set(range(4)):
            self.clear('duplicate or missing slot IDs'); return
        self.reason='complete tray report available'
        self.rows=tuple(sorted(rows))
        self.timestamp=now
        self.received_at=received

    def diagnostic(self,now):
        if self.rows is not None and self.snapshot(now) is None:
            return "complete tray report expired (90s TTL)"
        return self.reason

    def snapshot(self, now):
        if self.rows is None or self.timestamp is None or not 0<=now-self.timestamp<SLOT_TTL:
            return None
        return {'rows':self.rows,'received_at':self.received_at}
