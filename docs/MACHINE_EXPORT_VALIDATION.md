# Digital machine validation · 12.7

## Publication gate

Native documents retain STAI 1.0.0 and the selected planner version. The application identifies itself as 0.10.0. Older winning strategies keep their original planner version. Verification reconstructs the plan and checks its canonical content. The generic profile rejects required trims. An exposed jump leaves thread attached. No rule converts a trim to a jump for eligibility.

The compiler checks source and machine movement limits, provenance, source and travel guards, thread order, hoop, record count and lattice placement. For the default benchmark the grid is 0.1 mm, point tolerance 0.070711 mm, centered hoop 100 by 100 mm, generic stitch bounds 0.1 to 12.1 mm, plus tighter per-path bounds. Individual hoop settings are retained in the evidence. Closed-route constraints remain enforced by the planner. A favorable grid diagnostic can still require cuts. A failed bounded search does not prove every route impossible.

## Independent checks

- evaluate122.assess reopens STAI and verifies it, recompiles and compares the binary, independently decodes it, checks projected geometry and saves actual previews and command traces. Rejections must lack an ordinary DST.
- scripts/decode127.py reconciles the stored byte stream with decoded.json, original artwork hash, thread order, command IDs and record counts, profile, positions and point error. It checks the 216 inputs across the fixed and four separate cohorts.
- scripts/counters127.py checks each decoded stitch against the authorized region with a numerical boundary guard of 0.00000001 mm and separately excludes positive-length interior contact with bounded voids. It counts attached travel separately. Total verified files 111. Total stitch records 33,478. Attached jump records 8,202. No detected protected-hole intrusion or unauthorized overflow. See strict_decode_audit.json and counter_integrity.json.
- The local parent rejects inconsistent machine status, unexpected artifacts and changes in child-reported digests before publication. Rejected jobs can retain valid native plans. The original independent decoder and validation thresholds remain active.

## Route-specific limitations

The 156 recorded trims include 58 thread changes and 98 same-color transfers. Of these, 148 are flagged exposed. Distance, exposure and separate source reasons overlap. The command-level transfer study includes layer ownership, thread state and direct, covered and visible alternatives. Five failed diagnostic grids still have cuts. Two formerly failing grid cases now have a feasible witness and remain trim-blocked. The original contour and hole protections take priority over export count.

Sewout contains 19 strict packets, including an analytic protected-hole SVG control. Each includes checksums, exact DST, native document, profile, thread order, source, instructions and a blank operator record. Confirm machine compatibility and all jump clearances, record fabric, stabilizer, thread, needle, dimensions, defects, photographs and operator decision. No experimental three-jump controls are in the packets. Physical approval is pending for all 19. No machine was available.

## Phase 12.8 extension

The local inspector creates a new version with no inherited machine artifact. Automatic perpendicular fill trials pass the existing guards, full replay and compiler. The six grid-first failures also require cuts. Ordinary DST cannot represent those detachments. scripts/decode128.py checks strict command mapping and independent decode for 248 evaluations. scripts/counters128.py checks continuous stitched and attached travel segments against guards and excluded voids. See artifact_integrity_report.json. Operator approval remains separate.
