"""Missing/mislocated anchors cannot become successful extraction diagnostics."""

import copy
import unittest

from ingestion.benchmark import evaluate
from ingestion.inspect_pdf import InspectionError
from ingestion.vision_benchmark import distance,score,local_api


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.snapshot={'source':{'id':'own'},'document_id':'sha256:'+'a'*64,'units':[{'number':1}],
          'results':[{'unit_number':1,'width':100,'height':100,'native':{'native_text':'NaCl C≡N',
          'words':[{'text':'NaCl','bbox':[1,1,20,20]},{'text':'C≡N','bbox':[60,60,90,90]}]},
          'ocr':{'status':'recognized_unverified','text':'NaCl C≡N','coordinate_mapping_verified':False,'words':[]}}]}
        self.challenge={'schema_version':1,'kind':'ingestion_anchor_challenge','split':'development_diagnostic',
          'source_id':'own','document_id':'sha256:'+'a'*64,'cases':[{'id':'bond','unit_number':1,'bbox':[0,0,.3,.3],'expected':'C≡N'}]}

    def test_an_anchor_elsewhere_on_the_page_is_not_a_spatial_match(self):
        result=evaluate(self.snapshot,self.challenge)['cases'][0]['methods']
        self.assertFalse(result['native']['spatial_match']);self.assertTrue(result['native']['unit_literal_present'])
        self.assertIsNone(result['ocr']['spatial_match']);self.assertEqual(result['ocr']['spatial_status'],'mapping_unverified')

    def test_source_scope_and_unselected_units_are_rejected(self):
        for key,value in [('source_id','other'),('document_id','sha256:'+'b'*64)]:
            challenge=copy.deepcopy(self.challenge);challenge[key]=value
            with self.assertRaises(InspectionError):evaluate(self.snapshot,challenge)
        self.challenge['cases'][0]['unit_number']=2
        with self.assertRaises(InspectionError):evaluate(self.snapshot,self.challenge)

    def test_notation_case_and_table_cell_positions_are_not_normalized_away(self):
        case={'expected_text':'NaCl C≡N','expected_tables':[[['NaCl','C≡N']]]}
        result=score(case,{'text':'Nacl C=N','tables':[{'rows':[['C≡N','NaCl']]}],'uncertain':[]})
        self.assertGreater(result['character_error_rate'],0);self.assertEqual(result['matching_cells'],0)
        self.assertFalse(result['exact_tables']);self.assertFalse(result['eligible_for_answer_index'])
        self.assertEqual(distance('kitten','sitting'),3)

    def test_blank_invention_and_unsupported_table_baseline_stay_explicit(self):
        case={'expected_text':'','expected_tables':[]}
        self.assertTrue(score(case,{'text':'invented','tables':[],'uncertain':[]})['blank_invention'])
        self.assertTrue(score(case,{'text':'','tables':[],'uncertain':['invented diagram']})['blank_invention'])
        self.assertFalse(score(case,{'text':'','tables':[],'uncertain':[]})['blank_invention'])
        self.assertIsNone(score(case,{'text':'','tables':[],'uncertain':[]},table_supported=False)['exact_tables'])

    def test_private_images_cannot_be_sent_to_a_remote_endpoint(self):
        for base in ['https://example.com','http://127.0.0.1.example.com','http://user@127.0.0.1','http://localhost/remote']:
            with self.assertRaises(InspectionError):local_api(base,'/api/chat',{})


if __name__=='__main__':unittest.main()
