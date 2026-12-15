# Optional GPU lab

Use a private disposable Python 3.12 environment on a compatible NVIDIA CUDA machine. Allow room for approximately 6.94 GB of model files plus packages and cache. Actual RAM and VRAM requirements remain unmeasured. Review MODEL_LICENSES.md first. Ordinary Studio setup needs none of these commands.

From the extracted project root, in an activated GPU-only virtual environment, run the following. The second command is the explicit multi-gigabyte transfer. It uses a pinned snapshot, selected JSON and tokenizer data and fp16 safetensors. Do not load untrusted cache files. No custom model code or pickle weights are required.

```powershell
python -m pip install -r services/generation/requirements.txt
python services/generation/lab.py download
python services/generation/lab.py development --output outputs/gpu-dev-01
```

The lab records request files before each attempt, PNGs only on success and failures by exception type. Freeze settings before running independent instead of development. For interactive use start the server on the GPU host. Generate a new key in private memory and transfer it only through an approved secret manager if necessary. Never place secrets in tracked files or shared notebook output.

```powershell
$env:SKETCH_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(48))"
$env:STITCHAI_SKETCH_PROVIDER = @{
  endpoint='http://127.0.0.1:8879'
  token=$env:SKETCH_TOKEN
  model='stabilityai/stable-diffusion-xl-base-1.0'
  revision='462165984030d82259a11f4367a4eed129e94a7b'
  max_concepts=4
  timeout=300
} | ConvertTo-Json -Compress
$gpu = (Get-Command python).Source
$service = Start-Process -FilePath $gpu -ArgumentList 'services/generation/server.py' -WindowStyle Hidden -PassThru
Remove-Item Env:SKETCH_TOKEN
```

Start the already installed standalone Studio from this same shell using its ordinary launcher. The provider runs on loopback only. A separate trusted machine would require a private operator-managed connection or an authenticated HTTPS reverse proxy with an IP certificate. No proxy or public notebook is provisioned. The adapter never follows redirects. Check Settings and the gallery, then try a single concept. If GPU startup fails, inspect the local process privately. Stop the GPU process when done and clear STITCHAI_SKETCH_PROVIDER before restarting Studio offline. Never share provider keys. The GPU path has not been executed on this Windows host.
