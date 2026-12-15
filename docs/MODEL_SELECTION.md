# Phase 13.1 model comparison

These are integration candidates. No model won a measured quality trial. The Windows machine has Intel Iris Xe graphics, approximately 8 GB system memory and no configured CUDA provider. No weights were installed.

| Candidate | Pinned revision | Selected Diffusers download | Documented or planned operation |
| --- | --- | ---: | --- |
| [SDXL base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) | 462165984030d82259a11f4367a4eed129e94a7b | 6,941,187,536 bytes | fp16 base, 1024 square, text and image-to-image |
| [FLUX.1-schnell](https://huggingface.co/black-forest-labs/FLUX.1-schnell) | 169573f54945f633efbe126a40a5676b4228363c | 33,725,923,002 bytes | documented 1–4 steps, 1024 square example, text comparison only |

Sizes sum pinned repository metadata for the relevant configs, tokenizers and safetensors. They exclude optional duplicate checkpoints, caches, packages and CUDA. Download time, load time, actual memory peaks, minimum CPU RAM and VRAM, inference latency, reproducibility across devices, prompt adherence and sketch quality are unmeasured. Weight bytes alone do not determine a device minimum.

SDXL is the provisional integration choice. It has a smaller transfer and shared components for two operations in [Diffusers](https://huggingface.co/docs/diffusers/main/en/using-diffusers/sdxl). The lab uses 30 steps, guidance 6, CUDA and a recorded seed. SDXL token limits may truncate long briefs. Clean counters, typography and precise palettes require inspection. The [FLUX pipeline](https://huggingface.co/docs/diffusers/en/api/pipelines/flux) merits a later GPU comparison. Its T5 encoder also requires appropriate tokenizer support such as SentencePiece. No FLUX fallback, ControlNet, inpainting, model training or automatic model switching is enabled.
