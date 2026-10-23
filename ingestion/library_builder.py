"""Validate a reviewed source pack and compile an offline source-lookup library."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile

from study.library import APPLICATION_ID,MAX_LIBRARY_BYTES,Library,LibraryError,canonical,digest,read_json,require
from .content_pack import validate_pack


def validate_catalog(pack,catalog):
    require(isinstance(catalog,dict) and set(catalog)=={'schema_version','kind','pack_content_id','books','chapters','units'}
            and type(catalog['schema_version']) is int and catalog['schema_version']==1
            and catalog['kind']=='study_source_catalog' and catalog['pack_content_id']==pack['content_id'],"Catalog must match this exact pack version.")
    entries={e['unit_key']:e for e in pack['entries']}
    require(isinstance(catalog['books'],list) and 1<=len(catalog['books'])<=10,"Use 1–10 catalog books.")
    books={};sources=set()
    for book in catalog['books']:
        fields={'id','source_id','document_id','title','subject','class_level','edition','language','publisher','source_role'}
        require(isinstance(book,dict) and set(book)==fields,"Invalid book metadata fields.")
        require(isinstance(book['id'],str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',book['id']) and book['id'] not in books,"Invalid or duplicate book ID.")
        require(all(isinstance(book[k],str) and 0<len(book[k].strip())<=200 for k in fields-{'class_level','edition'}),"Invalid book metadata text.")
        require(book['edition'] is None or isinstance(book['edition'],str) and 0<len(book['edition'].strip())<=80,"Unknown edition must be null.")
        require(book['class_level'] is None or type(book['class_level']) is int and 1<=book['class_level']<=12,"Unknown class must be null.")
        require(book['subject'] in {'Physics','Chemistry','Biology','Other'} and book['source_role'] in {'textbook','supplementary','original_demo'},"Invalid subject or source role.")
        identity=(book['source_id'],book['document_id'])
        require(identity not in sources and any((e['source_id'],e['document_id'])==identity for e in entries.values()),"Duplicate or absent catalog source.")
        sources.add(identity);books[book['id']]=book
    require(isinstance(catalog['chapters'],list) and len(catalog['chapters'])<=250,"Invalid chapter list.")
    chapters={}
    for chapter in catalog['chapters']:
        require(isinstance(chapter,dict) and set(chapter)=={'book_id','id','title','order'} and chapter['book_id'] in books
                and isinstance(chapter['id'],str) and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',chapter['id'])
                and isinstance(chapter['title'],str) and 0<len(chapter['title'].strip())<=200
                and type(chapter['order']) is int and 0<=chapter['order']<=250,"Invalid chapter metadata.")
        key=(chapter['book_id'],chapter['id']);require(key not in chapters,"Duplicate chapter ID in a book.");chapters[key]=chapter
    require(isinstance(catalog['units'],list) and len(catalog['units'])==len(entries),"Catalog must cover every included source unit exactly once.")
    mapped={};physical=set()
    for unit in catalog['units']:
        require(isinstance(unit,dict) and set(unit)=={'unit_key','book_id','chapter_id','printed_page_label'}
                and unit['unit_key'] in entries and unit['unit_key'] not in mapped
                and (unit['book_id'],unit['chapter_id']) in chapters,"Unknown or duplicate unit/chapter mapping.")
        require(unit['printed_page_label'] is None or isinstance(unit['printed_page_label'],str)
                and 0<len(unit['printed_page_label'])<=40,"Unknown printed page must be null.")
        entry=entries[unit['unit_key']];book=books[unit['book_id']]
        require((book['source_id'],book['document_id'])==(entry['source_id'],entry['document_id']),"Catalog mapped a unit to another source or edition.")
        identity=(book['id'],entry['source_unit_number'])
        require(identity not in physical,"Choose one reviewed extraction variant per physical source unit.")
        physical.add(identity);mapped[unit['unit_key']]=unit
    require(set(mapped)==set(entries) and set(books)=={u['book_id'] for u in mapped.values()},"Catalog contains missing mappings or unused books.")
    return books,chapters,mapped


def build(pack,catalog,output):
    canonical_pack=None
    if pack.get('kind')=='ncert_canonical_source_pack':
        from .canonical_content import validate_canonical_pack
        validate_canonical_pack(pack);canonical_pack=pack
        require(pack['mode']=='reviewed','Only reviewed canonical content can enter source lookup.')
        require(catalog['pack_content_id']==pack['content_id'],'Catalog must match this exact canonical pack version.')
        pack=canonical_pack['source_pack']
    else:validate_pack(pack)
    require(pack['mode']=='reviewed',"Only a reviewed source pack can enter source lookup.")
    books,chapters,mapped=validate_catalog(pack,{**catalog,'pack_content_id':pack['content_id']} if canonical_pack else catalog)
    snapshots=[json.loads(j) for j in pack['source_material']['job_snapshots_json']]
    source_counts={(j['source']['id'],j['document_id']):j['source_units'] for j in snapshots}
    coverage=[{'book_id':b['id'],'source_units':source_counts[(b['source_id'],b['document_id'])],
               'included_units':sum(u['book_id']==b['id'] for u in mapped.values()),'scope':'selected reviewed units only'} for b in books.values()]
    descriptor={'pack_content_id':(canonical_pack or pack)['content_id'],'title':pack['title'],'version':pack['version'],
                'source_authority':'unverified','coverage':coverage,'excluded_units':pack['excluded_units'],
                'answer_policy':'not_approved_for_answers','eligible_for_answer_index':False}
    if canonical_pack:descriptor['canonical_content_version']=1
    library_id='sha256:'+digest({'descriptor':descriptor,'catalog':catalog})
    output=Path(output).resolve();require(not output.exists(),"Library output exists; choose a new file.")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix='library-build-') as directory:
        workspace=Path(directory).resolve();require(workspace.is_relative_to(output.parent),'Invalid library staging directory.')
        temporary=workspace/'library.sqlite3';connection=sqlite3.connect(temporary)
        try:
            connection.executescript(f'''PRAGMA application_id={APPLICATION_ID}; PRAGMA user_version={3 if canonical_pack else 2};
                CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE spans(id TEXT PRIMARY KEY,unit_key TEXT NOT NULL,text TEXT NOT NULL,data TEXT NOT NULL,sha256 TEXT NOT NULL);
                CREATE TABLE units(id TEXT PRIMARY KEY,data TEXT NOT NULL,sha256 TEXT NOT NULL);
                CREATE TABLE assets(path TEXT PRIMARY KEY,data BLOB NOT NULL,sha256 TEXT NOT NULL);
                CREATE VIRTUAL TABLE span_search USING fts5(text,tokenize='unicode61 remove_diacritics 0');''')
            if canonical_pack:
                connection.executescript('''CREATE TABLE blocks(id TEXT PRIMARY KEY,revision_id TEXT NOT NULL,data TEXT NOT NULL,sha256 TEXT NOT NULL);
                    CREATE TABLE content_views(id TEXT PRIMARY KEY,unit_key TEXT NOT NULL,text TEXT NOT NULL,data TEXT NOT NULL,sha256 TEXT NOT NULL);
                    CREATE TABLE view_spans(view_id TEXT NOT NULL,span_id TEXT NOT NULL,PRIMARY KEY(view_id,span_id));
                    CREATE VIRTUAL TABLE content_search USING fts5(text,tokenize='unicode61 remove_diacritics 0');''')
            for key,value in [('descriptor',descriptor),('catalog',catalog),('library_id',library_id)]:
                connection.execute('INSERT INTO metadata VALUES(?,?)',(key,canonical(value)))
            required_assets=set()
            for entry in pack['entries']:
                if entry['source_preview']:required_assets.add(entry['source_preview'])
                figures=entry['figures'];texts=entry['text_spans'];views=[];blocks=[]
                if canonical_pack:
                    from .canonical_compile import unit_records
                    texts,views,blocks,figures=unit_records(canonical_pack,entry['unit_key'])
                required_assets.update(v['preview'] for v in figures if v.get('preview'))
                mapping=mapped[entry['unit_key']];book=books[mapping['book_id']];chapter=chapters[(book['id'],mapping['chapter_id'])]
                source={**book,'chapter_id':chapter['id'],'chapter_title':chapter['title'],
                        'physical_unit_number':entry['source_unit_number'],'source_kind':entry['source_kind'],
                        'source_visibility':entry['source_visibility'],'hidden_source_included':entry['hidden_source_included'],
                        'printed_page_label':mapping['printed_page_label'],'unit_key':entry['unit_key'],'source_authority':'unverified'}
                unit_data={'unit_key':entry['unit_key'],'source':source,'source_preview':entry['source_preview'],
                           'figures':figures,'raw_table_candidates':[] if canonical_pack else entry['raw_table_candidates'],
                           'span_ids':[],'eligible_for_answer_index':False}
                if canonical_pack:
                    unit_data.update(block_ids=[b['id'] for b in blocks],coverage=[r for r in canonical_pack['coverage'] if r['unit_key']==entry['unit_key']])
                for span in texts:
                    span_id=span['id'] if canonical_pack else digest([pack['content_id'],entry['unit_key'],span['target_key'],span['revision']])
                    unit_data['span_ids'].append(span_id)
                    data={'id':span_id,'text':span['text'],'raw_text':span['raw_text'],'revision':span['revision'],
                          'source':source,'bbox':span['bbox'],'context':span['context'],'source_preview':entry['source_preview'],
                          'figures':span['figures'] if canonical_pack else figures,'eligible_for_answer_index':False}
                    cursor=connection.execute('INSERT INTO spans VALUES(?,?,?,?,?)',(span_id,entry['unit_key'],span['text'],canonical(data),digest(data)))
                    connection.execute('INSERT INTO span_search(rowid,text) VALUES(?,?)',(cursor.lastrowid,span['text']))
                for block in blocks:
                    data={**block,'source':source,'source_preview':entry['source_preview']}
                    connection.execute('INSERT INTO blocks VALUES(?,?,?,?)',(block['id'],block['revision_id'],canonical(data),digest(data)))
                for view in views:
                    cursor=connection.execute('INSERT INTO content_views VALUES(?,?,?,?,?)',(view['id'],entry['unit_key'],view['text'],canonical(view),digest(view)))
                    connection.execute('INSERT INTO content_search(rowid,text) VALUES(?,?)',(cursor.lastrowid,view['text']))
                    for span_id in sorted({c['span_id'] for c in view['components'] if c['span_id'] is not None}):
                        connection.execute('INSERT INTO view_spans VALUES(?,?)',(view['id'],span_id))
                connection.execute('INSERT INTO units VALUES(?,?,?)',(entry['unit_key'],canonical(unit_data),digest(unit_data)))
            for asset in [*pack['source_material']['assets'],*((canonical_pack or {}).get('assets',[]))]:
                if asset['path'] not in required_assets:continue
                connection.execute('INSERT INTO assets VALUES(?,?,?)',(asset['path'],base64.b64decode(asset['data_base64'],validate=True),asset['sha256']))
            connection.commit()
        finally:connection.close()
        require(temporary.stat().st_size<=MAX_LIBRARY_BYTES,"Study library exceeds 32 MiB.")
        library=Library(temporary)
        require(library.id==library_id,"Library validation differs from build.")
        # Windows rename refuses an existing target; POSIX hard-link publication does too.
        if os.name=='nt':os.rename(temporary,output)
        else:os.link(temporary,output)
    return {'library_id':library_id,'path':str(output),'bytes':output.stat().st_size,'books':len(books),
            'included_units':len(mapped),'eligible_for_answer_index':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('pack',type=Path)
    parser.add_argument('--catalog',type=Path,required=True);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    try:print(json.dumps(build(read_json(args.pack),read_json(args.catalog,128*1024),args.out)))
    except (ValueError,OSError,KeyError,TypeError,sqlite3.Error) as error:parser.exit(2,f'Library build failed: {error}\n')


if __name__=='__main__':main()
