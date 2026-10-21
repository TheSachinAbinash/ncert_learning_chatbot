**Source Studio correction workflow — 21 October 2026.** This phase adds source-bound text corrections to the existing six-page review workspace. It reuses the retained previews and measured results; no new Drive access, PDF staging, model download, or cloud processing was needed. All original extraction records stay unchanged.

The raw-text view is followed by a working transcription, reviewer identity, review note, source-comparison checks, and revision history. The existing muted-green visual direction continues across the new controls and narrow-screen styles. The original page and selected crop remain available for comparison. This interface is implemented but has not yet passed visual or interactive browser acceptance.

| State | Meaning | Required action |
|---|---|---|
| Unreviewed | No saved revision | Inspect the source and choose a decision |
| Needs correction | A known extraction problem | Save a reviewer name and reason |
| Awaiting text review | Saved working transcription | Compare it against the source before verifying |
| Text verified | Reviewer asserts the transcription is faithful to this region | Provide a reviewer and explicitly check both comparison statements |
| Excluded | Region deliberately withheld | Save a reviewer name and exclusion reason |

Any state can be followed by another saved revision. An edit clears the verification checks, and saving a correction creates a new pending revision. Earlier decisions remain in history. Unsaved drafts survive switching page, method, region, or document in the open tab; they are not part of a correction export. A discard action returns to the last saved revision or the original extraction. Failed or empty extraction candidates cannot be marked text verified through this workflow.

**What verification does and does not establish.** A text decision covers a specific extraction candidate, not the whole page, table topology, a diagram's scientific meaning, source authority, syllabus relevance, or entitlement to use it in an answer. Every revision and region record is explicitly ineligible for answer indexing. No source passage was marked verified during development: synthetic fixtures exercise the review operations, and the real samples remain unreviewed. The supplied Class 11/older supplementary material remains a stress-test corpus rather than an official Class 12 content pack.

Records carry the Drive source ID, source-document SHA-256, physical PDF page, region ID, original-text SHA-256, and a fingerprint of crop geometry, extraction method, and reviewability. A change to raw text or crop invalidates prior overlays. Corrections never replace native text or OCR output. Geometry still describes source crops; this phase makes no new claim about OCR word-position accuracy.

**Persistence and portability.** Saved decisions use browser-local storage scoped to the workspace's source fingerprints. Export produces a bounded JSON file; import validates every record before merging. A matching history can be extended, an older prefix cannot roll back newer decisions, and conflicting histories are rejected atomically. Unknown/stale targets, false answer-eligibility flags, impossible timestamps, missing checks/reasons, duplicate region records, and excessive sizes/history fail explicitly. The Python validator also rejects duplicate JSON fields. If local storage is unavailable or incompatible, the previous stored copy stays untouched while new decisions remain in memory for export. Multiple-tab editing and authenticated reviewer accounts are not implemented; use one review tab per workspace.

Review names and timestamps are local assertions, not signatures. The format is not a security boundary proving that a human checked the source. A future content-pack builder must validate against its own immutable extraction records and apply separate source-authority and scientific-structure policies; it must not trust a browser badge.

**Validation.** All 36 Python tests and 8 Node tests pass; JavaScript syntax and Git whitespace checks also pass. Python checks cover extraction identity, case and symbol preservation, immutable raw reports, stale text/crop rejection, verification gates, false approvals, malformed/oversized files, duplicate fields, timestamp ordering, and revision limits. Node's built-in tests exercise source separation, immutable updates, verification invalidation, atomic import failure, conflicting histories, and non-destructive merges. A JavaScript export is validated by Python with triple-bond Unicode preserved. Packaging tests check inert embedded data, source-scoped targets, local script assets, and required UI elements. The read-only CLI was also exercised against the real workspace with an empty review export; it reported zero reviewed regions and no answer eligibility. These are contract checks, not browser interaction tests.

The rebuilt workspace retains roughly 2.54 MB of output, including the earlier samples. No original PDFs or intermediate crop files were reintroduced. Private generated reports and temporary files remain ignored by Git. The implementation and documentation are saved in local checkpoints; nothing is pushed.

**Manual acceptance still required.** Browser automation previously rejected local-file navigation; that restriction was not worked around. Before accepting the UI, exercise it in the user's browser:

1. Select a Chemistry cell and compare the highlighted crop, raw extraction, and working transcription. Check narrow-screen overflow and readable notation.
2. Correct a transcription, save it, switch documents, and return. Confirm the raw extraction is unchanged and the revision is present.
3. Verify text after checking both statements. Edit one character and confirm both checks clear; save and confirm the latest state is pending while history retains the earlier decision.
4. Exclude a region with a reason. Export, reload, and import into the same workspace. Confirm saved decisions survive; unsaved drafts are explicitly excluded from export.
5. Import an altered fingerprint or conflicting history. Confirm rejection leaves existing records unchanged. Check keyboard navigation, focus visibility, status announcements, and storage failure messaging.

The next engineering phase should define structured table/figure records and a larger held-out fidelity set, using the visible Chemistry failures to test scientific notation and cell relationships. Add image and PPT/PPTX fixtures before claiming those inputs work. Portable OCR selection and device feasibility remain outstanding; the Windows recognizer is still an experimental adapter.
