# Review contract version 2

R1b introduces explicit source visibility and a hidden-slide inclusion decision. This is a persisted contract change, not source authority or answer approval. The shared changed-field schema is `contracts/review-v2.schema.json`; Python reads it through `ingestion/review_contract.py`, Node reads the same JSON, and workspace generation emits its browser copy as `review-contract.js`. Structural fields accompany semantic membership, source-hash, and review-policy checks.

## Versions and compatibility

- Common review bundles, scope decisions, review sessions, pack source material, and source packs now use schema 2. Text-correction overlays remain schema 1 because their shape did not change. Job stores and raw extraction snapshots retain their existing versions.
- Compiled study libraries now use SQLite `user_version=2`. This runtime rejects schema-1 libraries with a rebuild message, rather than treating absent visibility as visible. Original files are never rewritten by opening them.
- Legacy packs/material/scope sessions require a new projection and scope review. There is no automatic migration that invents a hidden-source choice. Preserve old artifacts and their original runtime for historical reproduction; old citations are not silently rebound to rebuilt packs.
- Existing job snapshots can be exported and projected into a new workspace without approving their content. A slide missing a boolean `hidden` field becomes `unknown`; re-extract it to establish visibility, or explicitly exclude the unit. Do not infer visibility from the preview or filename.
- The old vision-table parent defect is corrected on new projection. A legacy pack containing the inconsistent projected graph is rejected, not repaired in place. Text overlays have their own source-bound identity checks; current scope decisions must reference the new unit identity. Source changes still invalidate affected reviews.
- Extraction code fingerprints change as documented by the job runner. Old jobs cannot be processed under different pinned code merely by editing their signature. Use a new extraction job or the matching historical runtime. Snapshot export does not rerun extraction.
- Browser job reviews use a `.v2:` storage namespace. Legacy browser histories remain untouched in their old namespace; incompatible imports are rejected explicitly.

## Source policy

`source_visibility` is `visible`, `hidden`, `unknown`, or `not_applicable`. The first three classify PPTX slides; PDF/image units use `not_applicable`. Visibility comes from the immutable extraction checkpoint and is preserved when a render is attached.

Every version-2 scope record has a boolean `include_hidden_source`. It defaults to false. A hidden slide needs true in its included scope decision, plus the existing source/text/structure checks, before a reviewed pack can include it. The review editor provides a dedicated checkbox. Exclusions require false; a true flag on a visible/non-slide/unknown unit is rejected. An unknown slide cannot become ready until visibility is established. Excluding it with a reason remains possible.

Pack entries retain visibility and `hidden_source_included`. The compiled library carries both into unit/span source metadata, search results, and resolved citations, with physical slide numbers preserved. Draft packs may retain unresolved extraction for review; only reviewed packs enter lookup. Hidden content withheld by an explicit unit exclusion cannot enter that compiled index. All source authority and answer eligibility remain unapproved.

The compiled student library retains only previews and selected figure assets referenced by included entries. Excluded hidden-slide previews remain in builder audit/source material and are not installed as otherwise accessible library assets.

## Validation evidence

Original synthetic fixtures verify default withholding, explicit hidden inclusion, unknown/malformed legacy fields, render-independent visibility, hidden exclusion from search, physical numbering, pack/library/citation metadata, schema-1 rejection without mutation, and equivalent browser/Python export. Mock fixture previews are not actual LibreOffice or visual-acceptance evidence. At this checkpoint 130 Python tests and 22 Node tests pass. Premium UI/interaction acceptance and Android measurements remain pending.
