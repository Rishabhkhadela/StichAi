# Colab batch trial

Use a private notebook only if the account permits the workload and GPU resources are available. No persistent free allocation is assumed. Upload the AI setup ZIP without credentials, extract it into a fresh runtime and change to its root. Do not expose a notebook port. Follow MODEL_LICENSES.md and use only the bundled text cohort.

```python
%pip install -r services/generation/requirements.txt
```

Restart the runtime if package versions changed, then return to the extracted root. Check GPU access and opt into the download explicitly.

```python
import torch
assert torch.cuda.is_available()
!python services/generation/lab.py download
!python services/generation/lab.py development --output /content/dev01
```

Save the entire private result directory, including failures, before the session expires. After freezing settings use independent with a fresh output path. Record notebook hardware and any dependency conflicts. No Colab session was tested here.
