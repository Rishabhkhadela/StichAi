# Text-to-sketch provider boundary

The reference workflow is available with no generation service. There are no bundled weights, pretrained adapters, paid API calls or training jobs. An unavailable capability is shown explicitly. The test executable only copies a known fixture inside a disposable test. No generated examples are claimed.

## Trusted local adapter contract

An operator may set STITCHAI_SKETCH_PROVIDER to a JSON string before launch. Required keys are executable (absolute path to an installed trusted executable), model and revision. The optional timeout in seconds defaults to 180 and is bounded to 1–900. The server checks configuration and file availability. It cannot assert model health until inference. The browser has no endpoint for setting a command or arbitrary path. Do not run untrusted adapters.

The process receives request.json and output.png as positional paths in a temporary working directory. It reads UTF-8 JSON containing prompt, brief, optional integer seed, model, revision, references and silhouette guidance. This initial contract is text-only. The references array is empty. Imported images stay in the gallery with their own hashes. The program must run in the foreground without spawning detached work, write one complete PNG at most 10 MiB and exit with code zero. It inherits a restricted environment. Model installations, safety checks and local network restrictions are the operator's responsibility. There is no OS sandbox for trusted code.

Generation has its own single slot and returns 429 when busy. Cancellation and timeout terminate the adapter. Failed or malformed output has no approved result. Work interrupted by restart is marked accordingly. Output passes the same upload validation as a human import and becomes an unapproved concept. Metadata includes the model revision, seed if provided, request, hash and creation time. GPU libraries are absent from the embroidery worker.

## Model evaluation plan

| Candidate | Evidence and trade-offs |
| --- | --- |
| [FLUX.1-schnell](https://huggingface.co/black-forest-labs/FLUX.1-schnell) | The publisher describes a 12B text model with 1–4 steps and Apache 2.0 terms. Evaluate memory, CPU offload and commercial redistribution obligations for the actual package. Step count alone cannot predict latency. |
| [SDXL base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0) | Base and optional refiner are separately configurable. Review the OpenRAIL++ use restrictions and the licenses of any additional components before commercial use. Investigate image conditioning as a separate capability. |

No genuine provider or suitable GPU was configured. Sketch quality, prompt adherence, reference fidelity, contour clarity, shape consistency, latency and peak VRAM remain unmeasured for both. Compare fixed prompts, seeds and output sizes on the same hardware. Use independent visual ratings and inspect counter retention, detached components and excessive texture. Record failures as well as attractive results. Model licensing does not establish rights to a particular input or generated artwork.
