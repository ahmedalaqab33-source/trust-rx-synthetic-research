import sys,unittest,tempfile,sqlite3,concurrent.futures,threading,copy
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'demo'))
import app,p1_engine
class DemoBoundaryTests(unittest.TestCase):
 def test_concurrent_chain(self):
  with tempfile.TemporaryDirectory() as td:
   db=Path(td)/'events.sqlite';app.init_db(db);barrier=threading.Barrier(16)
   def add(i):barrier.wait();return app.add_event(db,'SYN-001','NEEDS_REVIEW','demo')
   with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:results=list(pool.map(add,range(16)))
   self.assertEqual(len(results),16);self.assertTrue(app.verify_events(app.events(db)))
 def test_free_text_rejected_without_write(self):
  with tempfile.TemporaryDirectory() as td:
   db=Path(td)/'events.sqlite';app.init_db(db)
   with self.assertRaises(ValueError):app.add_event(db,'SYN-001','NEEDS_REVIEW','arbitrary external sensitive text')
   self.assertEqual(app.events(db),[])
 def test_future_value_excluded(self):
  r=p1_engine.compute(copy.deepcopy(p1_engine.SYNTHETIC_RECORDS[0]))
  self.assertEqual(r['features']['last_prior_scr_mg_dl'],1.2);self.assertEqual(r['future_observations_ignored'],1)
 def test_modified_case_rejected(self):
  r=copy.deepcopy(p1_engine.SYNTHETIC_RECORDS[0]);r['observations'][0]['value']=1.5
  with self.assertRaises(ValueError):p1_engine.compute(r)
 def test_tamper_blocks_write(self):
  with tempfile.TemporaryDirectory() as td:
   db=Path(td)/'events.sqlite';app.init_db(db);app.add_event(db,'SYN-001','NEEDS_REVIEW','demo')
   with closing(sqlite3.connect(db)) as c:c.execute("UPDATE events SET note='changed'");c.commit()
   with self.assertRaises(ValueError):app.add_event(db,'SYN-002','NEEDS_REVIEW','demo')
if __name__=='__main__':unittest.main()
