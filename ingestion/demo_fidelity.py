"""Exercise frozen fidelity/coverage reports with an original two-page source.

Expected values are authored development controls, never held-out references.
No OCR/model accuracy or real curriculum chapter is demonstrated here.
"""
import argparse
import copy
import hashlib
from pathlib import Path
import time

from .demo_canonical import fixture
from .documents import DocumentStore
from .fidelity import freeze, evaluate, chapter_coverage
from .library_builder import build
from .unit_review import canonical, require, sha
from study.library import Library


def run(root):
    root = Path(root).resolve(); root.mkdir(parents=True, exist_ok=False)
    source_pack, content, reviews, assets, pack, catalog = fixture(root / 'canonical')
    source = root / 'canonical/original.pdf'
    store = DocumentStore(root / 'builder.sqlite3', stage_root=root / 'staging')
    job = store.create(source); status = store.run(job)
    require(status['state'] == 'awaiting_review', 'Authored document extraction failed.')
    coverage = store.coverage(job)
    regions = store.regions(job, [{'id': sha({'page': n}), 'unit_number': n, 'bbox': [0, 0, 1, 1]} for n in [1, 2]])
    for region in regions: (root / f"page-{region['unit_number']}.png").write_bytes(region['png'])
    (root / 'region-provenance.json').write_text(canonical([{k: v for k, v in r.items() if k != 'png'} for r in regions]), encoding='utf-8')
    blocks = content['blocks']
    paragraph = next(b for b in blocks if b['text'] == 'Resistance relates voltage and current.')
    equation = next(b for b in blocks if b['kind'] == 'equation')
    table = next(b for b in blocks if b['kind'] == 'table')
    figure = next(b for b in blocks if b['kind'] == 'figure')
    worked = next(b for b in blocks if b['kind'] == 'worked_example')
    caption = next(b for b in blocks if b['id'] == next(l['block_id'] for l in figure['links'] if l['relation'] == 'caption'))
    expected_figure = {'bbox': figure['bbox'], 'labels': [], 'caption': caption['text'], 'caption_linked': True}
    expected = [('text', {'text': paragraph['text'], 'critical_tokens': [], 'page_order': []}),
                ('equation', {'text': equation['text'], 'critical_tokens': ['V', 'I', 'R'], 'page_order': []}),
                ('table', copy.deepcopy(table['table'])), ('figure', expected_figure),
                ('multipage', {'text': paragraph['text'] + '\n' + worked['text'], 'critical_tokens': [], 'page_order': [1, 2]})]
    manifest = {'schema_version': 1, 'kind': 'chapter_fidelity_manifest', 'name': 'Original canonical roundtrip control',
                'sources': [{'id': status['source']['id'], 'path': 'canonical/original.pdf',
                             'sha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'format': 'pdf', 'subject': 'Physics',
                             'class': None, 'edition': 'authored-fixture-1', 'publisher': 'Project fixture author',
                             'identity_status': 'provisional', 'identity_evidence': [], 'synthetic': True}],
                'chapters': [{'id': 'original', 'source_id': status['source']['id'], 'title': 'Authored two-page fixture',
                              'first_page': 1, 'last_page': 2, 'complete_chapter': False, 'split': 'development',
                              'leakage_group': 'canonical-authored-control', 'boundary_evidence': 'Both authored pages; no NCERT chapter claim.'}],
                'cases': [], 'thresholds': {'minimum_exact_fraction': 1, 'maximum_character_error_rate': 0,
                                          'maximum_critical_count_errors': 0, 'figure_minimum_iou': .9},
                'eligible_for_answer_index': False}
    for kind, value in expected:
        manifest['cases'].append({'id': kind, 'chapter_id': 'original', 'kind': kind,
            'regions': [{'page_number': n, 'bbox': [0, 0, 1, 1], 'path': f'page-{n}.png',
                         'sha256': regions[n - 1]['preparation']['input_png_sha256']} for n in ([1, 2] if kind == 'multipage' else [1])],
            'reference': {'status': 'provisional', 'author': 'AUTOMATED ORIGINAL AUTHOR', 'reviewer': '',
                          'knowledgeable': False, 'source_compared': False, 'provenance': 'Original authored R3 fixture values; not independent references.'},
            'expected': value, 'ambiguous': [], 'prior_use': 'development'})
    frozen = freeze(manifest, root)
    for name, value in [('manifest.json', manifest), ('frozen.json', frozen), ('coverage.json', coverage)]:
        (root / name).write_text(canonical(value), encoding='utf-8')
    # Compilation and observations happen after freezing the diagnostic inputs.
    build(pack, catalog, root / 'library.sqlite3'); library = Library(root / 'library.sqlite3')
    observations = []
    for index, case in enumerate(manifest['cases']):
        tick = time.perf_counter(); kind = case['kind']
        if kind in {'text', 'equation'}:
            block = library.read_block((paragraph if kind == 'text' else equation)['id'])
            output = {'text': block['text'], 'critical_tokens': [], 'page_order': []}
        elif kind == 'table': output = library.read_block(table['id'])['table']
        elif kind == 'figure':
            block = library.read_block(figure['id']); linked = next(b['block'] for b in block['linked_blocks'] if b['relation'] == 'caption')
            require(hashlib.sha256(library.asset(block['asset']['path'])).hexdigest() == block['asset']['sha256'], 'Original figure bytes changed.')
            output = {'bbox': block['bbox'], 'labels': [], 'caption': linked['text'], 'caption_linked': True}
        else:
            output = {'text': library.read_block(paragraph['id'])['text'] + '\n' + library.read_block(worked['id'])['text'],
                      'critical_tokens': [], 'page_order': [1, 2]}
        observations.append({'case_id': case['id'], 'input_sha256': [r['sha256'] for r in case['regions']], 'status': 'completed',
            'output': output, 'error': '', 'resources': {'boundary': 'unknown', 'latency_seconds': time.perf_counter() - tick,
            'peak_memory_bytes': None, 'temporary_bytes': None, 'retained_bytes': None,
            'method': 'Python perf_counter around library read/crop integrity; filesystem cache uncontrolled; no device/runtime measurement.'},
            'correction': None})
    result = {'schema_version': 1, 'kind': 'chapter_fidelity_run', 'manifest_sha256': frozen['manifest_sha256'],
              'engine': 'canonical-library-roundtrip', 'runtime': 'Python reference library; no inference.',
              'configuration_sha256': sha({'pack': pack['content_id'], 'library': library.id}), 'model_sha256': None,
              'observations': observations, 'eligible_for_answer_index': False}
    report = evaluate(frozen, result); assessment = chapter_coverage(frozen, [coverage])
    lookup = library.search('Iron Resistance', book_id='original-canonical', chapter_id='original')
    require(lookup['results'], 'Scoped table lookup returned no evidence.')
    for row in lookup['results']:
        for excerpt in row['excerpts']:
            require(library.resolve_citation(excerpt['citation'])['quote'] == excerpt['quote'], 'Exact citation roundtrip failed.')
    for name, value in [('run.json', result), ('report.json', report), ('chapter-coverage.json', assessment), ('lookup.json', lookup)]:
        (root / name).write_text(canonical(value), encoding='utf-8')
    store.release_source(job)
    summary = {'authored_control_only': True, 'fidelity_cases': report['totals'], 'citation_roundtrip': True,
               'figure_crop_and_caption_roundtrip': True, 'builder_source_cache_released': store.storage()['staged_source_bytes'] == 0,
               'r5_accepted': False, 'eligible_for_answer_index': False}
    (root / 'verification.json').write_text(canonical(summary), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('root', type=Path); args = parser.parse_args()
    print(canonical(run(args.root)))


if __name__ == '__main__': main()
