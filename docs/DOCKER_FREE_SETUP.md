# Standalone setup

Use the complete repository. The small setup ZIP contains the launchers and guidance and depends on the full project. Windows users can follow [Windows local setup](WINDOWS_LOCAL_SETUP.md).

On Linux install Python 3.12 with venv support, Node 22 or 24 and npm. In the project root run the following.

~~~sh
sh scripts/local.sh doctor
sh scripts/local.sh setup
sh scripts/local.sh start
~~~

Use a second terminal to reopen or stop the session.

~~~sh
sh scripts/local.sh open
sh scripts/local.sh stop
~~~

Setup creates a separate runtime using services/local/runtime.lock, installs one pinned TypeScript compiler with npm ci in apps/local, compiles the shared chronological renderer and creates SQLite tables. There is no Next development server. The standalone shell and API share one loopback origin. No Docker, PostgreSQL, Redis, Supabase credentials, CUDA or paid API is required. Do not use an existing production data directory.

Use --root or STITCHAI_LOCAL_DIR for the workspace. Use --port or STITCHAI_LOCAL_PORT for an unused port from 1024 through 65535. The default is 8765. Use --pending 1 for a smaller queue. Start accepts --no-browser for test harnesses. A normal browser needs JavaScript and session storage. The session file is private.

See [backup](LOCAL_BACKUP_AND_RESTORE.md), [job execution](LOCAL_JOB_EXECUTION.md) and [security](STANDALONE_SECURITY.md). Run the production API and Next application separately using [the existing instructions](LOCAL_DEVELOPMENT_GUIDE.md).

For Phase 12.4 use a new directory and the Python 3.12 launcher. Keep a stopped backup before upgrading. See [verification](WINDOWS_VERIFICATION.md) for known platform limits and [local security](STANDALONE_SECURITY.md) for storage requirements.
