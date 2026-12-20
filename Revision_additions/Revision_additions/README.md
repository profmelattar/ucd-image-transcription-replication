# Revision additions (IEEE Access resubmission)

Additions to the replication package for the revised manuscript "Transcribing UML Use Case Diagram Images with Multimodal LLMs: An Element-Level Evaluation". No file of the original package was changed.

- `heldout/` Held-out set H01-H15 (Sections III-I, IV-D): `images/` (flattened PNG as sent), `image_map.csv`, `ground_truth/corrected` (sheets used for the primary scores) and `ground_truth/as_submitted` (sheets before the three corrections described in Section III-I), `replies/` (batch requests, raw batch outputs and parsed replies of the 135 calls, run 4 Dec 2026), `scoring/` (scripts, outputs of the primary scoring and of the three sensitivity variants, summary tables).
- `rescore72/` All analyses repeated on the 72 diagrams not used in prompt development (Section IV-A), with the comparison tables.
- `xmi/` Transformation of transcriptions into UML 2.5.1 XMI and the round trip (Sections III-J, IV-E): `ucd_xmi.py`, XMI and Eclipse UML2 files for the ground truth and run 1 of each model, `results/gt_json` (structured ground truth), round-trip and constraint-check results.

Scoring of the held-out set: `python3 scoring/scripts/heldout_stats.py ground_truth/corrected replies primary 10000 "" noparen` (paths relative to `heldout/`; the scripts use the scorer of the original package).
- `prompt_variant/` Prompt v1.0+M (v1.0 plus a UML 2.5.1 metamodel excerpt; `diff_v1.0_vs_v1.0M.diff`), the 702 replies of the variant run of 20 Dec 2026 (`replies_variant_out.zip`), the comparison script and its outputs (Section III-E).
