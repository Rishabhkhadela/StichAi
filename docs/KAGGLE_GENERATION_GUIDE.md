# Kaggle batch trial

Attach the AI setup package privately. Select an available GPU and verify account permissions for model downloads. Extract the package in /kaggle/working, change to the package root and use a clean Python environment. Keep the notebook and outputs private. Do not start a server.

```python
%pip install -r services/generation/requirements.txt
```

After any necessary kernel restart, restore the working directory and run the explicit download only after license review.

```python
import torch
assert torch.cuda.is_available()
!python services/generation/lab.py download
!python services/generation/lab.py development --output /kaggle/working/dev01
```

Preserve every request and failure record. Use a different output directory for the frozen independent run. If internet, GPU or storage is unavailable, record the blocker. No Kaggle session was tested.
