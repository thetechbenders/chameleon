import json, subprocess, tempfile, unittest
from unittest.mock import patch
from build import P,ROOT,cmd,config,resolve,sha,save
from report import render,manifest
from assess import classify,change,empty,pair
from stack import owned,project

class Suite(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=P(tmp.name)
        self.example=ROOT/'examples/layer-comparison.toml'
        self.c=config(self.example)
        self.name='crdemo-1234567812345678-baseline'

    def test_config(self):
        self.assertEqual(self.c['port'],18110)

    def test_bad_candidate(self):
        f=self.d/'bad'
        f.write_text(self.example.read_text().replace('layers = true','layers = false'))
        self.assertRaises(ValueError,config,f)

    def test_ambiguous(self):
        self.assertRaises(ValueError,resolve,dict(repo='a/b',rev='master',sha256='a'*64))

    def test_pin(self):
        x=dict(repo='a/b',rev='heads/main',sha256='a'*64)
        with patch('build.cmd',return_value=json.dumps({'object':{'type':'commit','sha':'1'*40}})):
            resolve(x)
        self.assertEqual(x['rev'],'1'*40)

    def test_outcomes(self):
        self.assertEqual(classify(False,True,True),'EXPECTED_FAILURE')
        self.assertEqual(classify(True,True),'UNEXPECTED_PASS')
        self.assertEqual(classify(False,True,False),'FAIL')
        self.assertEqual(classify(False,False,True),'FAIL')

    def test_comparison(self):
        self.assertEqual(change('EXPECTED_FAILURE','PASS'),'newly passing')
        self.assertEqual(change('PASS','FAIL'),'newly failing')

    def test_deadline(self):
        self.assertRaises(subprocess.TimeoutExpired,cmd,'sleep','1',timeout=.01)

    def test_scoped_name(self):
        self.assertRaises(ValueError,project,'production')

    def test_ownership(self):
        labels={'com.docker.compose.project':self.name,'cr.owner':'x'}
        self.assertTrue(owned(labels,self.name,'x'))
        self.assertFalse(owned(labels,self.name,'y'))

    def test_manifest(self):
        f=self.d/'test'
        f.write_text('evidence')
        manifest(self.d)
        self.assertEqual((self.d/'SHA256SUMS').read_text(),sha(f)+'  test\n')

    def fixture(self):
        data=dict(config=self.c,run='offline',config_sha256=sha(self.example),time='UTC',
                  results={r:dict(tests=empty(),status='NOT_RUN',build={'rev':self.c[r]['rev']}) for r in ('baseline','candidate')})
        return data

    def test_contamination(self):
        data=self.fixture()
        data['results']['candidate']['build']=data['results']['baseline']['build']
        save(self.d/'results.json',data)
        self.assertRaises(ValueError,render,self.d)

    def test_malformed(self):
        data=self.fixture()
        del data['results']['candidate']['tests']['L03.http']
        save(self.d/'results.json',data)
        self.assertRaises(ValueError,render,self.d)

    def test_injected_failure(self):
        data=self.fixture()
        for key,ok in [('baseline',True),('candidate',False)]:
            role=data['results'][key]
            role['status']=classify(ok)
            for test in role['tests'].values():
                test.update(status='PASS',observed='PASS')
            data['results'][key]['tests']['firmware']=dict(status=classify(ok),observed=classify(ok))
        save(self.d/'results.json',data)
        render(self.d)
        self.assertIn('newly failing',(self.d/'report.md').read_text())

    def test_missing_vs_null(self):
        self.assertEqual(pair({'current_layer':None}),[None,'missing'])
