"""Pure evidence checks. Only the known, fully absent layer profile may xfail."""
import datetime, json, re
from build import require

TIERS={
 'core':'firmware telemetry api.ready api.objects api.subscription api.delta L08.cancel L09.complete L15.lifecycle',
 'browser':'ui.ready ui.controls',
 'recovery':'L13.disconnect L13.reconnect L13.subscription',
 'layers':'L01.initial L02.total L03.http L03.ws L04.console L05.independent L06.pause L07.resume L10.isolation L11.plain L12.bounds L14.wire',
 'combined':'L03.ui L10.ui'}
IDS=[x for group in TIERS.values() for x in group.split()]
BAD={'FAIL','UNEXPECTED_PASS','INFRASTRUCTURE_ERROR','BLOCKED'}
STATES=BAD|{'NOT_RUN','PASS','EXPECTED_FAILURE','UNSUPPORTED'}

def classify(passed,expected=False,known=False):
    if passed:
        return 'UNEXPECTED_PASS' if expected else 'PASS'
    return 'EXPECTED_FAILURE' if expected and known else 'FAIL'

def change(a,b):
    if a==b=='PASS':
        return 'unchanged passing'
    if a==b and a in ('UNSUPPORTED','EXPECTED_FAILURE'):
        return 'unchanged unsupported'
    if a in ('FAIL','EXPECTED_FAILURE','UNSUPPORTED') and b in ('PASS','UNEXPECTED_PASS'):
        return 'newly passing'
    if a in ('PASS','UNEXPECTED_PASS') and b in ('FAIL','UNSUPPORTED','EXPECTED_FAILURE'):
        return 'newly failing'
    return 'unchanged failure' if a==b=='FAIL' else 'inconclusive'

def empty():
    return {key:dict(status='NOT_RUN',observed=None) for key in IDS}

def pair(info):
    return [info.get(k,'missing') for k in ('current_layer','total_layer')]

def compact(seq):
    out=[]
    for v in seq:
        if not out or out[-1]!=v:
            out.append(v)
    return out

def assess(c,role,d):
    rows=[json.loads(line) for line in (d/'trial').read_text().splitlines()]
    require(rows[-1]['kind']=='done','incomplete observation stream')
    wire=(d/'bridge.log').read_text()
    tests=empty()
    tiers=c['tiers']
    def events(kind,tag=None):
        return [x for x in rows if x['kind']==kind and (tag is None or x.get('tag')==tag)]
    def score(key,ok,evidence,expected=False,known=False):
        tests[key]=dict(status=classify(bool(ok),expected,known),observed='PASS' if ok else 'FAIL',
                        time=rows[-1]['time'],evidence=evidence)
    start=events('start')[0]
    initial=start['initial']
    null=[None,None]
    score('firmware',all(x in wire for x in ['M115','FIRMWARE_NAME:Marlin','M105','M114']) and
          re.search('::rx: +T:',wire) and re.search('::rx: +X:',wire),'bridge.log')
    tel=events('telemetry')
    score('telemetry',tel and all(all(isinstance(x['objects'][k]['temperature'],(int,float)) for k in ('heater_bed','extruder'))
          and len(x['objects']['toolhead']['position'])>=3 for x in tel),'trial telemetry')
    score('api.ready',start['server']['klippy_state']=='ready' and start['server']['klippy_connected']
          and start['printer']['state']=='ready' and initial['print_stats']['state']=='standby',start['server'])
    obj=set(start['inventory']['objects'])
    score('api.objects',{'print_stats','virtual_sdcard','toolhead','extruder','heater_bed','pause_resume'}<=obj
          and {'progress','file_position','is_active'}<=initial['virtual_sdcard'].keys(),sorted(obj))
    tag='initial'
    changes={}
    for x in rows:
        if x['kind']=='upload':
            tag=x['tag']
        if x['kind']=='ws' and 'params' in x['msg']:
            changes.setdefault(tag,[]).append(x['msg']['params'][0])
    sub=events('ws')[0]['msg'].get('result',{}).get('status',{})
    score('api.subscription',sub.get('print_stats',{}).get('state')=='standby' and 'progress' in sub.get('virtual_sdcard',{}),sub)
    def ws_states(tag):
        return [x['print_stats']['state'] for x in changes.get(tag,[]) if 'state' in x.get('print_stats',{})]
    score('api.delta','printing' in ws_states('cancel') and any('progress' in x.get('virtual_sdcard',{}) for x in changes.get('cancel',[])),ws_states('cancel'))
    def states(tag):
        return compact([x['stats']['state'] for x in events('http',tag)])
    cancel=events('http','cancel')
    phases=states('cancel')
    score('L08.cancel',phases[-1]=='cancelled',phases)
    score('L09.complete',all(states(t)[-1]=='complete' for t in (['first','repeat'] if 'layers' in tiers else ['repeat'])),states('repeat'))
    paused=[i for i,x in enumerate(cancel) if x['paused'] and x['stats']['state']=='paused']
    moving=lambda xs:[x['progress'] for x in xs if x['stats']['state']=='printing']
    spans=[]
    if paused:
        for segment in (cancel[:paused[0]],cancel[paused[0]+1:]):
            values=moving(segment)
            spans.append(len(values)>1 and max(values)>min(values))
    score('L15.lifecycle',phases[:3]==['printing','paused','printing'] and spans==[True,True] and
          phases[-1]=='cancelled' and states('repeat')==['printing','complete'],dict(states=phases,progress=spans))
    def ui(tag):
        return [x['display'] for x in events('ui',tag) if x['display'][2]]
    browser='browser' in tiers
    if browser and events('browser_error'):
        for k in (TIERS['browser']+' '+(TIERS['combined'] if 'layers' in tiers else '')).split():
            tests[k]=dict(status='BLOCKED',observed=None,evidence=events('browser_error')[0])
    elif browser:
        dashboard=events('dashboard')[0]
        score('ui.ready',all(s in dashboard['text'] for s in ('Standby','Position','Heater Bed','°C','Toolhead')) and
              re.search(r'\d+\.\d+°C',dashboard['text']),dashboard['version'])
        shown=compact([x[1] for x in ui('cancel') if x[1]])
        clicks=[x['action'] for x in events('control') if x['frontend']]
        score('ui.controls',shown[:3]==['Printing','Paused','Printing'] and 'Cancelled' in shown and
              clicks==['pause','resume','pause','cancel'],dict(shown=shown,clicks=clicks))
    if 'recovery' in tiers:
        parse=datetime.datetime.fromisoformat
        closed=re.search(r'(\d{4}-\S+Z) +WARN .*serial connection closed by peer',wire)
        errors=[x for x in events('ws') if x['msg'].get('params',[{}])[0].get('print_stats',{}).get('state')=='error']
        elapsed=(parse(errors[0]['time'])-parse(closed[1])).total_seconds() if closed and errors else None
        down=any(x['state']=='error' and x['stats']['state']=='error' for x in events('down'))
        score('L13.disconnect',down and elapsed is not None and elapsed<=c.get('error_seconds',float('inf')),
              dict(ws_observation_seconds=elapsed,server_error=down))
        score('L13.reconnect',events('recovered') and len(tel)>1 and wire.rfind('FIRMWARE_NAME:Marlin')>wire.rfind('printer disconnected')
              and tests['L15.lifecycle']['status']=='PASS','trial recovered + bridge.log')
        score('L13.subscription','error' in ws_states('loss') and 'complete' in ws_states('repeat'),ws_states('repeat'))
    if 'layers' not in tiers:
        return tests
    expected=not c[role]['layers']
    tx=len(re.findall('::tx:.*SET_PRINT_STATS_INFO',wire))
    unknown=len(re.findall('::rx:.*Unknown command.*SET_PRINT_STATS_INFO',wire))
    def pairs(tag):
        return compact([pair(x['stats']['info']) for x in events('http',tag)])
    def deltas(tag):
        return [pair(x['print_stats']['info']) for x in changes[tag] if 'info' in x.get('print_stats',{})]
    def valid(v):
        return [x for x in v if x!=null]
    def seq(n):
        return [[i,n] for i in range(n+1)]
    console=[pair(x['info']) for x in events('interactive')]
    known=tx>0 and unknown>0 and all(pair(x['stats']['info'])==null for x in events('http')) and all(v==null for v in console)
    def layer(k,ok,evidence):
        score(k,ok,evidence,expected,known)
    full=['first','repeat']
    http=[pairs(t) for t in full]
    ws=[deltas(t) for t in full]
    score('L01.initial',pair(initial['print_stats']['info'])==null and pair(sub['print_stats']['info'])==null,'trial start + ws')
    layer('L02.total',all([0,4] in x for x in http),http)
    layer('L03.http',all(valid(x)==seq(4) for x in http),http)
    layer('L03.ws',all(valid(x)==seq(4) for x in ws),ws)
    layer('L04.console',console[4]==[3,7] and console[-1]==[6,9],console)
    layer('L05.independent',console[:4]==[null,[0,4],[2,4],[2,5]],console[:4])
    held=[pair(x['stats']['info']) for x in events('http','first') if x['paused']]
    layer('L06.pause',held and all(x==[2,4] for x in held),compact(held))
    layer('L07.resume',states('first')[:3]==['printing','paused','printing'] and valid(http[0])==seq(4),states('first'))
    second=[pairs(t) for t in ('next','next2')]
    layer('L10.isolation',all(valid(x)==seq(2) for x in second) and all(valid(deltas(t))==seq(2) for t in ('next','next2')),second)
    score('L11.plain',all(pairs(t)==[null] for t in ('plain','plain2')),'trial plain + plain2')
    layer('L12.bounds',console[5:15]==[[3,7]]*4+[[2,7]]*2+[[7,7]]+[null]*3 and pairs('invalid')==[null] and states('invalid')[-1]=='complete',console[5:15])
    layer('L14.wire',tx==unknown==0 and 'M118 C03_four_4' in wire,dict(forwarded=tx,unknown=unknown))
    if browser and not events('browser_error'):
        def display(t):
            return compact([x[0] for x in ui(t) if x[0] and x[0]!='0 of 0'])
        def correct(t,n):
            return display(t)==[f'{i} of {n}' for i in range(n+1)]
        layer('L03.ui',all(correct(t,4) for t in full) and ['2 of 4','Paused',True] in ui('first'),[display(t) for t in full])
        layer('L10.ui',all(correct(t,2) for t in ('next','next2')),[display(t) for t in ('next','next2')])
    return tests
