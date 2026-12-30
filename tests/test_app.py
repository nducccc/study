import tempfile
import unittest
from pathlib import Path
import app as bio_app

class BioMasterTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.old=bio_app.DB_PATH; bio_app.DB_PATH=Path(self.tmp.name)/'test.db'; bio_app.init_db(); self.client=bio_app.app.test_client()
 def tearDown(self): bio_app.DB_PATH=self.old; self.tmp.cleanup()
 def add_question(self):
  bio_app.insert_questions([{'prompt':'DNA có mấy mạch?','options':{'A':'Một','B':'Hai'},'answer':'B','explanation':'DNA thường gồm hai mạch.'}])
 def test_home(self): self.assertEqual(self.client.get('/').status_code,200)
 def test_add(self):
  r=self.client.post('/admin/add',data={'prompt':'Câu hỏi','option_A':'Một','option_B':'Hai','answer':'A'},follow_redirects=True); self.assertEqual(r.status_code,200)
 def test_submit(self):
  self.add_question()
  with bio_app.db() as c: qid=c.execute('SELECT id FROM questions').fetchone()[0]
  r=self.client.post('/quiz/submit',json={'answers':{str(qid):'B'}}); self.assertEqual(r.get_json()['score'],10.0)
 def test_review(self):
  self.add_question()
  with bio_app.db() as c: qid=c.execute('SELECT id FROM questions').fetchone()[0]
  self.assertTrue(self.client.post(f'/review/{qid}').get_json()['saved'])
 def test_invalid_answer(self):
  with self.assertRaises(ValueError): bio_app.normalize_question({'prompt':'x','options':{'A':'a','B':'b'},'answer':'C'})

if __name__=='__main__': unittest.main()
