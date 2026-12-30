"""Small, generated observations of a sequential simulator session."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from assess import assess, BAD
from exercise import CandidateError, pause_due


def info(current=None, total=None):
    return dict(current_layer=current, total_layer=total)


class Session:
    def __init__(self, supported=True):
        self.rows = []
        self.wire = ['FIRMWARE_NAME:Marlin M115 M105 M114', '::rx: T:22', '::rx: X:5']
        self.clock = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.supported = supported
        self.tag = None
        initial = dict(print_stats=dict(state='standby', info=info()),
                       virtual_sdcard=dict(progress=0, file_position=0, is_active=False))
        objects = 'heater_bed extruder toolhead virtual_sdcard pause_resume print_stats'.split()
        self.add('start', server=dict(klippy_state='ready', klippy_connected=True),
                 printer=dict(state='ready'), inventory=dict(objects=objects), initial=initial)
        self.add('ws', msg=dict(result=dict(status=initial)))
        self.telemetry()
        self.add('dashboard', version='example', text='Standby Position Toolhead Heater Bed 22.0°C')
        console = [(None,None),(0,4),(2,4),(2,5)]+[(3,7)]*5+[(2,7)]*2+[(7,7)]+[(None,None)]*3+[(6,9)]
        for values in console:
            self.add('interactive', info=info(*values) if supported else info())
        for tag, count in [('first',4),('next',2),('plain',0),('invalid',0),('loss',4),
                           ('cancel',4),('repeat',4),('next2',2),('plain2',0)]:
            self.job(tag, count)
        self.add('done')

    def telemetry(self):
        self.add('telemetry', objects=dict(heater_bed=dict(temperature=22),
                 extruder=dict(temperature=22), toolhead=dict(position=[5,0,0])))

    def add(self, kind, **data):
        self.rows.append(dict(kind=kind, time=self.clock.isoformat(), tag=self.tag, **data))
        self.clock += timedelta(milliseconds=100)

    def delta(self, **fields):
        self.add('ws', msg=dict(params=[dict(print_stats=fields, virtual_sdcard=dict(progress=.2))]))

    def sample(self, state, progress, values):
        self.add('http', stats=dict(state=state, filename=self.tag, info=values.copy()),
                 paused=state=='paused', progress=progress)

    def job(self, tag, count):
        self.tag = tag
        self.add('upload')
        self.delta(state='printing', filename=tag)
        self.sample('printing', 0, info())
        self.add('ui', display=['0 of 0','Printing',True])
        for i in range(count+1):
            self.clock += timedelta(seconds=2)
            if i:
                name = 'four' if count==4 else 'two'
                self.wire.append(f'{self.clock.isoformat().replace("+00:00","Z")} DEBUG ::tx: M118 C03_{name}_{i}')
            values = info(i,count) if self.supported and count else info()
            label = f'{i} of {count}' if self.supported else '0 of 0'
            if count:
                if self.supported:
                    self.delta(info=values.copy())
                else:
                    parameter=f'CURRENT_LAYER={i}' if i else f'TOTAL_LAYER={count}'
                    self.wire.extend(['::tx: SET_PRINT_STATS_INFO '+parameter,
                                      '::rx: Unknown command SET_PRINT_STATS_INFO'])
            self.sample('printing', i/6, values)
            self.add('ui', display=[label,'Printing',True])
            if i==2 and tag in ('first','cancel'):
                for state in ('paused','printing'):
                    if tag=='cancel':
                        self.add('control', action='pause' if state=='paused' else 'resume', frontend=True)
                    self.sample(state, .4, values)
                    self.add('ui', display=[label,state.title(),True])
            if i==1 and tag=='loss':
                self.add('interrupt')
                self.wire.extend([self.clock.isoformat().replace('+00:00','Z')+' WARN serial connection closed by peer',
                                  'printer disconnected','FIRMWARE_NAME:Marlin'])
                self.clock += timedelta(milliseconds=200)
                self.delta(state='error')
                self.add('down', state='error', stats=dict(state='error', filename=tag))
                self.add('recovered')
                self.telemetry()
                return
        if tag=='cancel':
            for action in ('pause','cancel'):
                self.add('control', action=action, frontend=True)
        state='cancelled' if tag=='cancel' else 'complete'
        self.delta(state=state)
        self.sample(state, 1, values)
        self.add('ui', display=[None,state.title(),True])
        self.add('terminal', state=state)

    def get(self, tag, kind):
        return [x for x in self.rows if x['tag']==tag and x['kind']==kind]

    def score(self, expected=True, **extra):
        role='candidate' if expected else 'baseline'
        config={'tiers':['core','browser','layers','recovery'], role:{'layers':expected}, **extra}
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)
            (path/'trial').write_text('\n'.join(map(json.dumps,self.rows)))
            (path/'bridge.log').write_text('\n'.join(self.wire))
            return assess(config,role,path)


class Oracle(unittest.TestCase):
    def setUp(self):
        self.s=Session()

    def fails(self, key, **options):
        self.assertEqual(self.s.score(**options)[key]['status'],'FAIL')

    def test_success_with_leading_reset_and_omitted_deltas(self):
        self.assertTrue(all(x['status']=='PASS' for x in self.s.score().values()))

    def test_continuity(self):
        for channel, key in [('http','L07.resume'),('ws','L03.ws'),('ui','L03.ui')]:
            with self.subTest(channel=channel):
                self.s=Session()
                if channel=='http':
                    self.s.get('first','http')[5]['stats']['info']=info()
                elif channel=='ui':
                    self.s.get('first','ui')[5]['display'][0]='0 of 0'
                else:
                    row=self.s.get('first','ws')[3]
                    self.s.rows.insert(self.s.rows.index(row)+1,dict(kind='ws',time=row['time'],
                        msg=dict(params=[dict(print_stats=dict(info=info()))])))
                self.fails(key)

    def test_pause(self):
        self.s.get('first','http')[4]['stats']['info']=info()
        self.fails('L06.pause')

    def test_missing_info_and_keys(self):
        for value in (None,{}):
            row=self.s.get('first','http')[1]['stats']
            if value is None:
                row.pop('info')
            else:
                row['info']=value
            self.fails('L03.http')

    def test_missing_ws(self):
        self.s.rows=[x for x in self.s.rows if x not in self.s.get('next','ws')]
        self.fails('L10.isolation')

    def test_skip(self):
        self.s.get('repeat','http')[4]['stats']['info']=info(4,4)
        self.fails('L03.http')

    def test_stale(self):
        for tag,key in [('next','L10.isolation'),('plain','L11.plain')]:
            self.s.get(tag,'http')[0]['stats']['info']=info(4,4)
            self.fails(key)

    def test_core_premature_completion(self):
        trace=Session(False)
        profile=dict(expected=False,tiers=['core','browser'])
        self.assertEqual(trace.score(**profile)['L09.complete']['status'],'PASS')
        trace.get('repeat','http')[-1]['progress']=0.308
        self.assertEqual(trace.score(**profile)['L09.complete']['status'],'FAIL')

    def test_plain_premature_completion(self):
        self.assertEqual(self.s.score()['L09.complete']['status'],'PASS')
        self.s.get('plain','http')[-1]['progress']=0.3
        self.fails('L09.complete')

    def test_failed_completions(self):
        for tag in 'first next plain invalid repeat next2 plain2'.split():
            for state in ('error','cancelled','printing'):
                with self.subTest(tag=tag,state=state):
                    self.s=Session()
                    self.s.get(tag,'http')[-1]['stats']['state']=state
                    self.s.get(tag,'terminal')[0]['state']=state
                    self.fails('L09.complete')

    def test_abort_and_missing_terminal(self):
        self.s.get('plain','http')[1]['stats']['state']='error'
        self.fails('L09.complete')
        self.s=Session()
        self.s.rows.remove(self.s.get('next','terminal')[0])
        self.fails('L09.complete')

    def test_prior_error_not_used(self):
        self.s.get('next','ws')[-1]['msg']['params'][0]['print_stats']['state']='error'
        self.fails('L13.disconnect',error_seconds=.01)
        self.s.rows.remove(self.s.get('loss','ws')[-1])
        self.fails('L13.disconnect')

    def test_negative_elapsed_and_unrelated_error(self):
        self.s.get('loss','ws')[-1]['time']=self.s.get('loss','interrupt')[0]['time']
        self.fails('L13.disconnect')
        self.s=Session()
        self.s.get('loss','ws')[-1]['msg']['params'][0]['print_stats']['filename']='old'
        self.fails('L13.disconnect')

    def test_no_renewed_progress(self):
        for row in self.s.get('cancel','http')[5:]:
            row['progress']=.4
        self.fails('L15.lifecycle')

    def test_forwarded(self):
        self.s.wire.append('::tx: SET_PRINT_STATS_INFO')
        self.fails('L14.wire')

    def test_marker_alignment(self):
        for kind,key in [('http','L03.http'),('ws','L03.ws')]:
            self.s=Session()
            last=self.s.get('repeat',kind)[-2]
            t=datetime.fromisoformat(last['time'])
            last['time']=(t-timedelta(seconds=.6)).isoformat()
            self.assertEqual(self.s.score()[key]['status'],'PASS')
            last['time']=(t-timedelta(seconds=4)).isoformat()
            self.fails(key)

    def test_missing_or_reordered_markers(self):
        self.s.wire[3],self.s.wire[4]=self.s.wire[4],self.s.wire[3]
        self.fails('L03.ws')
        self.s.wire.pop(4)
        self.fails('L03.http')

    def test_negative_profile(self):
        trace=Session(False)
        results=trace.score(False)
        self.assertFalse(any(x['status'] in BAD for x in results.values()))
        self.assertEqual(results['L03.ws']['status'],'EXPECTED_FAILURE')
        self.assertEqual(self.s.score(False)['L03.ws']['status'],'UNEXPECTED_PASS')

    def test_partial_baseline(self):
        for channel in ('ws','http','ui','missing'):
            with self.subTest(channel=channel):
                self.s=Session(False)
                if channel=='ws':
                    self.s.get('first','ws')[0]['msg']['params'][0]['print_stats']['info']=info(1,4)
                elif channel=='http':
                    self.s.get('first','http')[1]['stats']['info']=info(1,4)
                elif channel=='ui':
                    self.s.get('first','ui')[1]['display'][0]='1 of 4'
                else:
                    self.s.rows.remove(self.s.get('first','ws')[0])
                self.fails('L03.ws',expected=False)

    def test_partial_wire_rejection(self):
        self.s=Session(False)
        self.s.wire=[x for x in self.s.wire if 'TOTAL_LAYER=4' not in x]
        self.fails('L14.wire',expected=False)

    def test_partial_console(self):
        self.s=Session(False)
        self.s.get(None,'interactive')[4]['info']=info(1,2)
        self.fails('L04.console',expected=False)

    def test_truncated(self):
        self.s.rows.pop()
        self.assertRaises(ValueError,self.s.score)

    def test_pause_deadline(self):
        self.assertTrue(pause_due(True,2,3))
        self.assertFalse(pause_due(True,1,9))
        self.assertTrue(pause_due(True,2,12))
        self.assertRaises(CandidateError,pause_due,True,1,61)
        self.assertTrue(pause_due(False,None,5))
