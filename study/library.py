"""Read-only SQLite lookup of reviewed transcriptions, never generated answers."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from .excerpts import source_windows

APPLICATION_ID=0x4E435354
MAX_LIBRARY_BYTES=32*1024*1024


class LibraryError(ValueError):
    pass


def require(ok,message):
    if not ok:raise LibraryError(message)


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def read_json(path,limit=8*1024*1024):
    path=Path(path)
    require(path.stat().st_size<=limit,"JSON input exceeds its byte limit.")
    def pairs(items):
        result={}
        for key,value in items:
            require(key not in result,"Duplicate JSON field.");result[key]=value
        return result
    return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=pairs)


class Library:
    def __init__(self,path):
        self.path=Path(path).resolve()
        require(self.path.is_file() and 0<self.path.stat().st_size<=MAX_LIBRARY_BYTES,"Missing or oversized study library.")
        with self.connection() as connection:
            require(connection.execute('PRAGMA application_id').fetchone()[0]==APPLICATION_ID
                    and connection.execute('PRAGMA user_version').fetchone()[0]==2,"Unsupported study library; rebuild legacy libraries from version-2 reviewed packs with explicit source visibility.")
            require(connection.execute('PRAGMA quick_check').fetchone()[0]=='ok',"Study library integrity check failed.")
            meta={r['key']:json.loads(r['value']) for r in connection.execute('SELECT * FROM metadata')}
            require(set(meta)=={'descriptor','catalog','library_id'},"Invalid library metadata.")
            require(meta['library_id']=='sha256:'+digest({'descriptor':meta['descriptor'],'catalog':meta['catalog']}),"Library metadata checksum differs.")
            self.id=meta['library_id'];self.descriptor=meta['descriptor'];self.catalog=meta['catalog']

    @contextmanager
    def connection(self):
        connection=sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)
        connection.row_factory=sqlite3.Row
        connection.execute('PRAGMA query_only=ON')
        connection.execute('PRAGMA trusted_schema=OFF')
        try:yield connection
        finally:connection.close()

    def contents(self):
        return {'library_id':self.id,**self.descriptor,'books':self.catalog['books'],'chapters':self.catalog['chapters'],
                'units':self.catalog['units'],'eligible_for_answer_index':False,'answer_policy':'not_approved_for_answers'}

    def _span(self,connection,span_id):
        row=connection.execute('SELECT data,sha256 FROM spans WHERE id=?',(span_id,)).fetchone()
        require(row is not None,"Unknown source span.")
        data=json.loads(row['data']);require(digest(data)==row['sha256'] and data['id']==span_id,"Source span checksum differs.")
        return data,row['sha256']

    def read_span(self,span_id):
        with self.connection() as connection:
            span,checksum=self._span(connection,span_id)
            return {**span,'span_sha256':checksum,'library_id':self.id,'eligible_for_answer_index':False}

    def read_unit(self,unit_key):
        with self.connection() as connection:
            row=connection.execute('SELECT data,sha256 FROM units WHERE id=?',(unit_key,)).fetchone()
            require(row is not None,"Source unit is not installed.")
            data=json.loads(row['data']);require(digest(data)==row['sha256'] and data['unit_key']==unit_key,"Source unit checksum differs.")
            return {**data,'library_id':self.id,'eligible_for_answer_index':False}

    def asset(self,path):
        require(isinstance(path,str) and re.fullmatch(r'[0-9a-f]{32}/(?:unit-\d{3}(?:-image-\d{2})?|render-\d{3})\.jpg',path),"Unsafe source asset path.")
        with self.connection() as connection:
            row=connection.execute('SELECT data,sha256 FROM assets WHERE path=?',(path,)).fetchone()
            require(row is not None,"Source preview is not installed.")
            require(hashlib.sha256(row['data']).hexdigest()==row['sha256'],"Source preview checksum differs.")
            return row['data']

    def resolve_citation(self,citation):
        require(isinstance(citation,dict) and set(citation)=={'library_id','pack_content_id','span_id','span_sha256','start','end'},"Invalid citation fields.")
        require(citation['library_id']==self.id and citation['pack_content_id']==self.descriptor['pack_content_id'],"Citation belongs to another library or pack edition.")
        span=self.read_span(citation['span_id']);require(span['span_sha256']==citation['span_sha256'],"Citation transcription changed.")
        start,end=citation['start'],citation['end']
        require(type(start) is int and type(end) is int and 0<=start<end<=len(span['text']),"Invalid citation offsets.")
        return {'quote':span['text'][start:end],'source':span['source'],'source_preview':span['source_preview'],
                'figures':span['figures'],'bbox':span['bbox'],'eligible_for_answer_index':False}

    def search(self,query,*,mode='terms',book_id=None,chapter_id=None,subject=None,class_level=None,edition=None,limit=5):
        require(isinstance(query,str) and 0<len(query.strip())<=200,"Use a query of 1–200 characters.")
        require(mode in {'terms','literal'} and type(limit) is int and 1<=limit<=20,"Invalid lookup mode or result limit.")
        require(not chapter_id or book_id,"A chapter filter requires its book ID.")
        query=query.strip();books=self.catalog['books']
        for value in (book_id,chapter_id,subject,edition):require(value is None or isinstance(value,str),"Invalid scope filter.")
        require(class_level is None or type(class_level) is int,"Invalid class filter.")
        selected={b['id'] for b in books if all(v is None or b[k]==v for k,v in
                    [('id',book_id),('subject',subject),('class_level',class_level),('edition',edition)])}
        keys=[u['unit_key'] for u in self.catalog['units'] if u['book_id'] in selected and (chapter_id is None or u['chapter_id']==chapter_id)]
        base={'schema_version':2,'kind':'study_source_lookup','library_id':self.id,'mode':mode,'eligible_for_answer_index':False,'answer_policy':'not_approved_for_answers'}
        if not keys:return {**base,'status':'scope_not_installed','results':[]}
        # FTS tokenizers fold case and discard punctuation. Require literal lookup for notation.
        require(mode!='terms' or all(c.isalnum() or c.isspace() for c in query),"Use literal mode for formulas, punctuation, or scientific notation.")
        tokens=query.split();require(mode!='terms' or 1<=len(tokens)<=12,"Use at most 12 lookup terms.")
        where='s.unit_key IN ('+','.join('?' for _ in keys)+')'
        with self.connection() as connection:
            if mode=='literal':
                rows=connection.execute('SELECT s.id FROM spans s WHERE '+where+' AND instr(s.text,?)>0 ORDER BY s.id LIMIT ?',[*keys,query,limit]).fetchall()
            else:
                match=' AND '.join('"'+t.replace('"','""')+'"' for t in tokens)
                rows=connection.execute('SELECT s.id FROM span_search JOIN spans s ON s.rowid=span_search.rowid WHERE '+where+' AND span_search MATCH ? ORDER BY bm25(span_search),s.id LIMIT ?',[*keys,match,limit]).fetchall()
            results=[]
            for row in rows:
                span,checksum=self._span(connection,row['id']);text=span['text']
                require(connection.execute('SELECT text FROM spans WHERE id=?',(row['id'],)).fetchone()[0]==text,"Lookup index text differs from its source span.")
                excerpts=[]
                for start,end in source_windows(text,query,mode):
                    citation={'library_id':self.id,'pack_content_id':self.descriptor['pack_content_id'],'span_id':span['id'],
                              'span_sha256':checksum,'start':start,'end':end}
                    excerpts.append({'quote':text[start:end],'citation':citation})
                require(bool(excerpts),'Lookup match has no source excerpt.')
                results.append({**excerpts[0],'excerpts':excerpts,'source':span['source'],
                                'source_preview':span['source_preview'],'figures':span['figures'],
                                'label':'Reviewed source transcription; authority unverified','eligible_for_answer_index':False})
        return {**base,'status':'source_matches' if results else 'no_matches','results':results,
                'scope_note':'Only reviewed included transcriptions in the selected installed scope were searched; no corpus-wide absence claim.'}
