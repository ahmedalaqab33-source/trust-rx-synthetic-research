import json, subprocess, sys, time, urllib.request, urllib.error, socket
from pathlib import Path
from tempfile import TemporaryDirectory
from p1_engine import self_test

def get_free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]

def test():
    self_test()
    p=get_free_port()
    with TemporaryDirectory() as td:
        proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name('app.py')),'--port',str(p),'--db',str(Path(td)/'events.sqlite')],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        base=f'http://127.0.0.1:{p}'
        try:
            for _ in range(50):
                try:
                    with urllib.request.urlopen(base+'/health',timeout=.5) as r:
                        assert r.status==200;break
                except Exception: time.sleep(.1)
            else: raise AssertionError('server did not start')
            with urllib.request.urlopen(base+'/api/state') as r: state=json.load(r)
            assert len(state['cases'])==4 and state['audit_chain_valid']
            with urllib.request.urlopen(base+'/api/p1/insights') as r: data=json.load(r)
            assert len(data['cases'])==4 and data['cases'][0]['future_observations_ignored']==1
            with urllib.request.urlopen(base+'/') as r: assert b'Explainable demo safety rules' in r.read()
            req=urllib.request.Request(base+'/api/review',json.dumps({'case_id':'SYN-001','action':'NEEDS_REVIEW','note':'Synthetic test'}).encode(),{'X-Demo-Token':state['token'],'Content-Type':'application/json','Origin':base},method='POST')
            with urllib.request.urlopen(req) as r: assert json.load(r)['ok']
            with urllib.request.urlopen(base+'/api/state') as r: new=json.load(r)
            assert len(new['events'])==1 and new['audit_chain_valid']
            bad=urllib.request.Request(base+'/api/review',json.dumps({'case_id':'REAL-001','action':'NEEDS_REVIEW','note':''}).encode(),{'X-Demo-Token':state['token'],'Origin':base},method='POST')
            try: urllib.request.urlopen(bad)
            except urllib.error.HTTPError as e: assert e.code==400
            else: raise AssertionError('external case accepted')
            badhost=urllib.request.Request(base+'/api/state',headers={'Host':'malicious.example'})
            try: urllib.request.urlopen(badhost)
            except urllib.error.HTTPError as e: assert e.code==403
            else: raise AssertionError('host spoof accepted')
        finally:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill();proc.wait()
    print('P1 E2E PASS: HTTP dashboard, insights, leakage guard, synthetic review, audit, invalid case, Host rejection')

if __name__=='__main__':test()
