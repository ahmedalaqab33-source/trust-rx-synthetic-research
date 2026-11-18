"""TRUST-Rx AI P1 synthetic-only MVP. Not clinical decision support."""
import argparse
import hashlib
import json
import secrets
import sqlite3
import threading
import webbrowser
from p1_engine import all_results, self_test as p1_engine_test, RULE_VERSION, FEATURE_VERSION
from datetime import datetime, timezone
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CASES = [
    {"id":"SYN-001","ward":"Synthetic Medical Ward","scenario":"Synthetic order: IV vancomycin + piperacillin/tazobactam","creatinine":"Not assessed","flags":["Verify administered medication source","Baseline kidney data unavailable"],"priority":"DATA REVIEW"},
    {"id":"SYN-002","ward":"Synthetic ICU","scenario":"Synthetic order: IV vancomycin + cefepime","creatinine":"Not assessed","flags":["Check route dictionary approval","No verified administration timestamps"],"priority":"DATA REVIEW"},
    {"id":"SYN-003","ward":"Synthetic Ward","scenario":"Synthetic record: vancomycin ophthalmic","creatinine":"Not assessed","flags":["Non-IV route candidate","Do not infer systemic IV exposure"],"priority":"ROUTE REVIEW"},
    {"id":"SYN-004","ward":"Synthetic Ward","scenario":"Synthetic record: vancomycin PB code","creatinine":"Not assessed","flags":["PB meaning not source-verified","Requires reviewer evidence"],"priority":"ROUTE REVIEW"},
]
ALLOWED = {"NEEDS_REVIEW", "REVIEWED_DEMO", "DEFERRED_DEMO"}


def utc():
    return datetime.now(timezone.utc).isoformat()


def init_db(path):
    with closing(sqlite3.connect(path, timeout=10)) as c:
        c.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at_utc TEXT NOT NULL, case_id TEXT NOT NULL, action TEXT NOT NULL, note TEXT NOT NULL, prior_hash TEXT NOT NULL, hash TEXT NOT NULL)")
        c.commit()


def events(path):
    with closing(sqlite3.connect(path, timeout=10)) as c:
        return [dict(zip(["id","at_utc","case_id","action","note","prior_hash","hash"], row)) for row in c.execute("SELECT id,at_utc,case_id,action,note,prior_hash,hash FROM events ORDER BY id")]


def add_event(path, case_id, action, note):
    if case_id not in {x["id"] for x in CASES} or action not in ALLOWED:
        raise ValueError("Invalid synthetic case or action")
    if note not in {"", "demo", "Synthetic case only", "Synthetic test", "E2E test", "Review synthetic data quality", "Defer synthetic review"}:
        raise ValueError("Only fixed synthetic demonstration notes are allowed")
    with closing(sqlite3.connect(path, timeout=10)) as c:
        c.execute("BEGIN IMMEDIATE")
        old = [dict(zip(["id","at_utc","case_id","action","note","prior_hash","hash"], row)) for row in c.execute("SELECT id,at_utc,case_id,action,note,prior_hash,hash FROM events ORDER BY id")]
        if not verify_events(old):
            raise ValueError("Audit integrity failed; refusing new review events")
        last = c.execute("SELECT hash FROM events ORDER BY id DESC LIMIT 1").fetchone()
        previous = last[0] if last else "GENESIS"
        timestamp = utc()
        payload = json.dumps([timestamp,case_id,action,note,previous],ensure_ascii=False,separators=(',',':'))
        digest = hashlib.sha256(payload.encode()).hexdigest()
        c.execute("INSERT INTO events (at_utc,case_id,action,note,prior_hash,hash) VALUES (?,?,?,?,?,?)",(timestamp,case_id,action,note,previous,digest))
        c.commit()
    return digest


def verify_events(rows):
    previous="GENESIS"
    for row in rows:
        payload=json.dumps([row['at_utc'],row['case_id'],row['action'],row['note'],previous],ensure_ascii=False,separators=(',',':'))
        if row['prior_hash'] != previous or row['hash'] != hashlib.sha256(payload.encode()).hexdigest():
            return False
        previous=row['hash']
    return True


def run_server(port, db, launch=False):
    init_db(db)
    token=secrets.token_urlsafe(32)
    ui=(ROOT/'index.html').read_bytes()
    class Handler(BaseHTTPRequestHandler):
        def _headers(self,status=200,ctype='application/json; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type',ctype)
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'")
            self.end_headers()
        def _json(self,payload,status=200):
            self._headers(status)
            self.wfile.write(json.dumps(payload,ensure_ascii=False).encode())
        def do_GET(self):
            if self.headers.get('Host') != f'127.0.0.1:{port}': return self._json({'error':'Host rejected'},403)
            route=urlparse(self.path).path
            if route=='/':
                self._headers(200,'text/html; charset=utf-8')
                self.wfile.write(ui)
            elif route=='/api/state':
                rows=events(db)
                self._json({'token':token,'cases':CASES,'events':[{'id':x['id'],'at_utc':x['at_utc'],'case_id':x['case_id'],'action':x['action'],'note':x['note']} for x in rows], 'audit_chain_valid':verify_events(rows),'synthetic_only':True,'gate':{'clinical_validation':'NOT_ESTABLISHED','g1':'HOLD','causal':'HOLD','ai_model':'NOT_TRAINED'}})
            elif route=='/api/p1/insights':
                self._json({'synthetic_only':True,'rules_version':RULE_VERSION,'feature_version':FEATURE_VERSION,'cases':all_results(),'clinical_validation':'NOT_ESTABLISHED','model_status':'NOT_TRAINED'})
            elif route=='/health':
                self._json({'status':'P0_SYNTHETIC_DEMO','clinical_use':False})
            else:
                self._json({'error':'Not found'},404)
        def do_POST(self):
            if self.headers.get('Host') != f'127.0.0.1:{port}': return self._json({'error':'Host rejected'},403)
            if urlparse(self.path).path!='/api/review':
                return self._json({'error':'Not found'},404)
            origin=self.headers.get('Origin','')
            if origin and origin!=f'http://127.0.0.1:{port}':
                return self._json({'error':'Origin rejected'},403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if n<=0 or n>2048: raise ValueError('Invalid request size')
                body=json.loads(self.rfile.read(n))
                if self.headers.get('X-Demo-Token')!=token: return self._json({'error':'Token rejected'},403)
                if not isinstance(body,dict) or set(body)-{'case_id','action','note'}: raise ValueError('Invalid fields')
                digest=add_event(db,body.get('case_id'),body.get('action'),body.get('note',''))
                return self._json({'ok':True,'event_hash':digest,'clinical_approval':False})
            except (ValueError,TypeError,json.JSONDecodeError) as e:
                return self._json({'error':str(e)},400)
        def log_message(self,fmt,*args):
            if '/api/' not in str(args): super().log_message(fmt,*args)
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    url=f'http://127.0.0.1:{port}'
    print(f'TRUST-Rx AI P1 DEMO: {url}',flush=True)
    print('SYNTHETIC DATA ONLY | NOT FOR CLINICAL USE | CTRL+C TO STOP',flush=True)
    if launch: threading.Timer(0.6,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/'test.db'
        init_db(db)
        assert events(db)==[]
        add_event(db,'SYN-001','NEEDS_REVIEW','demo')
        add_event(db,'SYN-001','REVIEWED_DEMO','Synthetic case only')
        rows=events(db)
        assert len(rows)==2 and verify_events(rows)
        with closing(sqlite3.connect(db)) as c:
            c.execute("UPDATE events SET note='modified' WHERE id=1")
            c.commit()
        assert not verify_events(events(db))
        try: add_event(db,'REAL-123','REVIEWED_DEMO','')
        except ValueError: pass
        else: raise AssertionError('Non-synthetic case accepted')
        try: add_event(db,'SYN-001','APPROVED','')
        except ValueError: pass
        else: raise AssertionError('Clinical approval action accepted')
        try: add_event(db,'SYN-002','NEEDS_REVIEW','demo')
        except ValueError: pass
        else: raise AssertionError('Failed to block write after detected audit corruption')
    assert all(c['id'].startswith('SYN-') for c in CASES)
    p1_engine_test()
    print('P1 SELF-TEST PASS: explicit SQLite close, integrity gate, synthetic-only cases, disallowed actions')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--self-test',action='store_true')
    ap.add_argument('--port',type=int,default=8765)
    ap.add_argument('--open',action='store_true')
    ap.add_argument('--db',default=str(ROOT/'runtime'/'demo_events.sqlite'))
    args=ap.parse_args()
    if args.self_test: self_test()
    else:
        if args.port<1024 or args.port>65535: ap.error('Port must be 1024..65535')
        db=Path(args.db);db.parent.mkdir(parents=True,exist_ok=True)
        run_server(args.port,db,args.open)
