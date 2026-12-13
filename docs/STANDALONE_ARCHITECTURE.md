# Local application boundary

The launcher in scripts/local.py serves apps/local with a dedicated FastAPI app from services/local. The UI submits the original bytes and a bounded JSON design header. Each submission creates a new immutable version. A project ID groups versions, job IDs select them and immutable source copies allow deterministic retry. SQLite stores configuration, engine, state, stage, digest and artifact metadata. Files remain under the selected local data root.

A dispatcher thread starts one spawned worker. Both local and hosted workers deserialize the same Design, call stitchai_api.pipeline.process, verify native documents and use the strict compiler. The browser uses the same Playback class as Next Studio. The local shell offers a subset of the hosted controls. Material selection changes the render background. It makes no automatic physical compensation.

The hosted API keeps its own authorization, PostgreSQL models, Redis, Celery, workspace membership and object storage. It never imports the local controller. There is no sync to a hosted account. Use a new design version for new engine behavior. Importing arbitrary machine binaries, multi-user collaboration and network hosting are outside local mode.
