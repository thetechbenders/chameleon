"""Re-render comparison solely from portable JSON."""
import json
from assess import IDS,STATES,change
from build import sha,require,roles

def manifest(root):
    files=sorted(p for p in root.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
    (root/'SHA256SUMS').write_text(''.join(sha(p)+'  '+str(p.relative_to(root))+'\n' for p in files))

def render(root):
    payload=json.loads((root/'results.json').read_text())
    c=payload['config']
    sides=payload['results']
    require(set(sides)==set(roles(c)),'missing role')
    lines=['# Simulator integration · '+payload['run'],'',payload['time'],'','Configuration SHA-256 `'+payload['config_sha256']+'`',
           '', 'Backend · native Marlin over TCP, Moonraker and Mainsail', '']
    for role in roles(c):
        item=sides[role]
        require(set(item['tests'])==set(IDS) and all(x['status'] in STATES and 'observed' in x for x in item['tests'].values()),'invalid result')
        b=item.get('build',{})
        require(not b or b['rev']==c[role]['rev'],'revision mismatch')
        lines.extend(['## '+role.title()+' · '+item['status'],'',c[role]['repo']+' @ '+c[role]['rev'],
                      '', 'Archive SHA-256 '+c[role]['sha256'],'','Executable SHA-256 '+b.get('binary','unavailable'),
                      '', 'Automated tests (passed, failed, ignored) '+str(b.get('counts','unavailable')),
                      '', 'Runtime images '+str(item.get('images','unavailable')),'',item.get('error',''),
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
    manifest(root)
