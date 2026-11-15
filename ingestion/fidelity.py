"""Freeze chapter diagnostics and score pinned observations without granting approval.

This consumes local, explicitly supplied evidence; it never runs an engine, fetches
a source, or establishes a reviewer's identity. See docs/CHAPTER_FIDELITY.md.
"""
import argparse
from collections import Counter
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

from .canonical_content import validate_table
from .unit_review import canonical, normalized, require, sha

MAX_JSON = 8 * 1024 * 1024
KINDS = {'text', 'equation', 'table', 'figure', 'multipage'}
SUBJECTS = {'Physics', 'Chemistry', 'Biology'}
SPLITS = {'development', 'held_out'}


def fields(value, names):
    require(isinstance(value, dict) and set(value) == set(names.split()), 'Invalid fidelity record fields: ' + names)


def text(value, limit=500, *, empty=False):
    require(isinstance(value, str) and len(value) <= limit and (empty or bool(value.strip())), 'Invalid bounded fidelity text.')


def checksum(value):
    require(isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value), 'Invalid evidence SHA-256.')


def count(value, low=0, high=800):
    require(type(value) is int and low <= value <= high, 'Invalid fidelity count.')


def number(value, low=0, high=1e12):
    require(type(value) in (int, float) and math.isfinite(value) and low <= value <= high, 'Invalid fidelity measurement.')


def items(value, maximum, minimum=0):
    require(isinstance(value, list) and minimum <= len(value) <= maximum, 'Invalid bounded fidelity list.')


def digest_file(root, relative, expected, maximum):
    """Resolve below an explicit root; reject symlink escapes and hash bounded bytes."""
    text(relative, 1000); checksum(expected)
    relative = Path(relative)
    require(not relative.is_absolute() and '..' not in relative.parts, 'Evidence path must be relative to the input root.')
    path = (root / relative).resolve()
    require(path.is_relative_to(root) and path.is_file() and 0 < path.stat().st_size <= maximum,
            'Evidence is absent, outside its input root, empty or over budget.')
    value = hashlib.sha256(); size = 0
    with path.open('rb') as stream:
        while data := stream.read(1024 * 1024):
            size += len(data); require(size <= maximum, 'Evidence grew past its byte budget.')
            value.update(data)
    require(value.hexdigest() == expected, 'Evidence checksum differs: ' + str(relative))


def payload(value, kind):
    """One representation per content type; no flattening tables into text scores."""
    if kind in {'text', 'equation', 'multipage'}:
        fields(value, 'text critical_tokens page_order')
        text(value['text'], 4000, empty=True)
        items(value['critical_tokens'], 64)
        require(len(set(value['critical_tokens'])) == len(value['critical_tokens']), 'Duplicate critical token.')
        for token in value['critical_tokens']:
            text(token, 100)
            require(token in value['text'], 'Critical token is absent from its reference text.')
        items(value['page_order'], 16)
        for page in value['page_order']: count(page, 1)
        require(len(set(value['page_order'])) == len(value['page_order']), 'Duplicate context page.')
        require((len(value['page_order']) >= 2) == (kind == 'multipage'), 'Multi-page context needs explicit physical page order.')
    elif kind == 'table':
        validate_table(value)
        require(value['rows'] > 0 and value['columns'] > 0 and value['header_rows'] is not None
                and value['header_columns'] is not None and all(c['state'] != 'unresolved' for c in value['cells']),
                'Fidelity tables need explicit topology, headers and cell states.')
    else:
        fields(value, 'bbox labels caption caption_linked')
        require(normalized(value['bbox']) is not None, 'Figure needs a source box.')
        items(value['labels'], 100)
        for label in value['labels']: text(label, 200)
        require(value['caption'] is None or isinstance(value['caption'], str), 'Invalid figure caption.')
        if value['caption'] is not None: text(value['caption'], 1000)
        require(type(value['caption_linked']) is bool and (not value['caption_linked'] or value['caption'] is not None),
                'Caption link needs a caption.')


def validate_manifest(manifest):
    fields(manifest, 'schema_version kind name sources chapters cases thresholds eligible_for_answer_index')
    require(type(manifest['schema_version']) is int and manifest['schema_version'] == 1
            and manifest['kind'] == 'chapter_fidelity_manifest' and manifest['eligible_for_answer_index'] is False,
            'Unsupported or falsely eligible fidelity manifest.')
    text(manifest['name']); items(manifest['sources'], 64, 1); items(manifest['chapters'], 64, 1); items(manifest['cases'], 500, 1)
    require(len(canonical(manifest).encode()) <= MAX_JSON, 'Fidelity manifest exceeds 8 MiB.')
    sources = {}; chapters = {}; seen = set(); groups = {}; images = {}
    for source in manifest['sources']:
        fields(source, 'id path sha256 format subject class edition publisher identity_status identity_evidence synthetic')
        text(source['id'], 200); text(source['path'], 1000); checksum(source['sha256'])
        require(source['id'] not in sources and source['format'] in {'pdf', 'image', 'pptx'}
                and source['subject'] in SUBJECTS and type(source['synthetic']) is bool, 'Invalid/duplicate fidelity source.')
        require(source['class'] is None or type(source['class']) is int and 1 <= source['class'] <= 12, 'Invalid source class.')
        text(source['edition'], empty=True); text(source['publisher'], empty=True)
        require(source['identity_status'] in {'provisional', 'confirmed'}, 'Invalid source identity review.')
        items(source['identity_evidence'], 20)
        for evidence in source['identity_evidence']:
            fields(evidence, 'page_number note'); count(evidence['page_number'], 1); text(evidence['note'], 1000)
        if source['identity_status'] == 'confirmed':
            require(source['class'] is not None and source['edition'].strip() and source['publisher'].strip()
                    and source['identity_evidence'], 'Confirmed identity needs class, edition, publisher and source-page evidence.')
        sources[source['id']] = source
    for chapter in manifest['chapters']:
        fields(chapter, 'id source_id title first_page last_page complete_chapter split leakage_group boundary_evidence')
        text(chapter['id'], 200); text(chapter['title']); text(chapter['leakage_group'], 200); text(chapter['boundary_evidence'], 1000)
        require(chapter['id'] not in chapters and chapter['source_id'] in sources and chapter['split'] in SPLITS
                and type(chapter['complete_chapter']) is bool, 'Invalid/duplicate chapter or split.')
        count(chapter['first_page'], 1); count(chapter['last_page'], chapter['first_page'])
        source = sources[chapter['source_id']]
        for group in [('document', source['sha256']), ('group', chapter['leakage_group'])]:
            require(group not in groups or groups[group] == chapter['split'], 'Related document/chapter leaks across splits.')
            groups[group] = chapter['split']
        chapters[chapter['id']] = chapter
    require({c['source_id'] for c in chapters.values()} == set(sources), 'Manifest contains unused sources.')
    for case in manifest['cases']:
        fields(case, 'id chapter_id kind regions reference expected ambiguous prior_use')
        text(case['id'], 200)
        require(case['id'] not in seen and case['chapter_id'] in chapters and case['kind'] in KINDS, 'Invalid/duplicate fidelity case.')
        seen.add(case['id']); chapter = chapters[case['chapter_id']]
        require(case['prior_use'] in {'new', 'development', 'recovery'}
                and (chapter['split'] != 'held_out' or case['prior_use'] == 'new'),
                'Previously used development/recovery cases cannot become held-out evidence.')
        items(case['regions'], 16, 1); pages = []
        for region in case['regions']:
            fields(region, 'page_number bbox path sha256'); count(region['page_number'], chapter['first_page'], chapter['last_page'])
            require(normalized(region['bbox']) is not None, 'Fidelity region needs a source rectangle.')
            text(region['path'], 1000); checksum(region['sha256']); pages.append(region['page_number'])
            require(region['sha256'] not in images or images[region['sha256']] == chapter['split'], 'Duplicate input leaks across splits.')
            images[region['sha256']] = chapter['split']
        payload(case['expected'], case['kind'])
        if case['kind'] == 'multipage':
            require(case['expected']['page_order'] == pages, 'Context reference and physical regions differ.')
        else: require(len(pages) == 1, 'Use a multipage case for cross-page content.')
        fields(case['reference'], 'status author reviewer knowledgeable source_compared provenance')
        ref = case['reference']; require(ref['status'] in {'provisional', 'independent'}, 'Invalid reference status.')
        for field in ['author', 'reviewer', 'provenance']: text(ref[field], 1000, empty=field == 'reviewer')
        require(type(ref['knowledgeable']) is bool and type(ref['source_compared']) is bool, 'Invalid reference attestation.')
        if ref['status'] == 'independent':
            require(ref['reviewer'].strip() and ref['reviewer'].strip().casefold() != ref['author'].strip().casefold()
                    and ref['knowledgeable'] and ref['source_compared'], 'Independent reference needs a distinct knowledgeable source reviewer.')
        items(case['ambiguous'], 32)
        for ambiguity in case['ambiguous']: text(ambiguity, 500)
    require({c['chapter_id'] for c in manifest['cases']} == set(chapters), 'Every chapter needs evaluation cases.')
    fields(manifest['thresholds'], 'minimum_exact_fraction maximum_character_error_rate maximum_critical_count_errors figure_minimum_iou')
    for key in ['minimum_exact_fraction', 'maximum_character_error_rate', 'figure_minimum_iou']:
        number(manifest['thresholds'][key], 0, 1)
    count(manifest['thresholds']['maximum_critical_count_errors'], 0, 10000)
    return sources, chapters


def freeze(manifest, root):
    validate_manifest(manifest); root = Path(root).resolve()
    for source in manifest['sources']: digest_file(root, source['path'], source['sha256'], 64 * 1024 * 1024)
    for case in manifest['cases']:
        for region in case['regions']: digest_file(root, region['path'], region['sha256'], 8 * 1024 * 1024)
    return {'schema_version': 1, 'kind': 'frozen_chapter_fidelity', 'manifest': copy.deepcopy(manifest),
            'manifest_sha256': sha(manifest), 'eligible_for_answer_index': False}


def validate_frozen(frozen):
    fields(frozen, 'schema_version kind manifest manifest_sha256 eligible_for_answer_index')
    require(type(frozen['schema_version']) is int and frozen['schema_version'] == 1 and frozen['kind'] == 'frozen_chapter_fidelity'
            and frozen['eligible_for_answer_index'] is False and frozen['manifest_sha256'] == sha(frozen['manifest']), 'Frozen manifest was changed.')
    return validate_manifest(frozen['manifest'])


def chapter_coverage(frozen, reports):
    """Account for an entire declared chapter using separate R4 coverage exports.

    Coverage exports are integrity-bound report inputs, not authenticated review
    certificates. The R4 store/pack validator remains the authority for its data.
    """
    sources, chapters = validate_frozen(frozen); items(reports, 50, 1)
    documents = {}; outcomes = {}; seen_jobs = set()
    for report in reports:
        require(type(report.get('schema_version')) is int and report['schema_version'] == 1 and report.get('kind') == 'document_coverage'
                and report.get('eligible_for_answer_index') is False, 'Use version-1 R4 coverage exports.')
        document = report['document_id']; source = report['source']['id']; count(report['source_units'], 1)
        require(source in sources and document == 'sha256:' + sources[source]['sha256'], 'Coverage source fingerprint differs from the frozen source.')
        require(report['job_id'] not in seen_jobs, 'Duplicate coverage job.')
        seen_jobs.add(report['job_id'])
        require(source not in documents or documents[source] == report['source_units'], 'Coverage physical page counts disagree.')
        documents[source] = report['source_units']; items(report['pages'], 800, 1)
        require([p['number'] for p in report['pages']] == list(range(1, report['source_units'] + 1)), 'Coverage must account for every physical source page in order.')
        for page in report['pages']:
            count(page['number'], 1); require(type(page['selected']) is bool, 'Invalid coverage selection.')
            require(page['processing'] in {'unselected', 'pending', 'running', 'failed', 'succeeded'}
                    and page['review'] in {'not_selected', 'unreviewed', 'reviewed', 'excluded'}, 'Invalid coverage page state.')
            if not page['selected']:
                require(page['processing'] == 'unselected' and page['review'] == 'not_selected'
                        and page['checkpoint_sha256'] is None, 'Unselected coverage cannot claim completion or review.')
                continue
            require(page['processing'] != 'unselected' and page['review'] != 'not_selected', 'Selected coverage has unselected state.')
            if page['processing'] == 'succeeded': checksum(page['checkpoint_sha256'])
            else: require(page['checkpoint_sha256'] is None and page['review'] != 'reviewed', 'Incomplete page cannot claim a reviewed checkpoint.')
            if page['review'] in {'reviewed', 'excluded'}:
                text(page['review_reason'], 2000); text(page['review_pack_content_id'], 200)
            key = (source, page['number'])
            require(key not in outcomes or outcomes[key] == page, 'Conflicting chapter-page coverage; choose one current extraction/review export.')
            outcomes[key] = page
    rows = []
    for chapter in chapters.values():
        source = chapter['source_id']
        require(source not in documents or chapter['last_page'] <= documents[source], 'Chapter extends beyond physical source pages.')
        pages = []
        for n in range(chapter['first_page'], chapter['last_page'] + 1):
            page = outcomes.get((source, n))
            pages.append({'number': n, 'processing': page['processing'] if page else 'missing',
                          'review': page['review'] if page else 'unreviewed',
                          'exclusion_reason': page['review_reason'] if page and page['review'] == 'excluded' else None})
        rows.append({'chapter_id': chapter['id'], 'subject': sources[source]['subject'], 'pages': pages,
                     'processing_complete': all(p['processing'] == 'succeeded' for p in pages),
                     'source_review_accounted': all(p['review'] in {'reviewed', 'excluded'} for p in pages),
                     'complete_chapter_declared': chapter['complete_chapter'],
                     'excluded_pages': [p['number'] for p in pages if p['review'] == 'excluded']})
    return {'schema_version': 1, 'kind': 'chapter_coverage_assessment', 'manifest_sha256': frozen['manifest_sha256'],
            'coverage_sha256': [sha(r) for r in reports], 'chapters': rows,
            'missing_subjects': sorted(SUBJECTS - {sources[c['source_id']]['subject'] for c in chapters.values()}),
            'r5_accepted': False, 'eligible_for_answer_index': False,
            'limitations': ['R4 exports must come from the validated store/reviewed packs; hashes do not authenticate their author.',
                           'Source review and extraction do not establish canonical fidelity, lookup/citation/figure round trips, publisher authority or scientific accuracy.']}


def edit_counts(expected, observed):
    """Levenshtein edits over literal code points (stable tie order: substitute/delete/insert)."""
    previous = [(n, 0, n, 0) for n in range(len(observed) + 1)]
    for i, left in enumerate(expected, 1):
        row = [(i, i, 0, 0)]
        for j, right in enumerate(observed, 1):
            cost, delete, insert, substitute = previous[j - 1]
            same = left == right
            diagonal = (cost + (not same), delete, insert, substitute + (not same))
            cost, delete, insert, substitute = previous[j]
            deletion = (cost + 1, delete + 1, insert, substitute)
            cost, delete, insert, substitute = row[-1]
            insertion = (cost + 1, delete, insert + 1, substitute)
            row.append(min((diagonal, deletion, insertion), key=lambda v: v[0]))
        previous = row
    cost, delete, insert, substitute = previous[-1]
    return {'distance': cost, 'deletions': delete, 'insertions': insert, 'substitutions': substitute}


def score(expected, observed, kind, thresholds):
    if kind in {'text', 'equation', 'multipage'}:
        edits = edit_counts(expected['text'], observed['text'])
        words = edit_counts(expected['text'].split(), observed['text'].split())
        critical = sum(abs(expected['text'].count(t) - observed['text'].count(t)) for t in expected['critical_tokens'])
        return {'exact': expected['text'] == observed['text'] and expected['page_order'] == observed['page_order'],
                'characters': len(expected['text']), 'character_edits': edits,
                'character_error_rate': edits['distance'] / max(1, len(expected['text'])),
                'word_error_rate': words['distance'] / max(1, len(expected['text'].split())),
                'critical_token_count_errors': critical, 'page_order_exact': expected['page_order'] == observed['page_order'],
                'blank_invention': not expected['text'] and bool(observed['text'])}
    if kind == 'table':
        keys = ['row', 'column', 'row_span', 'column_span', 'state', 'text', 'covered_by']
        def cells(table): return {(c['row'], c['column']): {k: c[k] for k in keys} for c in table['cells']}
        gold, actual = cells(expected), cells(observed)
        values = sum(k in actual and (v['state'], v['text']) == (actual[k]['state'], actual[k]['text']) for k, v in gold.items())
        topology = all(expected[k] == observed[k] for k in ['rows', 'columns', 'header_rows', 'header_columns'])
        return {'exact': topology and gold == actual, 'expected_slots': len(gold), 'matching_values': values,
                'matching_relationships': sum(k in actual and v == actual[k] for k, v in gold.items()),
                'extra_slots': len(actual.keys() - gold.keys()), 'shape_and_headers_exact': topology}
    a, b = expected['bbox'], observed['bbox']
    intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    area = lambda box: (box[2] - box[0]) * (box[3] - box[1])
    iou = intersection / (area(a) + area(b) - intersection)
    labels = Counter(expected['labels']); actual = Counter(observed['labels'])
    caption = (expected['caption'], expected['caption_linked']) == (observed['caption'], observed['caption_linked'])
    return {'exact': iou >= thresholds['figure_minimum_iou'] and labels == actual and caption,
            'region_iou': iou, 'missing_labels': list((labels - actual).elements()),
            'extra_labels': list((actual - labels).elements()), 'caption_and_link_exact': caption}


def evaluate(frozen, run):
    sources, chapters = validate_frozen(frozen); manifest = frozen['manifest']
    fields(run, 'schema_version kind manifest_sha256 engine runtime configuration_sha256 model_sha256 observations eligible_for_answer_index')
    require(type(run['schema_version']) is int and run['schema_version'] == 1 and run['kind'] == 'chapter_fidelity_run'
            and run['eligible_for_answer_index'] is False and run['manifest_sha256'] == frozen['manifest_sha256'], 'Run does not bind this frozen manifest.')
    for key in ['engine', 'runtime']: text(run[key], 1000)
    checksum(run['configuration_sha256'])
    if run['model_sha256'] is not None: checksum(run['model_sha256'])
    items(run['observations'], 500); cases = {c['id']: c for c in manifest['cases']}; observations = {}
    for observation in run['observations']:
        fields(observation, 'case_id input_sha256 status output error resources correction')
        key = observation['case_id']
        require(key in cases and key not in observations, 'Unknown or duplicate run case.')
        case = cases[key]
        require(observation['input_sha256'] == [r['sha256'] for r in case['regions']], 'Run used different input regions.')
        require(observation['status'] in {'completed', 'failed', 'abstained'}, 'Invalid observation state.')
        text(observation['error'], 1000, empty=True)
        if observation['status'] == 'completed':
            require(not observation['error'], 'Completed observation cannot hide an error.')
            payload(observation['output'], case['kind'])
        else:
            require(observation['output'] is None and observation['error'].strip(), 'Failed/abstained observation needs a reason and no scored output.')
        fields(observation['resources'], 'boundary latency_seconds peak_memory_bytes temporary_bytes retained_bytes method')
        resources = observation['resources']
        require(resources['boundary'] in {'cold', 'warm', 'unknown'}, 'Invalid cold/warm boundary.')
        text(resources['method'], 1000)
        for k in ['latency_seconds', 'peak_memory_bytes', 'temporary_bytes', 'retained_bytes']:
            if resources[k] is not None: number(resources[k])
        if observation['correction'] is not None:
            correction = observation['correction']; fields(correction, 'reviewer minutes edits pages method')
            text(correction['reviewer']); text(correction['method'], 1000); number(correction['minutes'], 0, 100000)
            count(correction['edits'], 0, 1000000); items(correction['pages'], 16, 1)
            require(len(set(correction['pages'])) == len(correction['pages']) and set(correction['pages']) <= {r['page_number'] for r in case['regions']},
                    'Correction effort must name distinct observed physical pages.')
        observations[key] = observation
    edit_work = sum(len(cases[key]['expected']['text']) * len(o['output']['text'])
                    for key, o in observations.items() if o['status'] == 'completed'
                    and cases[key]['kind'] in {'text', 'equation', 'multipage'})
    require(edit_work <= 16_000_000, 'Text edit-distance work exceeds this diagnostic budget; use smaller frozen batches.')
    results = []; effort = {}; totals = Counter()
    for case in manifest['cases']:
        chapter = chapters[case['chapter_id']]; source = sources[chapter['source_id']]; observation = observations.get(case['id'])
        status = observation['status'] if observation else 'missing'
        metrics = score(case['expected'], observation['output'], case['kind'], manifest['thresholds']) if status == 'completed' else None
        qualified = (chapter['split'] == 'held_out' and case['reference']['status'] == 'independent' and not case['ambiguous']
                     and not source['synthetic'] and source['class'] == 12 and source['identity_status'] == 'confirmed')
        results.append({'id': case['id'], 'chapter_id': chapter['id'], 'subject': source['subject'], 'format': source['format'], 'kind': case['kind'],
                        'split': chapter['split'], 'status': status, 'reference_qualified': qualified, 'metrics': metrics,
                        'resources': observation['resources'] if observation else None})
        totals[status] += 1
        if observation and observation['correction'] is not None:
            c = observation['correction']; group = (source['sha256'], run['engine'])
            effort.setdefault(group, {'minutes': 0, 'edits': 0, 'pages': set()})
            effort[group]['minutes'] += c['minutes']; effort[group]['edits'] += c['edits']; effort[group]['pages'].update(c['pages'])
    groups = []
    for group in sorted({(r['subject'], r['format'], r['kind'], r['split']) for r in results}):
        rows = [r for r in results if (r['subject'], r['format'], r['kind'], r['split']) == group]
        completed = [r['metrics'] for r in rows if r['metrics'] is not None]
        char_count = sum(m.get('characters', 0) for m in completed)
        char_edits = sum(m.get('character_edits', {}).get('distance', 0) for m in completed)
        critical = sum(m.get('critical_token_count_errors', 0) for m in completed)
        exact = sum(m['exact'] for m in completed)
        passed = (len(completed) == len(rows) and exact / len(rows) >= manifest['thresholds']['minimum_exact_fraction']
                  and char_edits / max(1, char_count) <= manifest['thresholds']['maximum_character_error_rate']
                  and critical <= manifest['thresholds']['maximum_critical_count_errors'])
        groups.append({'subject': group[0], 'format': group[1], 'kind': group[2], 'split': group[3], 'cases': len(rows), 'completed': len(completed),
                       'failed_abstained_missing': len(rows) - len(completed), 'exact': exact,
                       'scored_characters': char_count, 'character_error_rate_completed_only': char_edits / max(1, char_count) if char_count else None,
                       'critical_token_count_errors': critical, 'thresholds_met': passed,
                       'held_out_reference_gate': all(r['reference_qualified'] for r in rows)})
    minutes = sum(e['minutes'] for e in effort.values()); pages = sum(len(e['pages']) for e in effort.values())
    resource_groups = []
    for boundary, method in sorted({(o['resources']['boundary'], o['resources']['method']) for o in observations.values()}):
        samples = [o['resources'] for o in observations.values() if (o['resources']['boundary'], o['resources']['method']) == (boundary, method)]
        measured = [s['latency_seconds'] for s in samples if s['latency_seconds'] is not None]
        resource_groups.append({'boundary': boundary, 'method': method, 'cases': len(samples), 'latency_samples': len(measured),
                                'latency_median_seconds': statistics.median(measured) if measured else None,
                                'latency_max_seconds': max(measured) if measured else None,
                                **{key: {'measured_cases': sum(s[key] is not None for s in samples),
                                         'maximum': max((s[key] for s in samples if s[key] is not None), default=None)}
                                   for key in ['peak_memory_bytes', 'temporary_bytes', 'retained_bytes']}})
    return {'schema_version': 1, 'kind': 'chapter_fidelity_report', 'manifest_sha256': frozen['manifest_sha256'],
            'run_sha256': sha(run), 'engine': run['engine'], 'totals': dict(totals), 'groups': groups, 'cases': results,
            'resource_groups': resource_groups,
            'effort': {'minutes': minutes, 'edits': sum(e['edits'] for e in effort.values()), 'distinct_document_pages': pages,
                       'minutes_per_observed_page': minutes / pages if pages else None,
                       'corpus_estimate': None},
            'r5_accepted': False, 'eligible_for_answer_index': False,
            'limitations': ['Reference independence and source identity are supplied attestations, not authenticated by this tool.',
                           'Region hashes bind identical bytes; source-to-region transforms require the R2/R3 provenance audit.',
                           'Cases sample fidelity; full chapter processing/review/lookup coverage needs separate R4 and pack evidence.',
                           'Edit insertions/deletions and token counts are diagnostics, not adjudicated scientific inventions/omissions.',
                           'No confidence interval or corpus extrapolation is justified by this report alone.']}


def load(path):
    require(path.stat().st_size <= MAX_JSON, 'Fidelity JSON exceeds 8 MiB.')
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__); sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('freeze'); p.add_argument('manifest', type=Path); p.add_argument('--input-root', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('evaluate'); p.add_argument('frozen', type=Path); p.add_argument('run', type=Path); p.add_argument('--out', type=Path, required=True)
    p = sub.add_parser('coverage'); p.add_argument('frozen', type=Path); p.add_argument('reports', type=Path, nargs='+'); p.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'freeze': result = freeze(load(args.manifest), args.input_root)
        elif args.command == 'coverage': result = chapter_coverage(load(args.frozen), [load(p) for p in args.reports])
        else: result = evaluate(load(args.frozen), load(args.run))
        with args.out.open('x', encoding='utf-8') as stream: stream.write(canonical(result))
        print(json.dumps({'output': str(args.out), 'manifest_sha256': result['manifest_sha256'], 'eligible_for_answer_index': False}))
    except (ValueError, OSError, KeyError, TypeError) as error: parser.exit(2, f'Fidelity diagnostic failed: {error}\n')


if __name__ == '__main__': main()
