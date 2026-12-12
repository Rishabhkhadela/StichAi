# Phase 12.1 verification plan

Baseline main 7d8268c with 1,639 historical artifacts. Preserve all outputs through Phase 12. Isolate test services and avoid remote writes.
1. Rebuild the locked clients, audit dependencies and patch after compatibility testing.
2. Profile chronological replay and introduce bounded bitmap checkpoints. Verify pixels and run a sustained production UI session.
3. Tighten configuration, proxy, telemetry and recovery. Exercise disposable service failures, migrations and a complete restore.
4. Package low-resource and staging configurations. Validate what can run locally and record infrastructure gaps.
5. Freeze development and holdout artwork metadata before evaluation. Validate eligible files for pending sew-out. Re-run tests and archive evidence.
