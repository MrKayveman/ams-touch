"""Conservative, read-only P1S printer report interpretation (single original AMS)."""
import json

ACTIVE = {'PREPARE', 'RUNNING', 'PAUSE'}
REST = {'IDLE', 'FINISH', 'FAILED'}
STATE_TTL = 90  # independent of slow humidity reports


def integer(value, low, high):
    if type(value) is str and value.isdecimal() and len(value) <= 8:
        value = int(value)
    return value if type(value) is int and low <= value <= high else None


def mapping(report):
    """Validate the entire mapping, never infer availability from a partial map."""
    if 'ams_mapping2' not in report and 'ams_mapping' not in report:
        return False, None
    candidates = []
    if 'ams_mapping2' in report:
        rows = report['ams_mapping2']
        if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
            return True, None
        slots = set()
        for row in rows:
            if not isinstance(row, dict): return True, None
            a, s = integer(row.get('ams_id'), 0, 255), integer(row.get('slot_id'), 0, 255)
            if (a, s) == (255, 255): continue
            if a != 0 or s not in range(4): return True, None
            slots.add(s)
        candidates.append(slots)
    if 'ams_mapping' in report:
        rows = report['ams_mapping']
        if not isinstance(rows, list) or not 1 <= len(rows) <= 64:
            return True, None
        slots = set()
        for s in rows:
            s = integer(s, -1, 255)
            if s in (-1, 255): continue
            if s not in range(4): return True, None
            slots.add(s)
        candidates.append(slots)
    if any(s != candidates[0] for s in candidates): return True, None
    return True, sorted(candidates[0]) if candidates[0] else None


class PrinterStatus:
    """Called only under Telemetry's lock. Job mappings are advisory, never authorization."""
    def __init__(self):
        self.clear()

    def clear(self):
        self.values = {}
        self.pending = None
        self.reserved = None
        self.last_at = None
        self.last_known_state = None

    def ingest(self, payload, now, received):
        if len(payload) > 1048576: return
        try:
            report = json.loads(payload).get('print')
        except (ValueError, TypeError, AttributeError, RecursionError): return
        if not isinstance(report, dict): return
        old = self.values.get('state', (None, 0))[0]
        new = report.get('gcode_state') if 'gcode_state' in report else old
        if not isinstance(new, str) or new not in ACTIVE | REST: new = None
        present, mapped = mapping(report)
        # Only associate a mapping seen while at rest with the subsequent job.
        # A mapping received during printing may describe a different request.
        if present and old in REST and now-self.values['state'][1] < STATE_TTL and new in REST | ACTIVE:
            self.pending = (mapped, now)
        elif present:
            self.pending = None
        if new in ACTIVE and old not in ACTIVE:
            self.reserved = (self.pending[0] if self.pending and now-self.pending[1] < 120 else None)
            self.pending = None
            for key in ('percent', 'remaining_minutes', 'layer', 'total_layers', 'stage', 'print_stage', 'ams_status', 'tray_now', 'tray_target'):
                self.values.pop(key, None)
        elif new == 'PREPARE' and old in ACTIVE and old != 'PREPARE':
            self.clear()
        elif new not in ACTIVE:
            self.reserved = None
            if old in ACTIVE or new is None: self.pending = None
        if 'gcode_state' in report:
            self.values['state'] = (new, now)
            if new:
                self.last_at = received
                self.last_known_state = new
        for raw, key, hi in [('mc_percent','percent',100),('mc_remaining_time','remaining_minutes',100000),('layer_num','layer',1000000),('total_layer_num','total_layers',1000000),('stg_cur','stage',255),('mc_print_stage','print_stage',255),('ams_status','ams_status',65535)]:
            if raw in report: self.values[key] = (integer(report[raw],0,hi),now)
        ams = report.get('ams')
        if isinstance(ams, dict):
            for raw, key in [('tray_now','tray_now'),('tray_tar','tray_target')]:
                if raw in ams: self.values[key] = (integer(ams[raw],0,255),now)

    def snapshot(self, connection, now):
        def fresh(key):
            value, stamp = self.values.get(key, (None, 0))
            return value if connection == 'listening' and now-stamp < STATE_TTL else None
        state = fresh('state')
        stage, ams, tray = fresh('stage'), fresh('ams_status'), fresh('tray_now')
        label = {'IDLE':'Idle','PREPARE':'Preparing','RUNNING':'Printing' if stage == 0 else 'Running / preparing','PAUSE':'Paused','FINISH':'Completed','FAILED':'Stopped / failed'}.get(state,'Unknown')
        status = ('live' if state else 'stale' if self.last_at else 'waiting') if connection == 'listening' else connection
        # Only positively observed quiescent AMS + state allows automatic admission.
        # A fresh busy state or known AMS movement cannot be manually overridden.
        admission = 'blocked' if state in ACTIVE or (ams is not None and ams not in (0,768)) else 'manual'
        if state in REST and ams == 0 and fresh('print_stage') == 1 and (state == 'IDLE' or tray == 255):
            admission = 'auto'
        # Historical display only. Never promote this value to fresh state or
        # use it to authorize an operation. Reset it at each connection change.
        last_label = {'IDLE':'Idle','PREPARE':'Preparing','RUNNING':'Running',
                      'PAUSE':'Paused','FINISH':'Completed','FAILED':'Stopped / failed'}.get(self.last_known_state)
        result = {'status':status,'state':state,'label':label,'last_read_at':self.last_at,'admission':admission,
                  'last_known_state':self.last_known_state,'last_known_label':last_label,
                  'active_slot':f'A{tray+1}' if state in ACTIVE and tray in range(4) else None,
                  'reserved_slots':[f'A{s+1}' for s in self.reserved] if state in ACTIVE and self.reserved is not None else None,
                  'changing':state in ACTIVE and ams in (258,259,260,261,262,263)}
        for key in ('percent','remaining_minutes','layer','total_layers'):
            result[key] = fresh(key) if state in ACTIVE | {'FINISH'} else None
        return result
