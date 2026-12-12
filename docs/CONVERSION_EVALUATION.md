# Evaluation protocol

The original datasets/evaluation manifest and its labels are preserved. Its 20 images are regression cases. The two manifests in datasets/phase12_2 were frozen before the new pipeline ran. The script checks both digests. Development has 48 drawings. The final 16 are a single held-back pass with shared shape families and no independent ground truth. Scripts use identical declared settings for both versions. No failed input is discarded. The rate denominator is the full split. Elapsed time includes diagnostics. Peak RSS samples run every 20 ms and do not isolate native allocations.

The independent audit reconstructs decoded segments per source region with 1e-8 mm numeric buffer and explicit void interiors. Source fidelity metrics are mask and boundary measurements. Modeled satin and tatami coverage are independent of path safety. Unsupported cases have no invented measurements. For exact results see PHASE12_2_AUDIT.md and the verification archive.
