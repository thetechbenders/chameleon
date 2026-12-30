"""Offline runner fault tests. No live Docker, hardware or elevated commands."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import build
import exercise
import stack
from assess import change, empty
from report import disposition, exit_code, render
from test_oracle import Session

cli = runpy.run_path(str(build.ROOT/'chameleon'))


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.d = self.root/'crlab-123456789abcdef0'/'candidate'
        self.d.mkdir(parents=True)
        self.cfg = build.config(build.ROOT/'examples/layer-comparison.toml')


class TimeoutAndCleanup(Sandbox):
    def test_denied_kill(self):
        with patch('build.subprocess.Popen') as create:
            proc = create.return_value
            proc.communicate.side_effect = subprocess.TimeoutExpired('sudo', .1)
            proc.kill.side_effect = PermissionError()
            self.assertRaises(subprocess.TimeoutExpired, build.cmd, 'sudo','-n','sleep','5',timeout=.1)
            self.assertEqual(create.call_args.args[0][:3], ('sudo','-n','timeout'))

    def test_failed_interrupted_or_timed_out(self):
        for error in (KeyboardInterrupt(), RuntimeError('build'), subprocess.TimeoutExpired('docker',1)):
            with patch('build.docker',side_effect=error), patch('build.stop_build') as stop:
                self.assertRaises(type(error),build.run_build,self.d,[],None)
                stop.assert_called_once_with(self.d)

    def test_secondary_error(self):
        with patch('build.docker',side_effect=RuntimeError('first')), patch('build.stop_build',side_effect=ValueError('second')):
            with self.assertRaisesRegex(RuntimeError,'first') as err:
                build.run_build(self.d,[],None)
            self.assertIn('second',err.exception.__notes__[0])

    def test_owned_builder(self):
        cid='a'*64
        build.save(self.d/'builder.json',dict(name=build.build_name(self.d),token='b'*32))
        with patch('build.docker',side_effect=[cid,json.dumps({'cr.build':'b'*32}),'','']) as docker:
            build.stop_build(self.d)
            self.assertEqual(docker.call_args_list[2].args,('container','stop','-t','5',cid))

    def test_unowned_builder(self):
        for name in (None,'different',build.build_name(self.d)):
            if name:
                build.save(self.d/'builder.json',dict(name=name,token='a'*32))
            with patch('build.docker',side_effect=['c'*64,'{"cr.build":"foreign"}']) as docker:
                self.assertRaises(ValueError,build.stop_build,self.d)
                self.assertFalse(any('stop' in c.args for c in docker.call_args_list))

    def test_teardown(self):
        (self.d/'owner').write_text('ours')
        (self.d/'compose.yaml').write_text('example')
        (self.d/'compose.sha').write_text(build.sha(self.d/'compose.yaml'))
        labels={'cr.owner':'ours','com.docker.compose.project':self.d.parent.name+'-candidate'}
        for first,last,error in [([labels],[],False),([labels],[labels],True),
                                 ([dict(labels,**{'cr.owner':'foreign'})],[],True),([],[],False)]:
            with patch('stack.resources',side_effect=[first,last]),patch('stack.dc') as dc:
                if error:
                    self.assertRaises(ValueError,stack.stop,self.d)
                else:
                    stack.stop(self.d)
                self.assertEqual(dc.called,first==[labels])


class Cache(Sandbox):
    def test_atomic_cache(self):
        item=dict(rev='a'*40,repo='sample/project',sha256=hashlib.sha256(b'valid').hexdigest())
        def download(*args,**kwargs):
            self.assertFalse(final.exists())
            Path(args[-1]).write_bytes(content)
            if content==b'partial':
                raise KeyboardInterrupt
        final=self.root/(item['rev']+'.tgz')
        with patch('build.DEPS',self.root),patch('build.cmd',side_effect=download) as get:
            for content,error in [(b'partial',KeyboardInterrupt),(b'wrong',ValueError)]:
                self.assertRaises(error,build.archive,item)
                self.assertFalse(final.exists())
            content=b'valid'
            self.assertEqual(build.archive(item),final)
            self.assertEqual(build.archive(item),final)
            final.write_bytes(b'bad')
            self.assertRaisesRegex(ValueError,'quarantine',build.archive,item)
            self.assertEqual(get.call_count,3)

    def test_prepare_images(self):
        with patch('build.docker',side_effect=RuntimeError('missing')):
            self.assertRaisesRegex(RuntimeError,'pinned image',build.prepare_images,self.cfg)
        with patch('build.docker',side_effect=[RuntimeError(),'pull','id','id','id','id']) as docker:
            build.prepare_images(self.cfg)
            self.assertEqual(docker.call_args_list[1].kwargs['timeout'],600)

    def test_install_policy(self):
        script=(build.ROOT/'simulator-build').read_text()
        dest=self.root/'MarlinSimulator'
        dest.write_text('previous')
        env=dict(os.environ,CHAMELEON_DEPS=str(self.root))
        result=subprocess.run(['bash','-c',script],env=env,capture_output=True)
        self.assertIn(b'destination exists',result.stderr)
        self.assertEqual(dest.read_text(),'previous')
        dest.unlink()
        # Run the actual install tail with a local substitute for the build.
        tail=script[script.index('pio run'):]
        built=self.root/'.pio/build/simulator_linux_release/MarlinSimulator'
        built.parent.mkdir(parents=True)
        built.write_bytes(b'new')
        built.chmod(0o700)
        def attempt(code):
            prefix='set -eu; dest="$CHAMELEON_DEPS/MarlinSimulator"; diff(){ true; }; '
            return subprocess.run(['bash','-c',prefix+code+'\n'+tail],env=env,cwd=self.root,capture_output=True)
        for code in ('pio(){ false; }','pio(){ true; }; ln(){ false; }'):
            result=attempt(code)
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(dest.exists())
            self.assertNotIn(b'MarlinSimulator',result.stdout)
        result=attempt('pio(){ true; }')
        self.assertEqual(result.returncode,0)
        self.assertEqual(result.stdout.decode().split()[0],build.sha(dest))


class Evidence(Sandbox):
    def setUp(self):
        super().setUp()
        data=dict(run='fixture',config=self.cfg,config_sha256='example',time='UTC',
                  results={r:dict(tests=empty(),status='NOT_RUN') for r in ('baseline','candidate')})
        self.data=data
        build.save(self.root/'results.json',data)
        (self.d/'trial').write_text('original')

    def test_regenerate(self):
        render(self.root)
        checksum=self.root/'SHA256SUMS'
        original=checksum.read_bytes()
        (self.root/'report.md').write_text('derived')
        render(self.root)
        self.assertEqual(checksum.read_bytes(),original)
        for p in (self.d/'trial',self.root/'results.json'):
            old=p.read_bytes()
            p.write_bytes(old+b' ')
            self.assertRaisesRegex(ValueError,'protected evidence',render,self.root)
            self.assertEqual(checksum.read_bytes(),original)
            p.write_bytes(old)

    def test_contradictions(self):
        item=self.data['results']['candidate']
        item['status']='PASS'
        for status in ('FAIL','EXPECTED_FAILURE'):
            item['tests']['L03.ws']=dict(status=status,observed='FAIL')
            build.save(self.root/'results.json',self.data)
            self.assertRaises(ValueError,render,self.root)

    def test_semantics(self):
        for a,b,expected in [('PASS','PASS','unchanged passing'),('PASS','FAIL','newly failing'),
                             ('EXPECTED_FAILURE','FAIL','still failing'),('EXPECTED_FAILURE','PASS','newly passing'),
                             ('EXPECTED_FAILURE','EXPECTED_FAILURE','unchanged expected absence'),
                             ('NOT_RUN','PASS','inconclusive'),('FAIL','BLOCKED','inconclusive')]:
            self.assertEqual(change(a,b),expected)
        for status,code in [('PASS',0),('FAIL',1),('EXPECTED_FAILURE',0),('UNEXPECTED_PASS',1),
                            ('BLOCKED',2),('NOT_RUN',0),('INFRASTRUCTURE_ERROR',2)]:
            self.assertEqual(exit_code(disposition({'test':dict(status=status)})),code)
        with patch('sys.argv',['chameleon','invalid']),patch('sys.stderr'):
            with self.assertRaises(SystemExit) as exc:
                cli['main']()
            self.assertEqual(exc.exception.code,2)


class Execution(Sandbox):
    def test_preflight(self):
        check=cli['check']
        sim=self.root/'MarlinSimulator'
        self.cfg['simulator_sha256']=hashlib.sha256(b'sim').hexdigest()
        self.cfg['runtime_id']='image'
        with patch.dict(check.__globals__,DEPS=self.root,docker=Mock(return_value='image'),
                        browser_check=Mock(side_effect=ValueError('Chromium'))), \
             patch('importlib.metadata.version',return_value='test'), \
             patch('importlib.import_module') as module, patch('shutil.disk_usage',return_value=Mock(free=10**10)):
            module.side_effect=ImportError()
            self.assertRaisesRegex(ValueError,'requirements',check,self.cfg)
            module.side_effect=None
            self.assertRaisesRegex(ValueError,'Chromium',check,self.cfg)
            self.cfg['tiers']=['core']
            self.assertRaisesRegex(ValueError,'MarlinSimulator',check,self.cfg)
            sim.write_bytes(b'sim')
            sim.chmod(0o700)
            self.assertEqual(check(self.cfg)['docker'],'image')

    def test_no_browser_when_unselected(self):
        check=cli['check']
        self.cfg['tiers']=['core']
        sim=self.root/'MarlinSimulator'
        sim.write_bytes(b'sim')
        sim.chmod(0o700)
        self.cfg.update(runtime_id='id',simulator_sha256=build.sha(sim))
        probe=Mock()
        with patch.dict(check.__globals__,DEPS=self.root,docker=Mock(return_value='id'),browser_check=probe), \
             patch('importlib.metadata.version',return_value='test'), patch('shutil.disk_usage',return_value=Mock(free=10**10)):
            with patch('importlib.import_module',side_effect=[None,ImportError()]):
                self.assertRaisesRegex(ValueError,'websocket-client',check,self.cfg)
            with patch('importlib.import_module'):
                check(self.cfg)
            probe.assert_not_called()

    def test_api_error_and_missing_field(self):
        with patch.object(exercise.s,'request') as request, patch.object(exercise,'root','local'):
            request.return_value.raise_for_status.side_effect=exercise.requests.HTTPError('500')
            self.assertRaises(exercise.requests.HTTPError,exercise.api,'printer/info')
        with patch.object(exercise,'api',return_value={'status':{'print_stats':{'state':'ready'}}}):
            self.assertRaisesRegex(exercise.CandidateError,'print_stats.info',exercise.stats)

    def test_failure_trace(self):
        trace=Session()
        trace.rows=trace.rows[:trace.rows.index(trace.get('next','upload')[0])]
        for cause in ('HTTP 500','job timeout','missing print_stats.info'):
            trace.add('failure',cause=cause,test='L09.complete')
            result=trace.score()
            self.assertEqual(result['L09.complete']['status'],'FAIL')
            self.assertEqual(result['api.ready']['status'],'PASS')
            trace.rows.pop()

    def test_blocked_browser_role(self):
        trace=Session()
        trace.rows.insert(1,dict(kind='browser_error',tag=None,time='now'))
        result=trace.score()
        self.assertEqual(disposition(result),'BLOCKED')
        self.assertEqual(exit_code(disposition(result)),2)

    def test_exercise_error_survives_cleanup(self):
        run=cli['exercise']
        (self.d/'compose.sha').touch()
        build.save(self.d/'images.json',{})
        item={}
        def fail(*args,**kwargs):
            kwargs['log'].write(json.dumps(dict(kind='failure',cause='HTTP 500',time='now')))
        with patch.dict(run.__globals__,deploy=Mock(return_value=1234),cmd=fail,
                        logs=Mock(),stop=Mock(side_effect=RuntimeError('cleanup'))):
            run(self.cfg,'candidate',self.d,{},item)
        self.assertEqual(item['error'],'HTTP 500')
        self.assertEqual(item['tests']['api.ready']['status'],'FAIL')
        self.assertEqual(item['secondary_errors'],['cleanup'])

    def test_startup_and_secondary_errors(self):
        run=cli['exercise']
        (self.d/'compose.sha').touch()
        item={}
        with patch.dict(run.__globals__,deploy=Mock(side_effect=RuntimeError('startup')),
                        logs=Mock(side_effect=RuntimeError('logs')),stop=Mock(side_effect=RuntimeError('teardown'))):
            self.assertRaisesRegex(RuntimeError,'startup',run,self.cfg,'candidate',self.d,{},item)
        self.assertEqual(item['secondary_errors'],['logs','teardown'])
