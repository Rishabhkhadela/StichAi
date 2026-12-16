# Windows evaluation • Phase 13.2.1

Use a fresh empty writable folder on D and a separate data directory. Preserve the existing installation and all original project directories. This setup uses the existing Studio 13.2 runtime with the digitizing changes in the packaged source revision. Python 3.12 x64 and Node 22 or 24 with npm are required. Setup installs the pinned local runtime in the new directory and builds the local editor. Initial installation needs package access. Digitizing uses CPU. No AI model, GPU, Docker or paid provider is needed.

1. In PowerShell, from the folder containing the four ZIPs and SHA256SUMS-13.2.1.txt, verify the archive hashes before extracting.

```powershell
Get-Content .\SHA256SUMS-13.2.1.txt | ForEach-Object {
    $hash, $file = $_ -split '\s+', 2
    if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $hash) {
        throw "Checksum mismatch for $file"
    }
}
```

2. Extract StitchAI-13.2.1-Windows.zip into a new folder. Start PowerShell in the extracted directory containing scripts and services. Use a private, previously unused data path. Keep the chosen folder name for later sessions.

```powershell
$env:STITCHAI_LOCAL_DIR = Join-Path $env:LOCALAPPDATA 'StitchAI-1321-Trial'
py -3.12 -I scripts/local.py doctor
py -3.12 -I scripts/local.py setup
py -3.12 -I scripts/local.py start --pending 1
```

3. Keep the terminal open. Use only the authorized loopback tab. Extract the Samples archive separately. To repeat the counter probe use counter/artwork.png at 20 mm width, default automatic strategy, no underlay or compensation and a 100 × 100 mm hoop. View the actual stitch simulation, export status, jumps and counter. Compare the provided decoded.png and movement-plate.png. A long travel warning merits manual review. Never rename a diagnostic as a machine file. The samples are digitally checked, physically untested originals.
4. From a second PowerShell in the same folder stop the private instance. For later starts repeat the environment variable assignment and start command. Do not merge or migrate old installations during evaluation.

```powershell
$env:STITCHAI_LOCAL_DIR = Join-Path $env:LOCALAPPDATA 'StitchAI-1321-Trial'
py -3.12 -I scripts/local.py stop
```

The private Evidence archive contains unsupported diagnostics and owner artwork. Extract it separately and keep it private. Source is a snapshot, with no Git metadata, secrets or installed runtimes. The Studio application string stays at 13.2 for compatibility. Read BUILD_COMMIT for the exact code revision.
