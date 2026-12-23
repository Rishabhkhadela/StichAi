# StitchAI 13.2.2 · Release qualification

**Decision on 22 December 2026 — hold launch.** Local work continues from e35cdcf. No push, deployment, model change, independent unlock, customer approval, Windows verification, machine qualification or physical testing occurred. No profile was promoted. The safe deliverable is a supervised engineering build. The product workflow remains sketch, refine, approve, digitize and inspect. Upload remains an additional entry point.

## Historical development replay

16 of 18 available. Supported native 14/16. Strict default 9/16 or 9 of 18 fixed slots. Five more experimental designs for each machine profile. Both profiles cover the same 14 available designs when including the nine unchanged strict streams. Do not add the two profile totals or count experimental files toward 12 or 15 strict. Two exact private PNGs remain unavailable and have no result.

|Group|Designs|Strict|Brother J5 additions|SUMMIT J4 additions|
|---|---|---:|---:|---:|
|Supported|Panel, Rule, Rib, Disc, Peak, Capital, Counter, Bracket, Leaf|9|0|0|
|Supported with required cuts|Monogram, Ribbon, Blossom, Fish, Toran|0|5|5|
|Unsupported or review|Vine, Buta|0|0|0|
|Unavailable|Four-color, Version 6|—|—|—|

The final replay matched all 16 prior native documents and all 19 saved DST files byte for byte. All delivered files used the original no-underlay, zero-compensation settings. Studio retains strict trim rejection. Both the independent DST reader and pyembroidery 1.5.1 matched the commands. Each actual penetration segment was checked in the integer pixel frame. No detected invalid movements, protected-hole violations, source violations or hoop violations. Digital tests used a centered 100 × 100 mm field without added margin. Actual usable clearance is unknown.

|File group|Files|Stitches|Jumps|Color changes|END|Total records|
|---|---:|---:|---:|---:|---:|---:|
|Strict|9|1,755|348|0|9|2,112|
|Brother PR1050X J5 extras|5|1,751|643|9|5|2,408|
|Melco SUMMIT J4 extras|5|1,751|616|9|5|2,381|

Minimum decoded modeled fill coverage was 97.47% for strict Capital and 95.102% for experimental Toran. Rule is outline-only. The measure uses flat-ended 0.4 mm strips of decoded original stitches intersected with each source region. It cannot establish fabric coverage. Counter still requires 360.44 mm of needle-up travel. Toran has limited geometric margin. Inspect both closely. See the per-file reports, charts, raw records and movement diagrams alongside each sample.

## Fabric and route measurements

Two offline arms across the same 14 designs for each material. A evaluates foundation alone. B adds symmetric directional compensation and regenerates tops. These are engineering hypotheses. The preview menu only changes rendering. The separate millimeter control on the local digitizing form defaults to zero. No automatic fabric recipe has been enabled for users.

|Material|Tatami foundation|Inset mm|Allowance per side mm|A passed|B passed|B minimum coverage|B avg stitches/mm²|B longest stitch mm|
|---|---|---:|---:|---:|---:|---:|---:|---:|
|Woven cotton|Edge walk|0.50|0.100|8/14|4/14|98.75%|1.41|4.00|
|Woven polyester|Edge walk|0.40|0.075|8/14|4/14|98.75%|1.41|4.00|
|Denim|Sparse 2.0 mm|0.50|0.150|10/14|6/14|98.76%|1.49|6.00|
|Knit|Sparse 2.4 mm|0.60|0.200|9/14|5/14|98.77%|1.45|4.00|

- A passed 35/56. All 42 tatami regions in passing A plans reproduced the exact top path coordinates. The 12 rectangular satin regions used revalidated explicit rails and center walk. These regenerated satin paths differ from the originals. Running outlines have no width-expansion trial and remain in the denominator.
- B passed 19/56. Panel, Rib, Capital and Bracket passed on all four. Disc also passed denim and knit. Counter also passed denim. No experimental multicolor design cleared combined qualification. Ribbon collided with its neighbors. Fish and Toran remain limited by narrow or fragmented underlays and infeasible short rows. Keep these cases out of machine output.
- Retained fill trials compare every path against the original before adding layers. If an edge walk fails, the alternate guide must remain inside the permitted inset, retain topology and stay within 0.6 mm of its boundary. A failed sparse underlay can retry relative angles of 45°, 135° and 0° after 90°. The guide and layers undergo the original checks. Failures and their reasons are retained.
- Every passing trial met the 0.5 mm minimum within numerical tolerance. B maximum boundary displacements in table order were 0.10, 0.075, 0.15 and 0.20 mm. Pairwise intrusion, protected holes, source coverage, density, color order and paired tie commands are checked. Actual material registration is unmeasured. Native coverage uses each top footprint intersected with its original region. Density averages the per-design penetration count divided by source area. Compare different pass populations with care.
- Six Counter and Bracket trials improved. Needle-up travel fell from 1,042.09 to 970.87 mm, with 71.22 mm converted to covered stitched travel. Same-color jumps fell from 416 to 398. All 50 ordered cut path identities remained. The two routes each used 112 tie-in and 112 tie-off stitches. This is a change in travel mode with no net distance saving. Tie security needs physical inspection. The mean turn measure uses adjacent original stitch axes modulo 180° to avoid penalizing simple reversals.
- Both runs of all 112 tests matched apart from timing. The 54 native SVGs show navy tops, amber foundations, green sewn travel, pink ties and dashed gray jumps. The evidence CSV includes aggregate measures and the JSON adds region failures, displacement, overlaps, density, source hashes and reference-route data. Native trials are excluded from the machine totals.

## Geometry alternatives requiring approval

Vine at 28 and 42 mm remained unsupported. Its 0.25 mm counter at 28 mm was preserved. At 56 mm it produced a complete native plan. Strict rejected trims. J5 decoded 1,394 records with 53 cuts and 97.775% minimum modeled coverage. J4 detected a cut or change mismatch. The high cut count requires review.

Buta at 24 mm retained its detached 0.2927 mm square. The diagonal is about 0.414 mm, below a 0.5 mm stitch. Whole-design widths of 42, 49.2, 56 and 65.6 mm produced native plans, including the detail. None passed strict or either experimental check. The 42 mm strict run failed quantized containment. The larger strict runs required cuts. Grid, cut ambiguity or long travel blocked controller trials. The two additional widths map the 82-pixel width to 0.6 or 0.8 mm per pixel.

No source pixels were edited, merged away or reapproved. Use a separately approved size or ask the artist to enlarge the isolated detail and widen the vine junction in a new revision. No delivery DST was created from an unapproved size. See size-proposals.json and the Vine diagnostic.

## Separate supplementary challenge

The frozen seven new inputs covered practical applications. Three were custom path drawings and four derived from licensed Twemoji artwork. See datasets/release_candidates/RIGHTS.md. No customer ground truth. No tuning or second attempts. The existing independent cohort is still locked. Its attempted count is zero and conversion rates are unknown.

|Artwork|Native|Strict|J5 / J4|Finding|
|---|---|---|---|---|
|Crest logo|Review|Rejected|Ineligible|Short intervals|
|LOOM lettering|Unsupported|Rejected|Ineligible|Satin column unavailable|
|RK monogram|Supported|Rejected|Digital pass / pass|68 cuts, 98.199% minimum modeled coverage|
|Hibiscus floral|Blocked|Blocked|Ineligible|64 connected-region limit|
|Diamond border|Supported|Rejected|Blocked / blocked|Long travel leaves insufficient marker capacity|
|Fish patch|Blocked|Blocked|Ineligible|64 connected-region limit|
|Diya traditional motif|Blocked|Blocked|Ineligible|64 connected-region limit|

Native 2/7, strict 0/7 and experimental 1/7 for each profile. The four completed vectorizations reported IoU 1.0. RK required 1,259 J5 or 1,191 J4 records. Despite geometric validation, 68 cuts merit operator review. The supplementary evidence contains decoded movements and previews only. Resource failures count in every denominator. The existing private inputs and held-out cohort were neither accessed nor replaced.

## Verification and operations

- Python 3.12.16 on Linux, 621 passed in 233.46 s, three private-input skips and one Starlette TestClient deprecation warning. The first run used an invalid region ID fixture in a new test. It was corrected and the whole suite rerun. Node 24.24.0, 61 frontend tests passed, type check, lint and production build passed. Local Studio also built. A missing system Chromium executable was resolved with an isolated browser binary.
- Disposable hosted-stack browser workflow passed in 52 s with real PostgreSQL, Redis, worker, API and web processes. It checked upload, versions, preview, STAI and DST downloads, rejected trim downloads, cancellation, mobile layout, expired and foreign identities, a storage outage and successful retry. This does not verify a deployed identity provider, cloud bucket or GPU generation. Private staging remains disabled. See PRIVATE_STAGING_GUIDE.md for configuration, rollback and live gates.
- Clean Linux installation, approval and conversion, previews, downloaded file verification, 448 decoded movements, restart and two shutdowns passed. The existing Windows verifier is unchanged. The owner's WORKER INTERRUPTED remains critical without actual Windows logs. Run verify-windows.cmd from a new extracted StichAi directory. See WINDOWS_VERIFY_1322.md. Keep worker reports private and omit credentials.
- Historical production-path replay across 16 inputs took 26.21 s summed. Additional J5 and J4 preparation took 9.98 and 11.63 s excluding secondary checks. Final fabric trials took 55.04 s summed inside the study. The seven challenge conversions took 19.01 s excluding the external checks. These are workload-specific observations under concurrent Linux testing.
- Verify SHA-256 before handling a file. Use a qualified operator for every trial. The three editable HTML sets also have printable PDFs. They contain nine strict and ten experimental records. Type in the shaded fields and save a copy locally. Record exact firmware, required and observed settings, every cut and change, hoop, threads, material and backing, photos, alignment, security and deviations. Halt at unexpected motion. Brother J5 and SUMMIT J4 depend on controller interpretation of jump runs. A successful decode grants no machine qualification. See PHASE13_2_2_MULTICOLOR.md for the controller references and settings.

## Reproduction

Use a separate checkout, project Python environment, optional independent pyembroidery 1.5.1 reader and the PYTHONPATH in PRIVATE_STAGING_GUIDE.md plus the scripts directory. Follow PHASE13_2_2_MULTICOLOR.md to produce a fresh current and qualified tree from the 16 development files. Use a new destination for each command. For a Linux example run from the repository root.

~~~bash
export PYTHONPATH="$PWD/scripts:$PYTHONPATH"
python scripts/fabric_study.py outputs/phase13.2.2-release outputs/fabric-replay
python scripts/sew_sheets.py outputs/phase13.2.2-release outputs/record-replay
python scripts/size_screen.py outputs/proposal-replay.json
python scripts/private_beta_check.py
~~~

The first two commands expect current/ and qualified/ in their input root. The private check intentionally fails on a development environment. The supplementary harness is scripts/release_challenge.py. Use only as disclosed development replay after this frozen run. No independent cohort input is accepted.

**Release gates still open** — two approved private inputs and their original settings, actual Windows and worker evidence, authorization and representative independent testing, strict compatibility and complex conversion reliability, controller and physical qualification, and private deployment isolation and recovery checks. No customer accuracy percentage or launch date is justified.
