# Editor retention measurements

Two independent baseline Chromium sessions ran concurrently through 52 open, play, seek, zoom, toggle, close and garbage collection cycles. Durations were 918.57 and 919.30 seconds. Two candidate sessions repeated the same cycle for 190.78 and 190.54 seconds, 13 closes each. All cycled through 1k, 10k, 50k and 100k event scenes. These unequal durations cannot establish an improvement.

| Build and run | First-to-last closed JS growth | Growth after fourth close | DOM nodes warm / end | Listeners warm / end |
|---|---:|---:|---:|---:|
| Baseline 1 | 1,108,644 B | 480,708 B | 257 / 257 | 352 / 353 |
| Baseline 2 | 1,116,932 B | 464,672 B | 258 / 258 | 353 / 353 |
| Candidate 1 | 964,980 B | 332,416 B | 257 / 257 | 352 / 352 |
| Candidate 2 | 1,043,612 B | 392,624 B | 257 / 257 | 352 / 353 |

CDP snapshots after the fourth and last closes counted no detached DOM candidates under the native-type and detachedness filter. One document persisted per page. No page worker was observed at the closed-editor sampling points. The long sessions gained 1,200 PerformanceResourceTiming entries apiece, about 163 kB of shallow snapshot size per run. PerformanceLongAnimationFrameTiming and TaskAttributionTiming also grew. The harness explicitly retains up to 3,000 resource entries to measure fetches. This is a measurable contributor to live object counts. It cannot explain every retained byte. Snapshot native sizes and JS heap counters are different measures.

The evidence retains aggregate classes, selected direct nonweak inbound references and DOM counters. It excludes raw heaps, credentials, complete dominator graphs and GPU or native canvas memory. See browser_heap_report.json and heap1 through heap4. Playback disposes indexes and snapshots, now also releasing its event, block, region and color arrays without altering the caller. React clears the player reference and cancels animation callbacks. Scene queries expire when inactive. Object URLs have cleanup or delayed revocation. These static observations cannot rule out timer, framework or browser retention.

For reproduction use e2e/heap124.mjs from apps/web with a disposable production build, test login, seeded scene121.py fixtures and a new STITCHAI_EVIDENCE directory ending in a slash per browser. The long harness runs for at least 900 seconds. The shorter investigative runs used a 180-second cutoff. Repeat with resource timing buffers cleared in a separate controlled study before attributing remaining growth or claiming stability.
