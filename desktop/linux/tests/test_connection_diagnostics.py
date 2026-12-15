import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from connection_diagnostics import summarize
class ConnectionDiagnosticsTests(unittest.TestCase):
 def facts(self):return dict(host_configured=True,paired=True,probe_state='online',probe_age=2,engine_present=True,decoder_active=False,input_present=False,profile='smooth')
 def test_stale_probe_does_not_establish_connectivity(self):
  facts=self.facts();facts['probe_age']=60
  report=summarize(**facts)
  self.assertEqual(report['checks'][2]['status'],'not-measured')
 def test_discovery_does_not_claim_video_or_input_success(self):
  report=summarize(**self.facts());self.assertEqual(report['checks'][2]['status'],'observed')
  self.assertEqual(report['checks'][4]['status'],'not-measured');self.assertEqual(report['checks'][5]['status'],'not-measured')
 def test_profile_is_allowlisted_and_missing_components_are_specific(self):
  facts=self.facts();facts.update(profile='private-value',paired=False,engine_present=False,probe_state='offline')
  report=summarize(**facts);self.assertNotIn('private-value',str(report));self.assertEqual(report['checks'][1]['status'],'missing');self.assertEqual(report['checks'][3]['status'],'missing');self.assertEqual(report['checks'][2]['status'],'not-observed')

 def test_brief_accepts_only_known_labels_and_reports_status_changes(self):
  from connection_diagnostics import connection_brief
  old=summarize(**self.facts())
  facts=self.facts()
  facts.update(probe_age=80,decoder_active=True)
  new=summarize(**facts)
  new['host']='hidden-address'
  new['checks'][0]['ru']='hidden-key'
  new['checks'].append(dict(code='hidden-ID',status='observed'))
  brief=connection_brief(old,new,True)
  self.assertNotIn('hidden',brief)
  self.assertIn('Ответ консоли · Обнаружено → Нет измерения',brief)
  self.assertIn('Видеокадры · Нет измерения → Обнаружено',brief)
  self.assertNotIn('→',connection_brief(old,old))
