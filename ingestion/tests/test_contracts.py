"""The same policy vectors drive Python, Node, and generated browser data."""

import copy
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from ingestion.inspect_pdf import InspectionError
from ingestion.review_contract import CONTRACT,browser_contract
from ingestion.unit_review import readiness

ROOT=Path(__file__).resolve().parents[2]


class ContractTests(unittest.TestCase):
    def test_shared_review_conformance_vectors(self):
        fixture=json.loads((ROOT/'contracts/review-conformance.json').read_text(encoding='utf-8'))
        for case in fixture['cases']:
            data=copy.deepcopy(fixture)
            for patch in case['patches']:
                parent=data[patch['root']]
                for part in patch['path'][:-1]:parent=parent[part]
                parent[patch['path'][-1]]=copy.deepcopy(patch['value'])
            try:actual=readiness(data['bundle'],data['session']['text_reviews'],data['session']['unit_decisions'])[0]['state']
            except InspectionError:actual='rejected'
            with self.subTest(case=case['name']):self.assertEqual(actual,case['expected'])

    @unittest.skipUnless(shutil.which('node'),'Node required for generated browser contract')
    def test_generated_browser_contract_matches_the_shared_schema(self):
        script="const vm=require('node:vm'),fs=require('node:fs'),x={};vm.runInNewContext(fs.readFileSync(0,'utf8'),x);process.stdout.write(JSON.stringify(x.ReviewContract));"
        result=subprocess.run([shutil.which('node'),'-e',script],input=browser_contract().decode(),encoding='utf-8',capture_output=True,check=True)
        self.assertEqual(json.loads(result.stdout),CONTRACT)


if __name__=='__main__':unittest.main()
