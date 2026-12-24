import importlib.util,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parents[1]
def module(name):
 spec=importlib.util.spec_from_file_location(name,HERE/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
recovery=module('recover_schedules');evaluation=module('evaluate_predictions')
class CharPage:
 def __init__(self,cs):self.chars=cs
def char(text,x,y,size=11,font='SutonnyMJ'):
 return dict(text=text,x0=x,size=size,fontname=font,matrix=(1,0,0,1,x,y))
class PreparationTests(unittest.TestCase):
 def test_prebase_glyph_stream_order_preserves_conjunct(self):
  # Sorting by x puts the ra-phala before the base; retain stream order.
  p=CharPage([char('c',30,100),char('Ö',29,100),char('avb',34,100)])
  self.assertEqual(recovery.recover(p)[0]['text'],'প্রধান')
 def test_superscript_marker_binds_to_next_body_line(self):
  p=CharPage([char('1',10,106,8.04),char('[47 Aby‡”Q`]',12,100)])
  self.assertEqual(recovery.recover(p)[0]['text'],'১[৪৭ অনুচ্ছেদ]')
 def test_real_english_preserved_and_rotated_watermark_removed(self):
  watermark=char('copyright',20,80,26,'Arial');watermark['matrix']=(.7,.7,-.7,.7,20,80)
  p=CharPage([char('withdraw',10,100,11,'Arial'),watermark])
  self.assertEqual(recovery.recover(p)[0]['text'],'withdraw')
 def test_multiline_margin_caption_does_not_interrupt_body(self):
  p=CharPage([char('miKvix',130,400,9),char('Kg©',130,386,9),char('1| evsjv',205,400),char('†`k',205,386)])
  result=recovery.recover(p,margin=True)
  self.assertEqual(result[0]['text'],'সরকারী কর্ম')
  self.assertEqual(result[1]['text'],'১। বাংলা')
  self.assertEqual(result[2]['text'],'দেশ')
 def test_fabricated_citation_fails_even_if_answer_has_required_word(self):
  case=dict(id='p1',document_id='d1',context='রাষ্ট্রভাষা বাংলা',required_source_fragments=['বাংলা'])
  pred=dict(id='p1',model_id='test-fixture',model_revision='unit-test',answer='রাষ্ট্রভাষা বাংলা',citations=[dict(document_id='d1',quote='রাষ্ট্রভাষা হিন্দি')])
  result=evaluation.evaluate([case],[pred]);self.assertEqual(result['citation_checks_passed'],0)
  self.assertEqual(result['semantic_correctness'],'not_scored')
 def test_wrong_document_duplicate_and_missing_predictions_are_detected(self):
  case=dict(id='p1',document_id='d1',context='রাষ্ট্রভাষা বাংলা',required_source_fragments=['বাংলা'])
  pred=dict(id='p1',model_id='test-fixture',model_revision='unit-test',answer='রাষ্ট্রভাষা বাংলা',citations=[dict(document_id='wrong',quote='রাষ্ট্রভাষা বাংলা')])
  self.assertEqual(evaluation.evaluate([case],[pred])['citation_checks_passed'],0)
  self.assertEqual(evaluation.evaluate([case],[])['missing_prediction_ids'],['p1'])
  with self.assertRaises(ValueError):evaluation.evaluate([case],[pred,pred])
if __name__=='__main__':unittest.main()
