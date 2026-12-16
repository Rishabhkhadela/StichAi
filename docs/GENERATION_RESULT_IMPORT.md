# Import a private SDXL notebook result

Use the ZIP produced by the official notebook. It contains the manifest, its SHA-256 digest and PNGs. The sibling .sha256 file covers the entire ZIP. The JSONL records submissions, failures and completed calls. Keep both sidecars for audit. Check the package before opening Studio.

```powershell
$zip = Get-ChildItem -LiteralPath "$HOME\Downloads" -Filter 'stitchai-*.zip' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (!$zip) { throw 'No notebook ZIP found' }
$sidecar = [IO.Path]::ChangeExtension($zip.FullName, 'sha256')
$expected = ((Get-Content -Raw -LiteralPath $sidecar) -split '\s+')[0]
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip.FullName).Hash -ne $expected) { throw 'ZIP mismatch' }
$zip.Name
```

In local Studio, save or open a creative brief, select this file under **Bring sketches from a GPU notebook** and click **Import notebook results**. The gallery opens the first image for review. Compare versions, inspect provenance and choose an image explicitly. No image becomes approved on import. Only after approval of that exact revision and hash can you click Digitize. A restored version also starts in review.

Studio accepts one to six images from the pinned smoke workflow, including at most four text concepts. Only uncompressed ZIP entries written by the notebook are accepted. Do not unzip and repack. The limit is 16 MiB per ZIP and 2 MiB per 768-square RGB PNG. Names, counts, settings, runtime details, hashes and parent links are checked before one SQLite transaction. The import never extracts files. Unknown or malformed entries fail closed. A later cumulative ZIP also contains earlier images, so import the latest complete ZIP once.

Checksums detect corruption. They cannot establish who ran the model. The label Notebook import identifies the transfer channel, and model metadata is self-reported. Preserve original evidence. A preliminary PNG alone may be uploaded as ordinary artwork but cannot validate live inference.

## Updated notebook

Use the updated Studio package for stitchai.gpu.2. It records mode, each original execution environment, session, CUDA reserved peak and the scheduler configuration. Original version 1 packages remain supported. Official SMOKE and DEVELOPMENT are distinct from the owner-supplied preliminary ZIP.
