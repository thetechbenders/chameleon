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
STATES=BAD|{'NOT_RUN','PASS','EXPECTED_FAILURE'}

def classify(passed,expected=False,known=False):
    if passed:
        return 'UNEXPECTED_PASS' if expected else 'PASS'
    return 'EXPECTED_FAILURE' if expected and known else 'FAIL'

def change(a,b):
    success={'PASS','UNEXPECTED_PASS'}
    failure={'FAIL','EXPECTED_FAILURE'}
    if a in success and b in success:
        return 'unchanged passing'
    if a==b=='EXPECTED_FAILURE':
        return 'unchanged expected absence'
    if a in failure and b in success:
        return 'newly passing'
    if a in success and b in failure:
        return 'newly failing'
    if a in failure and b in failure:
        return 'still failing'
    return 'inconclusive'

def empty():
    return {key:dict(status='NOT_RUN',observed=None) for key in IDS}

def pair(info):
    if not isinstance(info,dict):
        return ['missing','missing']
    return [info.get(k,'missing') for k in ('current_layer','total_layer')]

def compact(seq):
    out=[]
    for v in seq:
        if not out or out[-1]!=v:
            out.append(v)
    return out

def leading(values,unknown):
    from itertools import dropwhile
    return list(dropwhile(lambda v:v==unknown,values))

def assess(c,role,d):
    rows=[json.loads(line) for line in (d/'trial').read_text().splitlines()]
    require(rows and rows[-1]['kind'] in ('done','failure'),'incomplete observation stream')
    failed=rows[-1]['kind']=='failure'
    wire=(d/'bridge.log').read_text() if (d/'bridge.log').exists() else ''
    tests=empty()
    tiers=c['tiers']
    def events(kind,tag=None):
        return [x for x in rows if x['kind']==kind and (tag is None or x.get('tag')==tag)]
    def score(key,ok,evidence,expected=False,known=False):
        tests[key]=dict(status=classify(bool(ok),expected,known),observed='PASS' if ok else 'FAIL',
                        time=rows[-1]['time'],evidence=evidence)
    start=next(iter(events('start')),None)
    if not start:
        score('api.ready',False,rows[-1])
        return tests
    initial=start.get('initial',{})
    null=[None,None]
    score('firmware',all(x in wire for x in ['M115','FIRMWARE_NAME:Marlin','M105','M114']) and
          re.search('::rx: +T:',wire) and re.search('::rx: +X:',wire),'bridge.log')
    tel=events('telemetry')
    score('telemetry',tel and all(all(isinstance(x['objects'].get(k,{}).get('temperature'),(int,float)) for k in ('heater_bed','extruder'))
          and len((x['objects'].get('toolhead',{}).get('position') or []))>=3 for x in tel),'trial telemetry')
    score('api.ready',start['server'].get('klippy_state')=='ready' and start['server'].get('klippy_connected')
          and start['printer'].get('state')=='ready' and initial.get('print_stats',{}).get('state')=='standby',start['server'])
    obj=set(start['inventory'].get('objects',[]))
    score('api.objects',{'print_stats','virtual_sdcard','toolhead','extruder','heater_bed','pause_resume'}<=obj
          and {'progress','file_position','is_active'}<=initial.get('virtual_sdcard',{}).keys(),sorted(obj))
    tag='initial'
    changes={}
    windows={}
    for x in rows:
        if x['kind']=='upload':
            tag=x.get('tag')
        windows.setdefault(tag,[]).append(x)
        if x['kind']=='ws' and 'params' in x['msg']:
            changes.setdefault(tag,[]).append(x['msg']['params'][0])
    sub=next(iter(events('ws')),{'msg':{}})['msg'].get('result',{}).get('status',{})
    score('api.subscription',sub.get('print_stats',{}).get('state')=='standby' and 'progress' in sub.get('virtual_sdcard',{}),sub)
    def ws_states(tag):
        return [x['print_stats']['state'] for x in changes.get(tag,[]) if 'state' in x.get('print_stats',{})]
    score('api.delta','printing' in ws_states('cancel') and any('progress' in x.get('virtual_sdcard',{}) for x in changes.get('cancel',[])),ws_states('cancel'))
    def states(tag):
        return compact([x['stats'].get('state') for x in events('http',tag)])
    cancel=events('http','cancel')
    phases=states('cancel')
    score('L08.cancel',phases[-1:]==['cancelled'],phases)
    required=['repeat']
    if 'layers' in tiers:
        required+=['first','next','plain','invalid','next2','plain2']
    def completed(t):
        terminal=events('terminal',t)
        phases=states(t)
        return (phases in (['printing','complete'], ['printing','paused','printing','complete'])
                and events('http',t)[-1].get('progress')==1
                and len(terminal)==1 and terminal[0].get('state')=='complete'
                and not {'error','cancelled'}.intersection(ws_states(t)))
    incomplete=[t for t in required if not completed(t)]
    score('L09.complete',not incomplete,dict(incomplete=incomplete))
    paused=[i for i,x in enumerate(cancel) if x.get('paused') and x['stats'].get('state')=='paused']
    moving=lambda xs:[x['progress'] for x in xs if isinstance(x.get('progress'),(float,int)) and x['stats'].get('state')=='printing']
    spans=[]
    if paused:
        for segment in (cancel[:paused[0]],cancel[paused[0]+1:]):
            values=moving(segment)
            spans.append(len(values)>1 and max(values)>min(values))
    score('L15.lifecycle',phases[:3]==['printing','paused','printing'] and spans==[True,True] and
          phases[-1:]==['cancelled'] and states('repeat')==['printing','complete'],dict(states=phases,progress=spans))
    def ui(tag):
        return [x['display'] for x in events('ui',tag) if x['display'][2]]
    browser='browser' in tiers
    if browser and events('browser_error'):
        for k in (TIERS['browser']+' '+(TIERS['combined'] if 'layers' in tiers else '')).split():
            tests[k]=dict(status='BLOCKED',observed=None,evidence=events('browser_error')[0])
    elif browser and events('dashboard'):
        dashboard=events('dashboard')[0]
        score('ui.ready',all(s in dashboard['text'] for s in ('Standby','Position','Heater Bed','°C','Toolhead')) and
              re.search(r'\d+\.\d+°C',dashboard['text']),dashboard['version'])
        shown=compact([x[1] for x in ui('cancel') if x[1]])
        clicks=[x['action'] for x in events('control') if x['frontend']]
        score('ui.controls',shown[:3]==['Printing','Paused','Printing'] and 'Cancelled' in shown and
              clicks==['pause','resume','pause','cancel'],dict(shown=shown,clicks=clicks))
    elif browser and not failed:
        score('ui.ready',False,'missing dashboard')
        score('ui.controls',False,'missing dashboard')
    if 'recovery' in tiers:
        parse=datetime.datetime.fromisoformat
        loss=windows.get('loss',[])
        begin=next((i for i,x in enumerate(loss) if x['kind']=='interrupt'),None)
        end=next((i for i,x in enumerate(loss) if x['kind']=='recovered'),None)
        interval=loss[begin+1:end] if begin is not None and end is not None and begin<end else []
        elapsed=None
        down=False
        if interval:
            at,until=parse(loss[begin]['time']),parse(loss[end]['time'])
            closes=[parse(t) for t in re.findall(r'(\d{4}-\S+Z) +WARN .*serial connection closed by peer',wire)]
            close=next((t for t in closes if at<=t<=until),None)
            job=next((x['stats'].get('filename') for x in reversed(loss[:begin])
                      if x['kind']=='http' and x['stats'].get('state')=='printing'),None)
            for x in interval:
                if x['kind']=='down' and x['state']=='error' and x['stats'].get('filename')==job:
                    down |= x['stats'].get('state')=='error' and bool(job)
                delta=x.get('msg',{}).get('params',[{}])[0].get('print_stats',{})
                if delta.get('state')=='error' and delta.get('filename',job)==job and close and elapsed is None:
                    observed=parse(x['time'])
                    if observed<=until:
                        elapsed=(observed-close).total_seconds()
        timed=down and elapsed is not None and 0<=elapsed<=c.get('error_seconds',float('inf'))
        score('L13.disconnect',timed,dict(ws_observation_seconds=elapsed,server_error=down))
        score('L13.reconnect',interval and down and any(x['kind']=='telemetry' for x in loss[end+1:])
              and wire.rfind('FIRMWARE_NAME:Marlin')>wire.rfind('printer disconnected')>=0
              and tests['L15.lifecycle']['status']=='PASS','trial recovered + bridge.log')
        score('L13.subscription',elapsed is not None and elapsed>=0 and 'complete' in ws_states('repeat'),ws_states('repeat'))
    if failed:
        # Never attribute failures to later operations that were not attempted.
        skipped=[]
        if 'cancel' not in windows:
            skipped+=['api.delta','L08.cancel','L15.lifecycle','ui.controls']
        if 'loss' not in windows:
            skipped+=TIERS['recovery'].split()
        if not any(t in windows for t in required):
            skipped.append('L09.complete')
        for key in skipped:
            if tests[key]['status']!='BLOCKED':
                tests[key]=dict(status='NOT_RUN',observed=None)
        score(rows[-1].get('test','api.ready'),False,rows[-1])
        return tests
    if 'layers' not in tiers:
        return tests
    expected=not c[role]['layers']
    tx=len(re.findall('::tx:.*SET_PRINT_STATS_INFO',wire))
    unknown=len(re.findall('::rx:.*Unknown command.*SET_PRINT_STATS_INFO',wire))
    def pairs(tag):
        return compact([pair(x['stats'].get('info')) for x in events('http',tag)])
    def deltas(tag):
        # Omission means unchanged. An explicit reset is an observation.
        return [pair(x['print_stats']['info']) for x in changes.get(tag,[]) if 'info' in x.get('print_stats',{})]
    def valid(values):
        return leading(values,null)
    def seq(n):
        return [[i,n] for i in range(n+1)]
    console=[pair(x.get('info')) for x in events('interactive')]
    observed_jobs=required+['cancel']+(['loss'] if 'recovery' in tiers else [])
    def absent(t):
        shown=[v for v,st,_ in ui(t) if st in ('Printing','Paused')]
        return (pairs(t)==[null] and 'printing' in ws_states(t)
                and all(v==null for v in deltas(t))
                and (not browser or bool(shown) and all(v=='0 of 0' for v in shown)))
    # Both full four-layer and two-layer files must actually reach the wire
    # before absence can be treated as the expected historical behavior.
    forwarded=re.findall(r'::tx:.*SET_PRINT_STATS_INFO (\w+=\d+)',wire)
    rejected=all(forwarded.count(f'TOTAL_LAYER={n}')>=2 for n in (2,4))
    rejected &= all(forwarded.count(f'CURRENT_LAYER={n}')>=2 for n in range(1,5))
    known=(not failed and tx==unknown and rejected and len(console)==16 and all(v==null for v in console)
           and pair(sub.get('print_stats',{}).get('info'))==null
           and all(v==null for v in deltas('initial'))
           and all(absent(t) for t in observed_jobs))
    def layer(k,ok,evidence):
        score(k,ok,evidence,expected,known)
    full=['first','repeat']
    http=[pairs(t) for t in full]
    ws=[deltas(t) for t in full]
    score('L01.initial',pair(initial.get('print_stats',{}).get('info'))==null and pair(sub.get('print_stats',{}).get('info'))==null,'trial start + ws')
    layer('L02.total',all([0,4] in x for x in http),http)
    def aligned(t,channel,count):
        # The embedded bridge timestamp immediately precedes DEBUG, not Docker's prefix.
        name='four' if count==4 else 'two'
        rows=windows.get(t,[])
        if not rows or not events('terminal',t):
            return False
        parse=datetime.datetime.fromisoformat
        first=parse(rows[0]['time'])
        last=parse(events('terminal',t)[0]['time'])
        markers=[(int(i),parse(ts)) for ts,i in re.findall(
            rf'(\d{{4}}-\S+Z) +DEBUG .*::tx:.*M118 C03_{name}_(\d+)',wire)
            if first<=parse(ts)<=last]
        if [i for i,_ in markers]!=list(range(1,count+1)) or markers!=sorted(markers,key=lambda m:m[1]):
            return False
        for row in rows:
            if row['kind']!=channel:
                continue
            if channel=='http':
                value=row['stats'].get('info')
            else:
                value=row['msg'].get('params',[{}])[0].get('print_stats',{}).get('info')
            i=pair(value)[0]
            if type(i) is int and 1<=i<=count and (markers[i-1][1]-parse(row['time'])).total_seconds()>1:
                return False
        return True
    def ordered(t,channel,count):
        values=pairs(t) if channel=='http' else deltas(t)
        return valid(values)==seq(count) and aligned(t,channel,count)
    layer('L03.http',all(ordered(t,'http',4) for t in full),http)
    layer('L03.ws',all(ordered(t,'ws',4) for t in full),ws)
    layer('L04.console',len(console)==16 and console[4]==[3,7] and console[-1]==[6,9],console)
    layer('L05.independent',console[:4]==[null,[0,4],[2,4],[2,5]],console[:4])
    held=[pair(x['stats'].get('info')) for x in events('http','first') if x.get('paused')]
    def continuous(t):
        active=[pair(x['stats'].get('info')) for x in events('http',t)
                if x['stats'].get('state') in ('printing','paused')]
        return null not in valid(active) and null not in valid(deltas(t))
    layer('L06.pause',held and all(x==[2,4] for x in held),compact(held))
    layer('L07.resume',states('first')[:3]==['printing','paused','printing'] and valid(http[0])==seq(4)
          and continuous('first') and continuous('cancel'),states('first'))
    second=[pairs(t) for t in ('next','next2')]
    layer('L10.isolation',all(ordered(t,ch,2) for ch in ('http','ws') for t in ('next','next2')),second)
    score('L11.plain',all(pairs(t)==[null] and 'printing' in ws_states(t) and all(v==null for v in deltas(t)) for t in ('plain','plain2')),'trial plain + plain2')
    layer('L12.bounds',console[5:15]==[[3,7]]*4+[[2,7]]*2+[[7,7]]+[null]*3 and pairs('invalid')==[null] and completed('invalid'),console[5:15])
    layer('L14.wire',tx==unknown==0 and 'M118 C03_four_4' in wire,dict(forwarded=tx,unknown=unknown))
    if browser and not events('browser_error'):
        def display(t):
            values=[v for v,st,_ in ui(t) if st in ('Printing','Paused')]
            return leading(compact(values),'0 of 0')
        def correct(t,n):
            return display(t)==[f'{i} of {n}' for i in range(n+1)]
        layer('L03.ui',all(correct(t,4) for t in full) and '0 of 0' not in display('cancel')
              and ['2 of 4','Paused',True] in ui('first'),[display(t) for t in full])
        layer('L10.ui',all(correct(t,2) for t in ('next','next2')),[display(t) for t in ('next','next2')])
    return tests
