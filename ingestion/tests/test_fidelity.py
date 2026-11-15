"""Authored diagnostic controls; these never claim NCERT or independent review."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from ingestion import fidelity as f
from ingestion.canonical_content import table_candidate
from ingestion.inspect_pdf import InspectionError


def example(root):
    # Deliberately authored bytes: no parser/source-fidelity claim.
    source = b'Original diagnostic source, not a textbook.'
    region = b'Original diagnostic region bytes.'
    (root / 'source.bin').write_bytes(source); (root / 'region.bin').write_bytes(region)
    source_hash = hashlib.sha256(source).hexdigest(); region_hash = hashlib.sha256(region).hexdigest()
    manifest = {'schema_version': 1, 'kind': 'chapter_fidelity_manifest', 'name': 'Authored scorer control',
        'sources': [{'id': 'original', 'path': 'source.bin', 'sha256': source_hash, 'format': 'pdf',
                     'subject': 'Physics', 'class': None, 'edition': '', 'publisher': '', 'identity_status': 'provisional',
                     'identity_evidence': [], 'synthetic': True}],
        'chapters': [{'id': 'control', 'source_id': 'original', 'title': 'Original control', 'first_page': 1,
                      'last_page': 2, 'complete_chapter': False, 'split': 'development', 'leakage_group': 'original-control',
                      'boundary_evidence': 'Authored two-page control; not a curriculum chapter.'}],
        'cases': [], 'thresholds': {'minimum_exact_fraction': 1, 'maximum_character_error_rate': 0,
                                  'maximum_critical_count_errors': 0, 'figure_minimum_iou': .9},
        'eligible_for_answer_index': False}
    references = {'status': 'provisional', 'author': 'AUTOMATED FIXTURE', 'reviewer': '', 'knowledgeable': False,
                  'source_compared': False, 'provenance': 'Authored scorer controls; no independent reference.'}
    for kind, expected in [
        ('text', {'text': 'A 🧪 test.', 'critical_tokens': [], 'page_order': []}),
        ('equation', {'text': 'I = 2 mA; H₂O', 'critical_tokens': ['mA', '₂'], 'page_order': []}),
        ('table', table_candidate([[{'text': 'Name'}, {'text': 'Value'}], [{'text': 'Own'}, {'text': '2'}]])),
        ('figure', {'bbox': [.1, .1, .9, .9], 'labels': ['A', 'B'], 'caption': 'Original figure.', 'caption_linked': True}),
        ('multipage', {'text': 'One page continues here.', 'critical_tokens': [], 'page_order': [1, 2]})]:
        if kind == 'table':
            expected['header_rows'] = [0]; expected['header_columns'] = [0]
            for cell in expected['cells']:
                cell.update(state='value', row_span=1, column_span=1)
        regions = [{'page_number': p, 'bbox': [0, 0, 1, 1], 'path': 'region.bin', 'sha256': region_hash}
                   for p in ([1, 2] if kind == 'multipage' else [1])]
        manifest['cases'].append({'id': kind, 'chapter_id': 'control', 'kind': kind, 'regions': regions,
                                  'reference': copy.deepcopy(references), 'expected': expected, 'ambiguous': [], 'prior_use': 'new'})
    return manifest


def run_for(frozen):
    return {'schema_version': 1, 'kind': 'chapter_fidelity_run', 'manifest_sha256': frozen['manifest_sha256'],
            'engine': 'authored-control', 'runtime': 'No inference; scorer test only.',
            'configuration_sha256': 'a' * 64, 'model_sha256': None, 'eligible_for_answer_index': False,
            'observations': [{'case_id': c['id'], 'input_sha256': [r['sha256'] for r in c['regions']],
                              'status': 'completed', 'output': copy.deepcopy(c['expected']), 'error': '',
                              'resources': {'boundary': 'unknown', 'latency_seconds': None, 'peak_memory_bytes': None,
                                            'temporary_bytes': None, 'retained_bytes': None, 'method': 'Not measured.'},
                              'correction': None} for c in frozen['manifest']['cases']]}


class FidelityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name); self.manifest = example(self.root)
        self.frozen = f.freeze(self.manifest, self.root); self.run = run_for(self.frozen)

    def seal(self):
        self.frozen = f.freeze(self.manifest, self.root); self.run = run_for(self.frozen)

    def test_perfect_controls_keep_types_splits_and_no_acceptance(self):
        report = f.evaluate(self.frozen, self.run)
        self.assertEqual(report['totals'], {'completed': 5})
        self.assertEqual(len(report['groups']), 5)
        self.assertTrue(all(g['thresholds_met'] for g in report['groups']))
        self.assertFalse(any(g['held_out_reference_gate'] for g in report['groups']))
        self.assertFalse(report['r5_accepted']); self.assertFalse(report['eligible_for_answer_index'])
        self.assertIsNone(report['effort']['corpus_estimate'])

    def test_literal_unicode_critical_symbols_and_edit_directions(self):
        observed = self.run['observations'][1]['output']
        observed.update(text='I = 2 MA; H2O', critical_tokens=[])
        report = f.evaluate(self.frozen, self.run); metric = report['cases'][1]['metrics']
        self.assertEqual(metric['critical_token_count_errors'], 2)
        self.assertEqual(metric['character_edits']['substitutions'], 2)
        self.assertEqual(f.edit_counts('🧪x', '🧪')['deletions'], 1)
        self.assertEqual(f.edit_counts('🧪', '🧪x')['insertions'], 1)
        self.assertEqual(f.edit_counts('a b', 'a  b')['insertions'], 1)

    def test_blank_inventions_and_multipage_order_fail(self):
        self.manifest['cases'][0]['expected']['text'] = ''; self.seal()
        self.run['observations'][0]['output']['text'] = 'Invented!'
        self.run['observations'][4]['output']['page_order'] = [2, 1]
        report = f.evaluate(self.frozen, self.run)
        self.assertTrue(report['cases'][0]['metrics']['blank_invention'])
        self.assertFalse(report['cases'][4]['metrics']['page_order_exact'])
        self.assertFalse(report['groups'][-1]['thresholds_met'])

    def test_table_values_can_match_while_headers_relationships_fail(self):
        table = self.run['observations'][2]['output']; table['header_rows'] = []
        report = f.evaluate(self.frozen, self.run); metric = report['cases'][2]['metrics']
        self.assertEqual(metric['matching_values'], 4)
        self.assertFalse(metric['shape_and_headers_exact']); self.assertFalse(metric['exact'])
        # Coordinates, not serialization order, identify table cells.
        table['header_rows'] = [0]; table['cells'].reverse()
        self.assertTrue(f.evaluate(self.frozen, self.run)['cases'][2]['metrics']['exact'])

    def test_figure_missing_and_invented_labels_caption_links_and_geometry(self):
        figure = self.run['observations'][3]['output']
        figure.update(labels=['A', 'C'], caption_linked=False, bbox=[0, 0, .2, .2])
        metric = f.evaluate(self.frozen, self.run)['cases'][3]['metrics']
        self.assertEqual(metric['missing_labels'], ['B']); self.assertEqual(metric['extra_labels'], ['C'])
        self.assertFalse(metric['caption_and_link_exact']); self.assertFalse(metric['exact'])

    def test_missing_failed_and_abstained_are_not_dropped(self):
        self.run['observations'].pop()
        for observation, state in zip(self.run['observations'], ['failed', 'abstained']):
            observation.update(status=state, output=None, error='Controlled unavailable route.')
        report = f.evaluate(self.frozen, self.run)
        self.assertEqual(report['totals'], {'failed': 1, 'abstained': 1, 'completed': 2, 'missing': 1})
        self.assertEqual(sum(g['failed_abstained_missing'] for g in report['groups']), 3)
        self.assertTrue(all(r['metrics'] is None for r in report['cases'] if r['status'] != 'completed'))

    def test_correction_effort_counts_each_physical_page_once(self):
        for observation in self.run['observations']:
            observation['correction'] = {'reviewer': 'AUTOMATED CONTROL', 'minutes': 2, 'edits': 1,
                                         'pages': [1, 2] if observation['case_id'] == 'multipage' else [1],
                                         'method': 'Authored measurement control; no human work timed.'}
        effort = f.evaluate(self.frozen, self.run)['effort']
        self.assertEqual(effort['distinct_document_pages'], 2); self.assertEqual(effort['minutes'], 10)
        self.assertEqual(effort['minutes_per_observed_page'], 5)
        self.assertIsNone(effort['corpus_estimate'])

    def coverage(self):
        return {'schema_version': 1, 'kind': 'document_coverage', 'job_id': 'fixture-job',
                'source': {'id': 'original'}, 'document_id': 'sha256:' + self.manifest['sources'][0]['sha256'],
                'source_units': 3, 'eligible_for_answer_index': False,
                'pages': [{'number': n, 'selected': n < 3, 'processing': 'succeeded' if n < 3 else 'unselected',
                           'review': 'reviewed' if n < 3 else 'not_selected', 'review_reason': 'Automated control only.' if n < 3 else None,
                           'review_pack_content_id': 'authored-pack' if n < 3 else None,
                           'checkpoint_sha256': 'a' * 64 if n < 3 else None} for n in range(1, 4)]}

    def test_chapter_coverage_does_not_require_unrelated_book_pages_or_grant_acceptance(self):
        report = f.chapter_coverage(self.frozen, [self.coverage()]); chapter = report['chapters'][0]
        self.assertTrue(chapter['processing_complete']); self.assertTrue(chapter['source_review_accounted'])
        self.assertEqual(len(chapter['pages']), 2); self.assertFalse(report['r5_accepted'])
        self.assertEqual(report['missing_subjects'], ['Biology', 'Chemistry'])

    def test_chapter_coverage_exclusions_missing_pages_failures_and_conflicts(self):
        coverage = self.coverage(); coverage['pages'][1].update(selected=False, processing='unselected', review='not_selected', checkpoint_sha256=None)
        chapter = f.chapter_coverage(self.frozen, [coverage])['chapters'][0]
        self.assertFalse(chapter['processing_complete']); self.assertEqual(chapter['pages'][1]['processing'], 'missing')
        coverage = self.coverage(); coverage['pages'][1]['review'] = 'excluded'
        chapter = f.chapter_coverage(self.frozen, [coverage])['chapters'][0]
        self.assertTrue(chapter['source_review_accounted']); self.assertEqual(chapter['excluded_pages'], [2])
        self.assertTrue(chapter['pages'][1]['exclusion_reason'])
        coverage['pages'][1].update(processing='failed', checkpoint_sha256=None, review='unreviewed')
        self.assertFalse(f.chapter_coverage(self.frozen, [coverage])['chapters'][0]['processing_complete'])
        other = self.coverage(); other['job_id'] = 'other'
        with self.assertRaisesRegex(InspectionError, 'Conflicting'): f.chapter_coverage(self.frozen, [coverage, other])

    def test_coverage_rejects_stale_fingerprints_missing_pages_and_false_review(self):
        for change in ['fingerprint', 'pages', 'review']:
            coverage = self.coverage()
            if change == 'fingerprint': coverage['document_id'] = 'sha256:' + 'b' * 64
            if change == 'pages': coverage['pages'].pop()
            if change == 'review': coverage['pages'][0].update(processing='failed', checkpoint_sha256=None)
            with self.subTest(change=change), self.assertRaises(InspectionError): f.chapter_coverage(self.frozen, [coverage])

    def test_resource_summaries_preserve_unknown_values_and_cold_warm_boundaries(self):
        first = self.run['observations'][0]['resources']; first.update(boundary='cold', latency_seconds=3, peak_memory_bytes=100)
        second = self.run['observations'][1]['resources']; second.update(boundary='warm', latency_seconds=1)
        report = f.evaluate(self.frozen, self.run); groups = {r['boundary']: r for r in report['resource_groups']}
        self.assertEqual(groups['cold']['latency_median_seconds'], 3)
        self.assertEqual(groups['warm']['peak_memory_bytes']['measured_cases'], 0)
        self.assertIsNone(groups['warm']['peak_memory_bytes']['maximum'])
        self.assertEqual(groups['unknown']['latency_samples'], 0)

    def test_stale_manifest_run_and_region_hashes_are_rejected(self):
        for mutate in [lambda: self.frozen['manifest'].update(name='changed'),
                       lambda: self.run.update(manifest_sha256='b' * 64),
                       lambda: self.run['observations'][0].update(input_sha256=['b' * 64]),
                       lambda: self.run['observations'].append(copy.deepcopy(self.run['observations'][0]))]:
            with self.subTest(mutation=mutate):
                self.seal(); mutate()
                with self.assertRaises(InspectionError): f.evaluate(self.frozen, self.run)

    def test_split_leakage_same_document_group_or_identical_region_is_rejected(self):
        chapter = copy.deepcopy(self.manifest['chapters'][0]); chapter.update(id='second', split='held_out')
        self.manifest['chapters'].append(chapter)
        case = copy.deepcopy(self.manifest['cases'][0]); case.update(id='second', chapter_id='second')
        self.manifest['cases'].append(case)
        for variant in ['document', 'group', 'image']:
            with self.subTest(variant=variant):
                candidate = copy.deepcopy(self.manifest)
                if variant != 'document':
                    source = copy.deepcopy(candidate['sources'][0]); source.update(id='another', sha256='b' * 64)
                    candidate['sources'].append(source); candidate['chapters'][1]['source_id'] = 'another'
                if variant == 'image': candidate['chapters'][1]['leakage_group'] = 'another'
                with self.assertRaisesRegex(InspectionError, 'leaks'): f.validate_manifest(candidate)

    def test_reused_cases_cannot_enter_heldout_and_self_review_is_rejected(self):
        self.manifest['chapters'][0]['split'] = 'held_out'
        self.manifest['cases'][0]['prior_use'] = 'recovery'
        with self.assertRaisesRegex(InspectionError, 'Previously used'): f.validate_manifest(self.manifest)
        self.manifest['cases'][0]['prior_use'] = 'new'
        ref = self.manifest['cases'][0]['reference']; ref.update(status='independent', reviewer='automated fixture', knowledgeable=True, source_compared=True)
        with self.assertRaisesRegex(InspectionError, 'distinct knowledgeable'): f.validate_manifest(self.manifest)

    def test_unconfirmed_source_identity_ambiguity_and_synthetic_gates(self):
        self.manifest['chapters'][0]['split'] = 'held_out'
        for case in self.manifest['cases']:
            case['reference'].update(status='independent', reviewer='Distinct fixture identity', knowledgeable=True, source_compared=True)
        self.seal(); report = f.evaluate(self.frozen, self.run)
        self.assertFalse(any(r['reference_qualified'] for r in report['cases']))
        self.manifest['sources'][0].update(synthetic=False, identity_status='confirmed', **{'class': 12}, edition='Fixture', publisher='Fixture',
                                           identity_evidence=[{'page_number': 1, 'note': 'Policy test only.'}])
        self.manifest['cases'][0]['ambiguous'] = ['Unresolved glyph.']; self.seal()
        report = f.evaluate(self.frozen, self.run)
        self.assertFalse(report['cases'][0]['reference_qualified'])
        self.assertTrue(report['cases'][1]['reference_qualified'])
        self.assertFalse(report['r5_accepted'])  # Attestation alone cannot grant acceptance.

    def test_hash_verification_path_escape_and_symlink_escape(self):
        (self.root / 'region.bin').write_bytes(b'changed')
        with self.assertRaisesRegex(InspectionError, 'checksum'): f.freeze(self.manifest, self.root)
        self.manifest['cases'][0]['regions'][0]['path'] = '../outside.bin'
        with self.assertRaisesRegex(InspectionError, 'relative'): f.freeze(self.manifest, self.root)
        outside = self.root.parent / (self.root.name + '-outside')
        outside.write_bytes(b'outside'); self.addCleanup(outside.unlink)
        try: (self.root / 'link.bin').symlink_to(outside)
        except OSError: return  # Windows may lack symlink privilege; lexical traversal is still tested.
        self.manifest['cases'][0]['regions'][0]['path'] = 'link.bin'
        with self.assertRaisesRegex(InspectionError, 'outside'): f.freeze(self.manifest, self.root)

    def test_measurements_and_edit_work_have_explicit_budgets(self):
        self.run['observations'][0]['resources']['latency_seconds'] = float('nan')
        with self.assertRaisesRegex(InspectionError, 'measurement'): f.evaluate(self.frozen, self.run)
        self.seal()
        for case, observation in zip(self.manifest['cases'], self.run['observations']):
            if case['kind'] in {'text', 'equation', 'multipage'}:
                case['expected']['text'] = 'x' * 4000; case['expected']['critical_tokens'] = []
        self.seal()
        with self.assertRaisesRegex(InspectionError, 'work exceeds'): f.evaluate(self.frozen, self.run)

    def test_cli_freeze_evaluate_and_non_overwrite(self):
        manifest = self.root / 'manifest.json'; manifest.write_text(json.dumps(self.manifest), encoding='utf-8')
        frozen = self.root / 'frozen.json'; run = self.root / 'run.json'; report = self.root / 'report.json'
        run.write_text(json.dumps(self.run), encoding='utf-8')
        command = [sys.executable, '-m', 'ingestion.fidelity']
        result = subprocess.run(command + ['freeze', str(manifest), '--input-root', str(self.root), '--out', str(frozen)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(command + ['evaluate', str(frozen), str(run), '--out', str(report)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = report.read_bytes()
        result = subprocess.run(command + ['evaluate', str(frozen), str(run), '--out', str(report)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0); self.assertEqual(report.read_bytes(), before)


if __name__ == '__main__': unittest.main()
