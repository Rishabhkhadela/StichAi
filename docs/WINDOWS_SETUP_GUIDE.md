# Windows laptop setup

Use Windows PowerShell and Docker Desktop with Linux containers and WSL2. No native Windows, Docker Desktop or WSL run was available during this audit. The scripts passed a PowerShell grammar parse. They do not install software, change system settings or remove volumes.

Extract to a new directory outside your active checkout. Open the folder containing compose.yaml. For example, if extracted under E:\StichAi-Phase-12.1, run the following.

```powershell
Set-Location E:\StichAi-Phase-12.1\StichAi
.\scripts\doctor-windows.ps1
.\scripts\setup-windows.ps1
notepad .env
.\scripts\start-windows.ps1 -Build
Start-Process http://127.0.0.1:3000
```

Setup creates .env only when absent, with a randomly generated local PostgreSQL password. Configure the four Supabase values described in SUPABASE_SETUP_GUIDE.md. Do not change the local database password after initialization without rotating the database role as well. Do not share .env or run a verbose Compose config in shared logs. The doctor checks tools, Docker engine, disk, loopback ports and HTTP health. Unavailable endpoints are expected before startup.

Use start-windows.ps1 without -Build on subsequent starts. Use -Standard only when the larger defaults are wanted. Use stop-windows.ps1 when finished. If local policy blocks a script, use your approved PowerShell signing workflow or run the equivalent Compose commands in LOW_RESOURCE_DEVELOPMENT.md. Free ports 3000 and 8000 before startup. Diagnose failed services with docker compose ps. Inspect logs locally and redact identifiers before sharing.

Without Docker, use the Linux native steps in LOCAL_DEVELOPMENT_GUIDE.md inside WSL2. Keep API, Redis, PostgreSQL and a single Linux prefork worker together. The Node frontend can run locally on Windows. Do not run a second Docker stack on the same ports.

## Phase 12.3

For a laptop without Docker, follow [the standalone procedure](WINDOWS_LOCAL_SETUP.md). The container instructions above remain a separate workflow.
