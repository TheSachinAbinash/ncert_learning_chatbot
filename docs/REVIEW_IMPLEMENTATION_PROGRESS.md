# Review implementation progress — 23 October 2026

Execution follows [the review handoff](REVIEW_IMPLEMENTATION_HANDOFF.md). Product/UI scope and source-authority gates remain as recorded there.

## R1a: parent membership

The vision-table loop now keeps returned cell keys separate from the enclosing unit key. Both Python projection/review validation and JavaScript readiness validation enforce unique unit/target identities, reciprocal parent membership, and table links belonging to the same unit. Tests exercise multiple tables, a later crop, multiple units/jobs, and invalid imported graph references. Targeted validation passed: 30 Python tests and 7 Node tests. Integration-suite results will be recorded after the rest of R1.

Historical phase-eight artifacts are preserved. A saved pack whose projected bundle contains the old invalid parent fields fails source-bundle reconstruction under the corrected projector; it is not silently repaired or approved. Reproject saved checkpoints into a new artifact and validate review compatibility explicitly. Source hashes/native checkpoints remain unchanged; vision job fingerprints include the changed projector, so processing old jobs still requires their pinned code or a fresh extraction job. R1b schema/migration work remains pending at this checkpoint.

## R6: early device preparation

The owner reports a physical Android phone with approximately 8 GB RAM and USB connection available. Exact model/SoC, Android version, and storage headroom remain unverified; “latest Android” is not a pinned OS version. Environment preflight checks PATH and explicitly declared directories only. Missing toolchain/physical-device measurements remain open gates and do not block R1 corrections. No device, SDK, model download, or native feasibility pass is claimed.

The fresh PATH/environment preflight found Node, CMake, Ollama, and SQLite FTS5; Rust, Cargo, Java, and ADB were not on PATH, and SDK/NDK/JAVA_HOME directories were not declared. This does not prove those tools are absent from all disks.

## R1b: explicit source visibility

Version-2 review/pack contracts preserve visible/hidden/unknown slide classification through source review, compiled library, search, and resolved citations. Hidden-source inclusion is a separate explicit decision; missing legacy visibility remains unknown and cannot become ready. The minimum editor control is implemented without design/style work. See [the version-2 migration guide](REVIEW_CONTRACT_V2.md) for rebuild rules and preserved historical artifacts. The changed-field JSON schema is shared by Python, Node, and generated browser contract data. Tests verify default withholding, explicit inclusion, unknown values, exclusions, downstream metadata, legacy rejection, and browser/Python pack equality. Full checkpoint validation: 130 Python and 22 Node tests passed. R1c and the shared conformance/CI lane remain next.
