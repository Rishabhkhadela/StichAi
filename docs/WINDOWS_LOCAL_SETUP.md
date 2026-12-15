# Run StitchAI Studio on a Windows laptop

Use the complete Phase 12.5 archive. Extract it to a **new** folder, for example E:\StichAi-12.5\StichAi. Keep the earlier project intact. The project root contains scripts, apps, services and packages. Avoid running inside a ZIP, a shared folder or a synchronized profile.

## First setup

Use 64-bit Python 3.12 and Node.js 24 or 22 with npm. Allow at least 1 GiB free for setup and extra space for artwork. Setup downloads pinned packages. It does not install system software, change PowerShell policy or need administrator privileges. Close heavy programs on a small laptop.

Open PowerShell in the project root and run each line separately. Stop on any error.

~~~powershell
Set-Location 'E:\StichAi-12.5\StichAi'
py -3.12 --version
node --version
npm.cmd --version
.\scripts\doctor-local.ps1
.\scripts\setup-local.ps1
.\scripts\start-local.ps1
~~~

Keep that window open. A ready session opens a browser on 127.0.0.1 port 8765. Look for **Local workspace**. The private link authorizes only this session. Opening the bare address in a new tab does not sign you in. To reopen the authorized tab, use a second PowerShell window in the project root.

~~~powershell
py -3.12 scripts/local.py open
~~~

Try datasets\evaluation\development\lettering.png at 30 mm, 100 × 100 mm hoop and Automatic. Select **Convert logo**, then **Play**. Download design.stai and design.dst for digital inspection. Try multi.png to see required cuts block DST while STAI remains available. On a failed small JPEG, use **Compare palettes** to inspect color loss. Changing the color limit only edits the form. Submitting creates another immutable version.

## Stop and restart

In a second PowerShell window in the same directory run the stop command and wait for the first window to exit. Starting again only needs the start command. Run setup again when updating the source or dependencies.

~~~powershell
.\scripts\stop-local.ps1
.\scripts\start-local.ps1 --pending 1
~~~

## Troubleshooting

- If PowerShell blocks scripts, use Python directly. No policy changes are necessary.
- If py is missing, substitute python after verifying that python --version reports 3.12.
- If the port is occupied, run doctor, setup and start with the same --port 8877 option. Use --root 'D:\StitchAIData' consistently to customize storage outside the source tree.
- If the workspace is busy, stop the existing session. Never delete a live lock or database. If the computer restarted, use Start and retry interrupted jobs in history.
- If the page shows an authorization error, use the open command. Never paste a token into a support request.
- If npm fails, check Node and network access to the npm registry. pip needs access to PyPI. After setup, conversion works offline. On low memory keep preview size at 256 and use one pending job.
- For an older project, keep a separate backup and create a new version for reprocessing.

~~~powershell
py -3.12 scripts/local.py doctor
py -3.12 scripts/local.py setup
py -3.12 scripts/local.py start
py -3.12 scripts/local.py stop
~~~

The launcher, conversion, rejection, download and recovery workflow ran on Linux. PowerShell syntax and availability of x64 Windows CPython 3.12 wheels were checked separately. Native Windows execution remains unverified.

## Phase 12.4

Extract the complete archive to a fresh parent directory such as E:\StitchAI-12.4. Run the commands above from E:\StitchAI-12.4\StichAi where scripts and services are visible. An existing private workspace must be backed up while stopped before upgrading. To isolate experiments, add the same --root option with an absolute private path to every command. See [Windows verification](WINDOWS_VERIFICATION.md) for tested and outstanding scenarios.
