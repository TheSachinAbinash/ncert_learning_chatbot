"""Original authored canonical-content demo; reviews are explicitly automated."""

import argparse
from pathlib import Path

from reportlab.pdfgen import canvas

from .jobs import JobStore
from .unit_review import build_bundle,empty_session,canonical
from .review import IDENTITY,review_key
from .content_pack import source_material,build_pack as build_source_pack
from .canonical_content import (from_pack,make_block,source_range,refresh,attach_regions,linked_revisions,
                                empty_decisions,CHECKS,build_pack)
from .library_builder import build
from study.library import Library

REVIEWER='Original fixture author (automated; not curriculum approval)'
STAMP='2026-10-23T12:00:00.000Z'
LINES=[['Original canonical fixture','Resistance relates voltage and current.',
        'Material     Resistance','Copper       2','Iron         20','V = I R',
        'I: current; unit A; steady temperature.','Fig. 1: Original circuit.'],
       ['Worked example','For this authored example, I = 2 A and R = 3 ohm.',
        'V = 6 V.','Exercise: identify the unit of current.','1. Read the source.','2. Check units.']]


def fixture(root):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=False);source=root/'original.pdf'
    pdf=canvas.Canvas(str(source),pagesize=(600,800),invariant=1)
    for number,lines in enumerate(LINES):
        for i,line in enumerate(lines):pdf.drawString(50,750-i*26,line)
        if number==0:
            pdf.line(100,450,300,450);pdf.rect(170,430,40,40);pdf.line(100,450,100,400);pdf.line(100,400,300,400);pdf.line(300,400,300,450)
        pdf.showPage()
    pdf.save();store=JobStore(root/'jobs.sqlite3');job=store.create(source);store.run(job)
    snapshot,assets=store.snapshot(job);bundle=build_bundle([snapshot]);session=empty_session(bundle)
    for target in bundle['targets']:
        record={k:target[k] for k in IDENTITY}
        record.update(eligible_for_answer_index=False,revisions=[{'revision':1,'state':'verified_text','text':target['text'],
            'reason':'Automated reproduction of original authored source, not independent human review.',
            'reviewer':REVIEWER,'updated_at':STAMP,'checks':{'compared_with_source':True,'text_complete_for_region':True},'eligible_for_answer_index':False}])
        session['text_reviews']['records'].append(record)
    latest={review_key(r):r['revisions'][-1] for r in session['text_reviews']['records']}
    for unit in bundle['units']:
        session['unit_decisions']['records'].append({'unit_key':unit['key'],'unit_sha256':unit['review_sha256'],
            'state':'ready_for_pack','reviewer':REVIEWER,'reason':'Original automated author fixture only.',
            'checks':{k:True for k in ['source_compared','text_scope_complete','structures_checked','exclusions_reviewed']},
            'text_review_snapshot':[{'target':key,'revision':latest[key]} for key in unit['targets']],
            'selected_visuals':[],'include_hidden_source':False,'updated_at':STAMP,'eligible_for_answer_index':False})
    material=source_material([snapshot],bundle,{f'{job}/{name}':data for name,data in assets.items()})
    source_pack=build_source_pack(material,session,title='Original canonical demonstration',version='0.1.0',mode='reviewed')
    content=from_pack(source_pack);content['blocks']=[];excluded=set();by_text={}
    for unit,entry in zip(content['units'],source_pack['entries']):
        span=entry['text_spans'][0];cursor=0
        for i,line in enumerate(span['text'].splitlines(keepends=True)):
            value=line.rstrip('\r\n');kind='paragraph'
            if value in {'Original canonical fixture','Worked example'}:kind='heading'
            elif value.startswith('Fig.'):kind='caption'
            elif value.startswith('Exercise:'):kind='exercise'
            elif value.startswith(('1.','2.')):kind='list'
            elif value=='V = I R':kind='equation'
            elif value.startswith('For this authored'):kind='worked_example'
            block=make_block(unit,f'line-{i}',kind,i,text_value=value,
                             ranges=[source_range(span,cursor,cursor+len(line))],method='authored_source_line_annotation')
            if value.startswith(('Material','Copper','Iron')):excluded.add(block['id'])
            content['blocks'].append(block);by_text[value]=block;cursor+=len(line)
    unit=content['units'][0]
    table=make_block(unit,'resistance-table','table',100,bbox=[.08,.105,.7,.21],method='manual_source_table')
    cells=[]
    for r,row in enumerate([['Material','Resistance'],['Copper','2'],['Iron','20']]):
        for c,value in enumerate(row):
            cells.append({'row':r,'column':c,'row_span':1,'column_span':1,'state':'value','text':value,
                          'bbox':None,'source_ranges':[],'covered_by':None})
    table['table']={'rows':3,'columns':2,'header_rows':[0],'header_columns':[0],'cells':cells}
    content['blocks'].append(table)
    figure=make_block(unit,'circuit-figure','figure',101,bbox=[.14,.39,.53,.52],method='manual_vector_source_region')
    caption=next(b for b in content['blocks'] if b['kind']=='caption')
    figure['links']=[{'relation':'caption','block_id':caption['id']}];caption['links']=[{'relation':'figure','block_id':figure['id']}]
    number=make_block(unit,'circuit-number','caption',102,text_value='Fig. 1',method='explicit_source_figure_number')
    ref=caption['source_ranges'][0];number['source_ranges']=[{**ref,'end':ref['start']+len(number['text'])}]
    figure['links'].append({'relation':'figure_number','block_id':number['id']});content['blocks'].append(number)
    equation=by_text['V = I R'];definition=by_text['I: current; unit A; steady temperature.']
    equation['links']=[{'relation':r,'block_id':definition['id']} for r in ['defines','units','conditions']]
    example=next(b for b in content['blocks'] if b['kind']=='worked_example')
    equation['links'].append({'relation':'worked_example','block_id':example['id']})
    content['blocks'].append(figure)
    # The two final numbered lines are explicitly related, not joined by a model.
    by_text['1. Read the source.']['links']=[{'relation':'continues','block_id':by_text['2. Check units.']['id']}]
    refresh(content);content,region_assets=attach_regions(content,{unit['unit_key']:source})
    decisions=empty_decisions()
    for block in content['blocks']:
        include=block['id'] not in excluded
        decisions['records'].append({'block_id':block['id'],'block_revision':block['revision_id'],'linked_revisions':linked_revisions(content,block),'state':'included' if include else 'excluded',
            'reviewer':REVIEWER,'reason':'Original automated author fixture.' if include else 'Table text is represented by reviewed cells; source line/spacing retained as explicit exclusion.',
            'checks':{k:include for k in CHECKS},'updated_at':STAMP,'eligible_for_answer_index':False})
    pack=build_pack(source_pack,content,decisions,region_assets,mode='reviewed')
    catalog={'schema_version':1,'kind':'study_source_catalog','pack_content_id':pack['content_id'],
        'books':[{'id':'original-canonical','source_id':unit['source_id'],'document_id':unit['document_id'],
                  'title':'Original canonical fixture','subject':'Physics','class_level':None,'edition':'fixture-1',
                  'language':'en','publisher':'Project fixture author','source_role':'original_demo'}],
        'chapters':[{'book_id':'original-canonical','id':'original','title':'Authored fixture','order':1}],
        'units':[{'unit_key':u['unit_key'],'book_id':'original-canonical','chapter_id':'original','printed_page_label':None} for u in content['units']]}
    return source_pack,content,decisions,region_assets,pack,catalog


def run(root):
    root=Path(root).resolve();source,content,reviews,assets,pack,catalog=fixture(root)
    for name,value in [('source-pack.json',source),('content.json',content),('structure-reviews.json',reviews),('region-assets.json',assets),('canonical-pack.json',pack),('catalog.json',catalog)]:
        (root/name).write_text(canonical(value),encoding='utf-8')
    report=build(pack,catalog,root/'library.sqlite3');library=Library(root/'library.sqlite3')
    lookup=library.search('Iron Resistance',book_id='original-canonical')
    row=next(r for r in lookup['results'] if r['structure']['kind']=='table')
    for excerpt in row['excerpts']:
        if library.resolve_citation(excerpt['citation'])['quote']!=excerpt['quote']:raise ValueError('Cell citation changed.')
    figure=next(b for b in content['blocks'] if b['kind']=='figure');linked=library.read_block(figure['id'])
    if linked['linked_blocks'][0]['block']['kind']!='caption':raise ValueError('Figure caption link lost.')
    if library.asset(figure['asset']['path'])!=__import__('base64').b64decode(assets[0]['data_base64']):raise ValueError('Original crop changed.')
    verification={'library':report,'table_lookup':lookup,'cell_citations_roundtrip':True,'figure_caption_and_original_crop':True,
                  'automated_original_fixture_only':True,'eligible_for_answer_index':False}
    (root/'verification.json').write_text(canonical(verification),encoding='utf-8')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('root',type=Path);args=parser.parse_args()
    print(canonical(run(args.root)))


if __name__=='__main__':main()
