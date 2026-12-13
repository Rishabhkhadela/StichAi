# Conversion and recovery

The queue permits one running job and up to two pending jobs. A single dispatcher atomically claims the oldest pending row. The conversion runs with multiprocessing spawn. The event loop handles requests while the child sends actual pipeline stages through a pipe. Short stages may fall between polls. The UI shows no estimated percentage.

Cancellation removes a pending job or marks an active version cancelling. The worker checks the stop signal at stage boundaries. The supervisor waits up to one second and kills a nonresponsive child. The wall limit is 180 seconds. On Linux the child sets 768 MiB virtual address space and CPU soft/hard limits of 165/170 seconds. Windows has the wall timeout and pipeline limits, with no tested job-object memory cap. Image decoding for admission runs in a separate request thread with single-upload admission.

The original checksum is checked at launch. The worker writes to an isolated .part directory, sends a manifest and exits. Only a successful, uncancelled attempt can rename the directory and publish the SQLite result. Downloads cannot see staged files. On restart, unfinished claims lose unpublished output and become INTERRUPTED. Same-engine queued work can resume. Retry creates a new UUID and never reuses a previous result. A changed engine requires a new submission. Stop the app before backing up.
