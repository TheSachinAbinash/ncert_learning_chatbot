"""Compile reviewed canonical blocks to exact atomic spans and retrieval views."""

from .canonical_content import sha


def included_blocks(pack):
    selected={r['block_id'] for r in pack['structure_reviews']['records'] if r['state']=='included'}
    return {b['id']:b for b in pack['content']['blocks'] if b['id'] in selected}


def unit_records(pack,unit_key):
    blocks=included_blocks(pack);spans=[];views=[];records=[];figures=[]
    for block in sorted((b for b in blocks.values() if b['unit_key']==unit_key),key=lambda b:b['order']):
        linked=[blocks[e['block_id']] for e in block['links']]
        related_figures=[b for b in [block,*linked] if b['kind'] in {'figure','equation'} and b['asset']]
        block_figures=[{'id':b['id'],'role':b['kind'],'bbox':b['bbox'],'preview':b['asset']['path'],
                        'asset':b['asset'],'caption_ids':[e['block_id'] for e in b['links'] if e['relation']=='caption'],
                        'figure_number_ids':[e['block_id'] for e in b['links'] if e['relation']=='figure_number'],
                        'eligible_for_answer_index':False} for b in related_figures]
        figures.extend(block_figures)
        record={**{k:v for k,v in block.items() if k!='origin'},'span_ids':[]}
        def atom(value,key,bbox,ranges,cell=None):
            if value is None or value=='':return None
            span_id=sha([block['id'],block['revision_id'],key])
            spans.append({'id':span_id,'text':value,'raw_text':None,'revision':block['revision_id'],
                          'bbox':bbox if bbox is not None else block['bbox'],
                          'context':{'canonical_block_id':block['id'],'block_revision':block['revision_id'],
                                     'kind':block['kind'],'method':block['method'],'source_ranges':ranges,'cell':cell,
                                     'geometry_precision':'cell' if cell is not None and bbox is not None else
                                        'parent_table' if cell is not None and block['bbox'] is not None else
                                        'block' if bbox is not None else 'unavailable'},
                          'figures':block_figures,'eligible_for_answer_index':False})
            record['span_ids'].append(span_id);return span_id
        if block['kind']=='table':
            table=block['table'];ids={};table_cells=sorted(table['cells'],key=lambda c:(c['row'],c['column']))
            for cell in table_cells:
                ids[cell['row'],cell['column']]=atom(cell['text'],[cell['row'],cell['column']],cell['bbox'],cell['source_ranges'],
                                                       {k:cell[k] for k in ['row','column','row_span','column_span','state','covered_by']})
            body_rows=[r for r in range(table['rows']) if r not in table['header_rows']]
            for row in body_rows or [None]:
                # Keep column headers and row headers as individual exact spans.
                # Merged owners remain linked; covered/missing slots never invent text.
                cells=[c for c in table_cells if row is None or c['row'] in table['header_rows'] or c['row']==row or c['row']<=row<c['row']+(c['row_span'] or 0)]
                components=[{'span_id':ids[c['row'],c['column']],'row':c['row'],'column':c['column'],
                             'state':c['state'],'row_span':c['row_span'],'column_span':c['column_span'],'covered_by':c['covered_by'],
                             'bbox':c['bbox'] if c['bbox'] is not None else block['bbox'],
                             'geometry_precision':'cell' if c['bbox'] is not None else 'parent_table' if block['bbox'] is not None else 'unavailable',
                             'role':'header' if c['row'] in table['header_rows'] or c['column'] in table['header_columns'] else 'value'}
                            for c in cells]
                searchable='\n'.join(c['text'] for c in cells if c['text'])
                if searchable:views.append({'id':sha([block['id'],block['revision_id'],'row',row]),'text':searchable,
                                           'block_id':block['id'],'row':row,'components':components})
        else:
            span_id=atom(block['text'],'text',block['bbox'],block['source_ranges'])
            if span_id:views.append({'id':sha([block['id'],block['revision_id'],'text']),'text':block['text'],
                                    'block_id':block['id'],'row':None,'components':[{'span_id':span_id,'role':'text'}]})
        records.append(record)
    return spans,views,records,list({f['id']:f for f in figures}.values())
