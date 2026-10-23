"""Reproduce source lookup with original, explicitly automated demo content."""

import argparse
import json
from pathlib import Path

from reportlab.pdfgen import canvas

from .jobs import JobStore
from .content_pack import source_material,build_pack
from .unit_review import build_bundle,empty_session,canonical
from .review import IDENTITY,review_key
from .library_builder import build
from study.library import Library


def run(root):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=False)
    source=root/'original-demo.pdf'
    pages=[['Original demonstration: electricity','Voltage is the potential difference between two points.',
            'Source content is for an ingestion demonstration.'],
           ['Original demonstration: resistance','For this example, V = I R.',
            'Keep the original equation visible when studying.']]
    pdf=canvas.Canvas(str(source),pagesize=(420,300),invariant=1)
    for lines in pages:
        for n,line in enumerate(lines):pdf.drawString(24,250-n*30,line)
        pdf.showPage()
    pdf.save()
    store=JobStore(root/'jobs.sqlite3');job=store.create(source);store.run(job)
    snapshot,blobs=store.snapshot(job);bundle=build_bundle([snapshot]);session=empty_session(bundle)
    reviewer='Original fixture author (automated demo)'
    for target,lines in zip(bundle['targets'],pages):
        if target['text']!='\n'.join(lines):raise ValueError('Original demo text was not extracted exactly.')
        record={k:target[k] for k in IDENTITY};record.update(eligible_for_answer_index=False,revisions=[{
            'revision':1,'state':'verified_text','text':target['text'],'reason':'Automated reproduction of authored fixture; not a human or NCERT content approval.',
            'reviewer':reviewer,'updated_at':'2026-10-22T12:00:00.000Z',
            'checks':{'compared_with_source':True,'text_complete_for_region':True},'eligible_for_answer_index':False}])
        session['text_reviews']['records'].append(record)
    latest={review_key(r):r['revisions'][-1] for r in session['text_reviews']['records']}
    for unit in bundle['units']:
        session['unit_decisions']['records'].append({'unit_key':unit['key'],'unit_sha256':unit['review_sha256'],
            'state':'ready_for_pack','reviewer':reviewer,'reason':'Original two-page automated demo fixture only.',
            'checks':{'source_compared':True,'text_scope_complete':True,'structures_checked':True,'exclusions_reviewed':True},
            'text_review_snapshot':[{'target':key,'revision':latest[key]} for key in unit['targets']],
            'selected_visuals':[],'include_hidden_source':False,'updated_at':'2026-10-22T12:00:00.000Z','eligible_for_answer_index':False})
    material=source_material([snapshot],bundle,{f'{job}/{name}':data for name,data in blobs.items()})
    pack=build_pack(material,session,title='Original source lookup demonstration',version='0.1.0',mode='reviewed')
    catalog={'schema_version':1,'kind':'study_source_catalog','pack_content_id':pack['content_id'],
        'books':[{'id':'original-demo','source_id':snapshot['source']['id'],'document_id':snapshot['document_id'],
                  'title':'Original demonstration content','subject':'Physics','class_level':None,'edition':'demo-1',
                  'language':'en','publisher':'Project fixture author','source_role':'original_demo'}],
        'chapters':[{'book_id':'original-demo','id':'electricity','title':'Electricity demonstration','order':1},
                    {'book_id':'original-demo','id':'resistance','title':'Resistance demonstration','order':2}],
        'units':[{'unit_key':unit['key'],'book_id':'original-demo','chapter_id':chapter,'printed_page_label':None}
                 for unit,chapter in zip(bundle['units'],['electricity','resistance'])]}
    (root/'demo.ncertpack.json').write_text(canonical(pack),encoding='utf-8')
    (root/'catalog.json').write_text(canonical(catalog),encoding='utf-8')
    report=build(pack,catalog,root/'library.sqlite3');library=Library(root/'library.sqlite3')
    lookup=library.search('voltage difference',book_id='original-demo',chapter_id='electricity')
    citation=lookup['results'][0]['citation'];resolved=library.resolve_citation(citation)
    if resolved['quote']!=lookup['results'][0]['quote']:raise ValueError('Demo citation round-trip differs.')
    (root/'example-citation.json').write_text(canonical(citation),encoding='utf-8')
    verification={'library':report,'query':lookup,'citation_roundtrip':True,
        'missing_topic':library.search('photosynthesis')['status'],
        'missing_edition':library.search('voltage',edition='not-installed')['status'],
        'eligible_for_answer_index':False,'fixture_review':'automated author reproduction, not human-reviewed curriculum material'}
    (root/'verification.json').write_text(canonical(verification),encoding='utf-8')
    return {'library':report,'citation_roundtrip':True,'retained_bytes':sum(p.stat().st_size for p in root.rglob('*') if p.is_file())}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('root',type=Path);args=parser.parse_args()
    print(json.dumps(run(args.root)))


if __name__=='__main__':main()
