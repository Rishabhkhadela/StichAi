# Model and runtime review

Reviewed publisher cards, licenses and direct optional dependency metadata for the pinned lab. Recheck terms and transitive packages before redistribution.

* [SDXL base](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/462165984030d82259a11f4367a4eed129e94a7b/LICENSE.md) uses CreativeML Open RAIL++-M. It permits commercial use subject to restrictions. Review Attachment A and pass use restrictions to downstream users. Hosted access counts as distribution. Preserve license and attribution notices and identify modifications. No hosted clearance is claimed.
* [FLUX.1-schnell](https://huggingface.co/black-forest-labs/FLUX.1-schnell) lists Apache 2.0 and explicitly permits commercial use. [Apache 2.0](https://www.apache.org/licenses/LICENSE-2.0) requires preserving applicable notices, distributing the license and identifying modifications when redistributing. The repository has access conditions. Separate variants and add-ons need their own review.
* PyPI metadata for torch 2.8.0 and psutil 7.2.2 identifies BSD-3-Clause. Diffusers 0.35.2, Transformers 4.56.2, Accelerate 1.10.1, huggingface-hub 0.35.3 and safetensors 0.6.2 identify Apache licensing. Retain upstream copyright, license, disclaimer and applicable NOTICE files. Pillow, FastAPI, Pydantic and Uvicorn are existing Studio dependencies. See THIRD_PARTY_NOTICES.md. No GPU binaries, CUDA libraries or weights are redistributed. CUDA, drivers, transitive licenses and vulnerability review on the selected GPU host remain release gates.

A model license does not establish rights to user references or outputs. Use authorized artwork only. These findings are engineering due diligence, not general commercial clearance.

## Phase 13.2 notebook scope

The owner-selected pinned SDXL base retains the CreativeML Open RAIL++-M conditions above. The [Lightning publisher card](https://huggingface.co/ByteDance/SDXL-Lightning/blob/c9a24f48e1c025556787b0c58dd67a091ece2e44/README.md) separately declares openrail++. No commercial deployment clearance for that adapter is implied. Review its distribution terms and those of the exact base together before use. Notebook dependencies reuse the earlier GPU stack and the existing NumPy dependency. IPython display and platform file downloads are runtime facilities. No CUDA, third-party model or adapter weights are packaged.

## Foreground study, 2026-12-25

`scripts/foreground_study.py` compares the engine with two optional models on this computer. They are no part of the product, and no weights are in the repository or in a package.

* [BiRefNet lite, ONNX](https://huggingface.co/onnx-community/BiRefNet_lite-ONNX/tree/de15b22ba131738a16dff04aab8bdf8dc32e3ac1), revision `de15b22ba131738a16dff04aab8bdf8dc32e3ac1`, MIT license.
* [SAM 2.1 hiera tiny, ONNX](https://huggingface.co/onnx-community/sam2.1-hiera-tiny-ONNX/tree/b9034919d2d898944252ac8984061e0efa48ed21), revision `b9034919d2d898944252ac8984061e0efa48ed21`, Apache 2.0.
* ONNX Runtime 1.32.0, MIT license, in an environment of its own.
