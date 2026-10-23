"""Shared version/field definitions; browser data is generated from this source."""

import json
from pathlib import Path

CONTRACT = json.loads((Path(__file__).resolve().parents[1] / 'contracts/review-v2.schema.json').read_text(encoding='utf-8'))
SCHEMA_VERSION = CONTRACT['properties']['schema_version']['const']
VISIBILITIES = CONTRACT['$defs']['visibility']['enum']
SCOPE_FIELDS = set(CONTRACT['$defs']['scopeRecord']['required'])
UNIT_KINDS = CONTRACT['$defs']['unit']['properties']['kind']['enum']


def browser_contract():
    return ('globalThis.ReviewContract=' + json.dumps(CONTRACT,ensure_ascii=True,separators=(',',':')) + ';\n').encode('utf-8')
