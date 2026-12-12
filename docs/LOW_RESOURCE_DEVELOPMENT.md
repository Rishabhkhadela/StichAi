# Low-resource development

The Windows launcher defaults to this overlay. It applies to local development only.

```bash
docker compose -f compose.yaml -f compose.low.yaml config --quiet
docker compose -f compose.yaml -f compose.low.yaml up -d --build --wait
docker compose -f compose.yaml -f compose.low.yaml ps
docker compose -f compose.yaml -f compose.low.yaml stop
```

Build once, then reuse the image. One Celery child processes work with one active job per workspace, at most three queued jobs per workspace, 256 px previews, a single concurrent upload, 2048 px maximum side, two million pixels and 50,000 stitches. Worker container limits are one CPU and 1280 MiB. Celery recycles a child over 512 MiB after a task. The container is the hard limit. The Node old-space hint is 384 MiB. No training or extra monitoring services run. Studio pauses interval polling in hidden tabs and backs off while a job runs.

The profile test generated an eligible strict DST at 256 px and refused an oversized preview. Existing saved versions above a reduced limit may need a new version. The local service recovery drill measured about 223 MB summed worker RSS, 120 MB API, 98 MB dispatcher and 4 MB Redis. Worker processes accounted for about 4.4 cumulative CPU seconds. These are snapshots, not peaks or whole-laptop requirements. Shared pages may count twice. Browser, database, Docker VM and build memory require additional headroom. Close extra tabs and stop the stack when idle. No validation tolerance changes are applied.
