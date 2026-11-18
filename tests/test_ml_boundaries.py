import sys,unittest,math,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'ml'))
import p2a_pipeline as p
import numpy as np
class MLBoundaryTests(unittest.TestCase):
 def test_target_no_silent_coercion(self):
  for y in ([0.9,1.9],[0,2],[0,float('nan')]):
   with self.assertRaises(ValueError):p.metrics(y,[.2,.8])
 def test_shapes_and_probabilities(self):
  for y,pr in [([],[]),([0,1],[.2]),([0,1],[[.2],[.8]]),([0,1],[.2,2]),([0,1],[.2,float('nan')])]:
   with self.assertRaises(ValueError):p.metrics(y,pr)
 def test_independent_arithmetic(self):
  r=p.metrics([0,1],[.2,.8]);self.assertAlmostEqual(r['brier'],.04);self.assertAlmostEqual(r['log_loss'],-math.log(.8));self.assertEqual(r['auroc'],1)
 def test_single_class(self):
  r=p.metrics([0,0],[.1,.2]);self.assertIsNone(r['auroc']);self.assertIsNone(r['auprc'])
 def test_split_excludes_ids_and_outcome(self):
  d=p.generate(600);a,b,c=p.split(d);self.assertEqual(len(a)+len(b)+len(c),600)
  self.assertLess(a.anchor_time_utc.max(),b.anchor_time_utc.min());self.assertLess(b.anchor_time_utc.max(),c.anchor_time_utc.min())
  self.assertFalse(set(p.FEATURES)&{'synthetic_outcome','synthetic_id','anchor_time_utc'})
 def test_duplicate_ids_rejected(self):
  d=p.generate(600);d.loc[1,'synthetic_id']=d.loc[0,'synthetic_id']
  with self.assertRaises(ValueError):p.split(d)
 def test_seed_reproducibility(self):
  self.assertTrue(p.generate(600).equals(p.generate(600)))
 def test_train_only_preprocessing(self):
  d=p.generate(600);a,b,c=p.split(d);model=p.models()['logistic_baseline'];model.fit(a[p.FEATURES],a.synthetic_outcome)
  imputer=model.named_steps['prep'].named_transformers_['num'].named_steps['impute']
  np.testing.assert_allclose(imputer.statistics_,np.nanmedian(a[p.NUM].to_numpy(),axis=0))
 def test_sample_bounds(self):
  for n in [True,3,600.1,100001]:
   with self.assertRaises(ValueError):p.generate(n)
if __name__=='__main__':unittest.main()
