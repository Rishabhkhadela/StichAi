# Browser memory analysis

Two concurrent software Chromium sessions exercised the production UI for 915.22 and 914.17 seconds. Each completed 52 opens, reverse and forward seeks, pan, zoom, layer changes, playback and returns to the dashboard. The sequence cycled through 1k, 10k, 50k and 100k synthetic workloads. After forced garbage collection the increase between the fourth and final close was 468,284 and 509,056 JS bytes.

The snapshots recorded 1,200 additional native resource timing entries per session, approximately 163 KB shallow size, plus 179 and 178 long-animation timing objects. The harness deliberately allows 3,000 resource timing entries for measurement. Shallow native bytes cannot explain the JS delta directly. Clearing browser records in the product would obscure the evidence.

Both snapshots retained one document and 257 nodes. Listener counts moved from 352 to 353 and from 352 to 352. No detached DOM candidates appeared under the filter and no active page workers were sampled after close. The selected class comparison found no growing named canvas, Blob, URL, query or ArrayBuffer group. The bitmap disposal test independently checks both checkpoint buffers. Minified React owners, native graphics memory, timers and callbacks cannot all be attributed by this method. This does not establish a leak or prove stable long-term memory.

See browser_memory_report.json, heap1 and heap2. The raw heaps are deliberately excluded. Repeat with the default timing buffer and with longer user sessions before attributing retention.
