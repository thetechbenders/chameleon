"""Bounded observations of one verified simulator stack."""
import datetime, json, re, sys, threading, time
from pathlib import Path as P
import requests
from stack import dc
from build import ROOT, require

root=None
active_job=None
finished=False
s=requests.Session()
s.trust_env=False
lock=threading.Lock()
page=None

def record(kind,**kw):
    global finished
    with lock:
        if finished:
            return
        finished=kind in ('done','failure')
        now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds')
        print(json.dumps(dict(time=now,kind=kind,**kw)),flush=True)

def api(path,**kwargs):
    r=s.request('POST' if kwargs else 'GET',root+'/'+path,allow_redirects=False,timeout=24,**kwargs)
    r.raise_for_status()
    payload=r.json()
    if isinstance(payload,dict) and 'error' in payload:
        raise CandidateError('API error on '+path+': '+str(payload['error'])[:240])
    if not isinstance(payload,dict):
        raise CandidateError('invalid API response on '+path)
    return payload.get('result',payload)

def stats():
    status=api('printer/objects/query?print_stats&virtual_sdcard&pause_resume')['status']
    for key,field in [('print_stats','state'),('print_stats','info'),('virtual_sdcard','progress'),('pause_resume','is_paused')]:
        if field not in (status.get(key) or {}):
            raise CandidateError(f'missing {key}.{field}')
    if not isinstance(status['print_stats']['info'],dict):
        raise CandidateError('invalid print_stats.info')
    return status

def telemetry():
    api('printer/gcode/script',json={'script':'M115\nM105\nM114'})
    time.sleep(1.3)
    x=api('printer/objects/query?toolhead&heater_bed&extruder&webhooks')['status']
    record('telemetry',objects=x)

def listen(ws):
    while True:
        try:
            msg=json.loads(ws.recv())
        except Exception:
            return
        if msg.get('method')=='notify_status_update' or 'id' in msg:
            record('ws',msg=msg)

def browser():
    global page
    from playwright.sync_api import sync_playwright
    pw=sync_playwright().start()
    b=pw.chromium.launch(args=['--disable-background-networking'])
    a=b.new_page(viewport={'width':1440,'height':960},service_workers='block')
    a.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root+'/') else r.abort())
    a.set_default_timeout(10000)
    a.goto(root)
    a.get_by_text('Temperatures',exact=True).first.wait_for()
    a.wait_for_timeout(1500)
    text=a.locator('body').inner_text()
    record('dashboard',version=b.version,text=text[:1100])
    a.screenshot(path=str(out/'ready.png'))
    page=a
    return pw,b

def control(action,ui):
    record('control',action=action,frontend=bool(ui))
    if not ui:
        api('printer/print/'+action,json={})
        return
    label=action.title()+' print'
    page.wait_for_function('(s)=>document.body.innerText.includes(s)',arg='Printing' if action=='pause' else 'Paused')
    page.mouse.move(280,180)
    page.wait_for_timeout(450)
    x=598 if action=='resume' else 645
    page.mouse.move(x,96)
    tips=page.locator('.v-tooltip__content:visible')
    tips.filter(has_text=label).first.wait_for()
    require(tips.all_text_contents()==[label],'unexpected control')
    page.mouse.click(x,96)

def interrupt():
    record('interrupt')
    try:
        dc(d,'stop','-t','4','simulator')
        for _ in range(60):
            state=api('server/info')['klippy_state']
            record('down',state=state,stats=stats()['print_stats'])
            if state=='error':
                break
            time.sleep(.2)
    finally:
        dc(d,'start','simulator')
    for _ in range(120):
        if api('server/info')['klippy_state']=='ready':
            record('recovered',stats=stats()['print_stats'])
            telemetry()
            return
        time.sleep(.35)
    raise CandidateError('backend did not recover')

def render(tag,fname,last):
    if not page:
        return
    text=page.locator('body').inner_text()
    v=re.search(r'Layer\s+(\d+\s+of\s+\d+)',text)
    state=next((k for k in ['Paused','Printing','Complete','Cancelled','Error'] if k in text[:210]),None)
    ui=(v.group(1) if v else None,state,fname in text[:230])
    if ui!=last:
        record('ui',tag=tag,display=ui)
        if ui[2] and state:
            page.screenshot(path=str(out/(tag+'-'+state+'-'+str(ui[0]).replace(' ','_')+'.png')))
    return ui

class CandidateError(Exception):
    pass

def pause_due(positive,cur,elapsed):
    if positive and elapsed>60:
        raise CandidateError('layer 2 observation deadline exceeded')
    return cur==2 or (not positive and elapsed>4.6)

def job(name,tag,pause=False,cancel=False,loss=False):
    global active_job
    active_job=tag
    positive='layers' in tiers and config[d.name]['layers']
    fname='trial-'+name+'.gcode'
    require(stats()['print_stats']['state'] not in ('paused','printing'),'busy')
    raw=(ROOT/'fixtures'/(name+'.gcode')).read_bytes()
    require(raw.startswith(b'; SIMULATION ONLY'),'unsafe fixture')
    record('upload',tag=tag,prior=stats()['print_stats']['info'])
    api('server/files/upload',files={'file':(fname,raw)})
    record('uploaded',tag=tag,info=stats()['print_stats']['info'])
    api('printer/print/start',json={'filename':fname})
    start=time.monotonic()
    last=paused=resumed=sent=None
    active=False
    while time.monotonic()-start<80:
        x=stats()
        ps=x['print_stats']
        st=ps['state']
        cur=ps['info'].get('current_layer')
        prog=x['virtual_sdcard']['progress']
        record('http',tag=tag,stats=ps,progress=prog,paused=x['pause_resume']['is_paused'])
        last=render(tag,fname,last)
        elapsed=time.monotonic()-start
        if st=='printing':
            active=True
        if active and st in ('complete','cancelled','error','standby'):
            if pause and positive and not paused:
                raise CandidateError('job ended before layer 2 pause')
            record('terminal',tag=tag,state=st,info=ps['info'])
            time.sleep(.5)
            render(tag,fname,last)
            return
        if pause and not paused and st=='printing' and pause_due(positive,cur,elapsed):
            control('pause',page and cancel)
            paused=time.monotonic()
        if paused and not resumed and st=='paused' and time.monotonic()-paused>1.4:
            control('resume',page and cancel)
            resumed=time.monotonic()
            prev=prog
        if cancel and resumed and st=='printing' and not sent and prog>prev and (cur==3 or time.monotonic()-resumed>3):
            if page:
                control('pause',True)
                control('cancel',True)
            else:
                control('cancel',False)
            sent=True
        if loss and st=='printing' and (cur==1 or elapsed>2):
            interrupt()
            return
        time.sleep(.12)
    raise CandidateError('job timeout '+tag)

def interactive():
    for args in ['CURRENT_LAYER=2','TOTAL_LAYER=4','CURRENT_LAYER=2','TOTAL_LAYER=5','TOTAL_LAYER=7 CURRENT_LAYER=3','','CURRENT_LAYER=text','TOTAL_LAYER=-2','OTHER=12','CURRENT_LAYER=2 CURRENT_LAYER=4','CURRENT_LAYER=2','CURRENT_LAYER=99','TOTAL_LAYER=0','TOTAL_LAYER=bad','TOTAL_LAYER=-5','TOTAL_LAYER=9 CURRENT_LAYER=6']:
        api('printer/gcode/script',json={'script':'SET_PRINT_STATS_INFO '+args})
        time.sleep(.18)
        record('interactive',args=args,info=stats()['print_stats']['info'])

def run():
    import websocket
    require(dc(d,'port','mainsail','80')==f'127.0.0.1:{port}' and 'FIRMWARE_NAME:Marlin' in dc(d,'logs','bridge'),'guard')
    server=api('server/info')
    printer=api('printer/info')
    record('start',server={k:server.get(k) for k in ('klippy_state','klippy_connected','moonraker_version','api_version')},
           printer=printer,inventory=api('printer/objects/list'),initial=stats())
    if printer.get('state')!='ready' or not printer.get('app','').startswith('Marlin'):
        raise CandidateError('printer unavailable')
    ws=websocket.create_connection(root.replace('http:','ws:')+'/websocket',timeout=280,suppress_origin=True)
    ws.send(json.dumps(dict(id=1,jsonrpc='2.0',method='printer.objects.subscribe',
        params={'objects':{'print_stats':['info','state','filename'],'virtual_sdcard':['progress']}})))
    threading.Thread(target=listen,args=(ws,),daemon=True).start()
    telemetry()
    if 'browser' in tiers:
        try:
            pw,b=browser()
        except Exception as exc:
            record('browser_error',error=type(exc).__name__,message=str(exc).splitlines()[0][:160])
    if 'layers' in tiers:
        interactive()
        job('four','first',pause=True)
        job('two','next')
        job('plain','plain')
        job('invalid','invalid')
    if 'recovery' in tiers:
        job('loss','loss',loss=True)
    job('cancel','cancel',True,True)
    job('four','repeat')
    if 'layers' in tiers:
        job('two','next2')
        job('plain','plain2')
    if page:
        b.close()
        pw.stop()
    ws.close()
    record('done')

if __name__=='__main__':
    d=P(sys.argv[1])
    port=int(sys.argv[2])
    config=json.loads((d.parent/'lock.json').read_text())
    tiers=config['tiers']
    root=f'http://127.0.0.1:{port}'
    out=d/'screens'
    out.mkdir()
    try:
        run()
    except (CandidateError,requests.HTTPError,requests.exceptions.JSONDecodeError,KeyError) as exc:
        test={'loss':'L13.reconnect','cancel':'L15.lifecycle'}.get(active_job,
              'L09.complete' if active_job else 'api.objects')
        record('failure',test=test,tag=active_job,cause=f'{type(exc).__name__}: {exc}')
