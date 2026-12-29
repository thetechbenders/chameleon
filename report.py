"""Re-render comparison solely from portable JSON."""
import json
from assess import IDS,STATES,TIERS,change
from build import sha,require,roles

def disposition(tests):
    statuses={x['status'] for x in tests.values()}
    for status in ('INFRASTRUCTURE_ERROR','BLOCKED'):
        if status in statuses:
            return status
    if statuses.intersection({'FAIL','UNEXPECTED_PASS'}):
        return 'FAIL'
    return 'NOT_RUN' if statuses=={'NOT_RUN'} else 'PASS'

def exit_code(status):
    return {'PASS':0,'NOT_RUN':0,'EXPECTED_FAILURE':0,'FAIL':1,'UNEXPECTED_PASS':1,
            'BLOCKED':2,'INFRASTRUCTURE_ERROR':2}[status]

def inventory(root):
    files=sorted(p for p in root.rglob('*') if p.is_file() and p not in (root/'SHA256SUMS',root/'report.md'))
    return ''.join(sha(p)+'  '+str(p.relative_to(root))+'\n' for p in files)

def manifest(root):
    with (root/'SHA256SUMS').open('x') as f:
        f.write(inventory(root))

def verify(root):
    recorded=(root/'SHA256SUMS').read_text().splitlines()
    # Legacy manifests included the derived Markdown.
    protected=[line for line in recorded if not line.endswith('  report.md')]
    require(protected==inventory(root).splitlines(),'protected evidence changed')

def validate(c,role,item):
    tests=item['tests']
    require(set(tests)==set(IDS) and all(x['status'] in STATES and 'observed' in x for x in tests.values()),'invalid result')
    for key,x in tests.items():
        status=x['status']
        if status in ('EXPECTED_FAILURE','UNEXPECTED_PASS'):
            require(role=='baseline' and not c[role]['layers'] and key in EXPECTED_IDS,'invalid expectation')
        observed={'PASS':'PASS','FAIL':'FAIL','UNEXPECTED_PASS':'PASS','EXPECTED_FAILURE':'FAIL'}.get(status)
        require(x['observed']==observed,'contradictory observation')
    actual=disposition(tests)
    if item['status'] in ('BLOCKED','INFRASTRUCTURE_ERROR') and item.get('error'):
        return
    require(item['status']==actual,'contradictory role status')
    if actual=='PASS':
        tiers=list(c['tiers'])
        if 'browser' in tiers and 'layers' in tiers:
            tiers.append('combined')
        require(all(tests[k]['status']!='NOT_RUN' for t in tiers for k in TIERS[t].split()),'selected test missing')

EXPECTED_IDS=set((TIERS['layers']+' '+TIERS['combined']).split())-{'L01.initial','L11.plain'}

def render(root):
    if (root/'SHA256SUMS').exists():
        verify(root)
    payload=json.loads((root/'results.json').read_text())
    c=payload['config']
    sides=payload['results']
    require(set(sides)==set(roles(c)),'missing role')
    lines=['# Simulator integration · '+payload['run'],'',payload['time'],'','Configuration SHA-256 `'+payload['config_sha256']+'`',
           '', 'Backend · native Marlin over TCP, Moonraker and Mainsail', '']
    for role in roles(c):
        item=sides[role]
        validate(c,role,item)
        b=item.get('build',{})
        require(not b or b['rev']==c[role]['rev'],'revision mismatch')
        lines.extend(['## '+role.title()+' · '+item['status'],'',c[role]['repo']+' @ '+c[role]['rev'],
                      '', 'Archive SHA-256 '+c[role]['sha256'],'','Executable SHA-256 '+b.get('binary','unavailable'),
                      '', 'Automated tests (passed, failed, ignored) '+str(b.get('counts','unavailable')),
                      '', 'Runtime images '+str(item.get('images','unavailable')),'',item.get('error',''),*item.get('secondary_errors',[]),
                      '',f'Inspect {role}/trial for UTC HTTP, WebSocket, dashboard and control observations. See {role}/bridge.log, build.log and screens/ where collected.',''])
    lines+=['|Test|Baseline|Candidate|Comparison|','|---|---|---|---|']
    for k in IDS:
        cells=[]
        for role in roles(c):
            x=sides[role]['tests'][k]
            cells.append(x['status']+(' (observed '+x['observed']+')' if x['status'] in ('EXPECTED_FAILURE','UNEXPECTED_PASS') else ''))
        a,b=(cells+['—'])[:2]
        lines.append(f"|{k}|{a}|{b}|{change(a.split()[0],b.split()[0]) if b!='—' else 'single target'}|")
    lines+=['','## Measurements and exceptions','']
    for role,side in sides.items():
        for key,x in side['tests'].items():
            if x['status'] not in ('PASS','NOT_RUN') or key in ('L13.disconnect','L03.http','L03.ws','L14.wire','L03.ui','L15.lifecycle'):
                lines.append(f"- {role} {key} — {x.get('evidence','unavailable')}")
    lines+=['','## Reproduction','','From the source distribution with the recorded dependencies, use the included config.toml with `./chameleon compare --config config.toml` or `./chameleon test --config config.toml` for one target. For ref inputs substitute resolved SHAs from lock.json.','','Test times are UTC observations. See results.json for evidence and disconnect intervals. Temperatures and coordinates are simulator data translated by the bridge. Compatibility objects do not establish physical capability. This run covers only selected tiers.']
    (root/'report.md').write_text('\n'.join(lines)+'\n')
    if not (root/'SHA256SUMS').exists():
        manifest(root)
