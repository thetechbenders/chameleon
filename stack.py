"""Run-local Compose definitions. Never down a caller-supplied project."""
import json, socket, time, secrets, re
from build import ROOT,DEPS,docker,require,sha,save

def project(name):
    require(re.fullmatch(r'cr[a-z][a-z0-9]{0,11}-[a-f0-9]{16}-(baseline|candidate)',name),'invalid project name')
    return name

def dc(d,*args,timeout=55):
    return docker('compose','--env-file','/dev/null','-p',project(d.parent.name+'-'+d.name),
                  '-f',str(d/'compose.yaml'),*args,timeout=timeout)

def owned(labels,name,token):
    return labels.get('com.docker.compose.project')==project(name) and labels.get('cr.owner')==token

def resources(name):
    for kind in ['container','network','volume']:
        ids=docker(kind,'ls',*(['-a'] if kind=='container' else []),'-q','--filter','label=com.docker.compose.project='+name).split()
        for i in ids:
            field='Config.Labels' if kind=='container' else 'Labels'
            yield json.loads(docker(kind,'inspect',i,'--format','{{json .'+field+'}}'))

def stop(d):
    name=project(d.parent.name+'-'+d.name)
    token=(d/'owner').read_text()
    require(sha(d/'compose.yaml')==(d/'compose.sha').read_text(),'compose changed')
    items=list(resources(name))
    require(all(owned(x,name,token) for x in items),'ownership mismatch')
    if items:
        dc(d,'down','--volumes','--timeout','8')
        require(not list(resources(name)),'incomplete teardown for '+name)

def deploy(c,d,meta):
    n=int(d.name=='candidate')
    port=c['port']+n
    name=project(d.parent.name+'-'+d.name)
    require(not list(resources(name)),'project exists')
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(('127.0.0.1',port))
    token=secrets.token_hex(16)
    (d/'owner').write_text(token)
    template=ROOT/'templates'
    for file in ('example','proxy.conf','B.conf','B.yaml'):
        text=(template/file).read_text().replace('172.29.95.',f"172.29.{c['subnet']+n}.").replace('18095',str(port))
        if file=='B.yaml':
            file='compose.yaml'
            text=text.replace('c03b',name).replace('c03-b:local',meta['tag']).replace('chameleon-runtime:01',c['runtime'])
            for key in ['moonraker','mainsail']:
                text=re.sub('image: .*?/'+key+'@sha256:[a-f0-9]+','image: '+c[key],text)
            text=text.replace('512m',str(c['memory_mb'])+'m').replace('0.65',str(float(c['cpu'])))
            label='labels: {cr.owner: "'+token+'"}'
            text=text.replace('  restart:', '  '+label+'\n  restart:').replace('    ipam:', '    '+label+'\n    ipam:')
            text=re.sub(r'^  (run|config|gcodes|logs|database):$',r'  \1:\n    '+label,text,flags=re.M)
        (d/file).write_text(text)
    (d/'compose.sha').write_text(sha(d/'compose.yaml'))
    import shutil
    shutil.copy(DEPS/'MarlinSimulator',d)
    require(sha(d/'MarlinSimulator')==c['simulator_sha256'],'wrong simulator')
    dc(d,'up','-d','--pull','never',timeout=150)
    require(dc(d,'port','mainsail','80')==f'127.0.0.1:{port}','unexpected binding')
    images={}
    for service in ('simulator','bridge','mainsail','moonraker'):
        cid=dc(d,'ps','-q',service)
        spec=json.loads(docker('inspect',cid))[0]
        host=spec['HostConfig']
        require(owned(spec['Config']['Labels'],name,token) and not host['Privileged'] and not host['Devices']
                and host['NetworkMode']!='host' and all(not m['Destination'].startswith('/dev') and 'docker.sock' not in m['Source'] for m in spec['Mounts']),'unsafe container')
        images[service]=spec['Image']
        if service=='bridge':
            require('S2M_TCP_ADDR=simulator:8099' in spec['Config']['Env'] and spec['Image']==meta['image'],'bridge mismatch')
            require(docker('exec',cid,'sha256sum','/usr/local/bin/serial2moon').split()[0]==meta['binary'],'binary mismatch')
    require(images['simulator']==c['runtime_id'],'runtime mismatch')
    save(d/'images.json',images)
    import requests
    s=requests.Session()
    s.trust_env=False
    for _ in range(55):
        try:
            r=s.get(f'http://127.0.0.1:{port}/printer/info',timeout=2,allow_redirects=False).json()['result']
            if r['state']=='ready' and 'Marlin' in r['app'] and 'FIRMWARE_NAME:Marlin' in dc(d,'logs','bridge'):
                return port
        except (requests.RequestException,KeyError):
            pass
        time.sleep(1)
    raise TimeoutError('no Marlin handshake')

def logs(d):
    for service in ('bridge','moonraker'):
        raw=re.sub(r'\x1b\[[0-9;]*[mK]','',dc(d,'logs','--no-color','--timestamps',service))
        pattern='::rx:|::tx:|print_job|connection closed|disconnected|TCP printer|reconnecting|job_state.py|Name: mainsail|Klippy (Ready|Disconnected)'
        lines=[re.split(' UUID:| MACHINE_TYPE:',l)[0] for l in raw.splitlines() if re.search(pattern,l)]
        (d/(service+'.log')).write_text('\n'.join(lines)+'\n')
