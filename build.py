"""Immutable source selection and private, empty Cargo targets."""
import hashlib, json, os, re, shutil, subprocess, tarfile, tomllib
from pathlib import Path as P

ROOT = P(__file__).resolve().parent
DEPS = P(os.getenv('CHAMELEON_DEPS', '.deps')).resolve()
DOCKER = ['docker'] if os.access('/var/run/docker.sock', os.W_OK) else ['sudo','-n','docker']
HEX = r'[0-9a-f]{40}'
HASH = r'[0-9a-f]{64}'
SOURCES = ['Marlin','Configurations','MarlinSimUI']

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True)+'\n')

def cmd(*args, timeout=60, log=None):
    result = subprocess.run(args, stdout=log or subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(str(args[0])+' failed: '+(result.stdout or log.name)[-800:])
    return (result.stdout or '').strip()

def docker(*args, **kwargs):
    return cmd(*DOCKER,*args,**kwargs)

def resolve(item):
    repo, rev = item['repo'],item['rev']
    require(re.fullmatch(r'[\w-]+/[\w.-]+',repo) and '..' not in repo,'invalid public repository')
    if not re.fullmatch(HEX,rev):
        require(re.fullmatch(r'(heads|tags)/[\w./-]+',rev) and '..' not in rev,'use full SHA, heads/name or tags/name')
        url=f'https://api.github.com/repos/{repo}/git/'
        obj=json.loads(cmd('curl','-fsS',url+'ref/'+rev))['object']
        if obj['type']=='tag':
            obj=json.loads(cmd('curl','-fsS',url+'tags/'+obj['sha']))['object']
        require(obj['type']=='commit' and re.fullmatch(HEX,obj['sha']),'unresolved ref')
        item['rev']=obj['sha']
    require(re.fullmatch(HASH,item['sha256']),'expected source SHA-256 required')

def config(path):
    c=tomllib.loads(path.read_text())
    keys=set('project output port subnet jobs memory_mb cpu tiers rust moonraker mainsail runtime runtime_id simulator_sha256 Marlin Configurations MarlinSimUI baseline'.split())
    require(set(c)-{'candidate','error_seconds'}==keys,'missing or unknown settings')
    require(re.fullmatch('[a-z][a-z0-9]{0,11}',c['project']),'invalid project')
    require(re.fullmatch('[a-zA-Z0-9_-]+',c['output']),'invalid output directory')
    for key,low,high in [('jobs',1,8),('port',1024,65534),('subnet',1,253),('memory_mb',384,4096)]:
        require(type(c[key]) is int and low<=c[key]<=high,key)
    require(type(c['cpu']) in (int,float) and 0.3<=float(c['cpu'])<=4 and float(c.get('error_seconds',1))>0,'invalid limits')
    require(type(c['tiers']) is list and 'core' in c['tiers'] and set(c['tiers'])<={'core','browser','layers','recovery'},'invalid tiers')
    for k in ['rust','moonraker','mainsail']:
        require(re.fullmatch(r'[a-z0-9./_-]+@sha256:'+HASH,c[k]),k)
    require(re.fullmatch('sha256:'+HASH,c['runtime_id']) and re.fullmatch(HASH,c['simulator_sha256']),'invalid simulator pins')
    require(re.fullmatch('[a-z0-9][a-z0-9./:_-]*',c['runtime']),'invalid runtime')
    for k in SOURCES+roles(c):
        item=c[k]
        require(set(item)==({'repo','rev','sha256'} if k in SOURCES else {'repo','rev','sha256','layers'}),k)
        resolve(item)
        if k not in SOURCES:
            require(item['repo'].endswith('/serial2moon') and type(item['layers']) is bool,'invalid bridge')
    if 'candidate' in c:
        require(c['baseline']['rev']!=c['candidate']['rev'],'duplicate comparison')
        require(c['candidate']['layers'] or 'layers' not in c['tiers'],'candidate must pass selected layers')
    return c

def roles(c):
    return [k for k in ('baseline','candidate') if k in c]

def archive(item):
    DEPS.mkdir(exist_ok=True)
    f=DEPS/(item['rev']+'.tgz')
    if not f.exists():
        url='https://codeload.github.com/{repo}/tar.gz/{rev}'.format(**item)
        cmd('curl','-fsSL','--retry','2',url,'-o',f,timeout=180)
    require(sha(f)==item['sha256'],'archive mismatch '+f.name)
    return f

def compile_bridge(c,role,d):
    d.mkdir()
    item=c[role]
    with tarfile.open(archive(item)) as t:
        t.extractall(d/'tree',filter='data')
    src,=(d/'tree').iterdir()
    require(src.name.endswith(item['rev']),'unexpected source root')
    cache=d/'cargo'
    cache.mkdir()
    if (DEPS/'registry').exists():
        for k in ('cache','index'):
            shutil.copytree(DEPS/'registry'/k,cache/'registry'/k)
    out=d/'out'
    out.mkdir()
    name='cr-build-'+d.parent.name+'-'+role
    with (d/'build.log').open('w') as log:
        try:
            docker('run','--rm','--name',name,'--cpus',str(c['jobs']),'--memory','4g',
                   '--user',f'{os.getuid()}:{os.getgid()}','-e','CARGO_HOME=/cargo',
                   '-e','CARGO_TARGET_DIR=/cargo/target','-e','CARGO_BUILD_JOBS='+str(c['jobs']),
                   '-v',f'{src}:/src:ro','-v',f'{cache}:/cargo','-v',f'{out}:/out','-w','/src',
                   c['rust'],'bash','-ec','rustc -V; cargo -V; cargo test --locked; cargo build --locked; cp /cargo/target/debug/serial2moon /out/bridge',
                   timeout=900,log=log)
        except subprocess.TimeoutExpired:
            docker('stop',name)
            raise
    counts=re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored', (d/'build.log').read_text())
    require(counts and sum(int(i[0]) for i in counts)>0,'missing automated tests')
    shutil.copy(ROOT/'templates/Dockerfile',out)
    tag='cr-'+d.parent.name+'-'+role+':local'
    docker('build','--network','none','--build-arg','NAME=bridge','-t',tag,str(out),timeout=180)
    meta=dict(test_log=sha(d/'build.log'),rev=item['rev'],source=item['sha256'],lock=sha(src/'Cargo.lock'),binary=sha(out/'bridge'),
              image=docker('image','inspect',tag,'--format','{{.Id}}'),tag=tag,counts=counts)
    save(d/'build.json',meta)
    print(role,meta,flush=True)
