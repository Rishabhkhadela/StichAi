# Backend architecture

The API and worker share one Python application package. The embroidery engine has no network, database or worker dependencies. FastAPI routes validate inputs and return typed projections. Access checks tenant membership and resolves descendants through their project. The database layer supplies short SQLAlchemy transactions to both processes. Pydantic settings use the STITCHAI_ prefix and hide invalid input values.

A job row acts as a durable outbox. The HTTP response follows database commit. A dispatcher leases due work with PostgreSQL row locks, sends only a UUID and expected attempt number to Celery, and monitors expired attempts. Redis stores broker messages, rate counters and a dispatcher pulse. PostgreSQL owns all workflow states. The worker downloads and verifies source bytes, calls the engine, verifies each stored object, then commits job completion and all artifact references in one transaction. The broker never carries artwork.

Operationally separate the HTTP and CPU processes. Use the infrastructure guide for resource settings. The API exposes metadata, status, events and private downloads. Polling has no time-remaining promise. One job owns a complete conversion including previews. The browser simulator remains a downloadable offline artifact. No public asset service or customer frontend is included.


## Phase 12.2

See [Alpha-aware preprocessing](ADAPTIVE_PREPROCESSING.md) and [the release audit](PHASE12_2_AUDIT.md). Engine 0.5.0 adds strict grid candidates and traceable diagnostics. Create a new design version to reprocess older artwork. Existing authorization, attempt fencing and physical review requirements remain in force. Training and staging acceptance are pending.

## Phase 12.3

The [standalone adapter](STANDALONE_ARCHITECTURE.md) has no production identity path. Its service and data directory remain separate from the hosted application.
