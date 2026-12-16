"""Optional single-client GPU process. No auto-download, plugins or remote code."""

import base64
import hashlib
import io
import os
import secrets
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field

if __package__:
    from .compat import OffloadedSDXL, precision_kwargs, scheduler_details
else:
    from compat import OffloadedSDXL, precision_kwargs, scheduler_details

MODEL = "stabilityai/stable-diffusion-xl-base-1.0"
REVISION = "462165984030d82259a11f4367a4eed129e94a7b"
MAX_BYTES = 10 * 1024**2


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    model: str
    revision: str
    prompt: str = Field(min_length=1, max_length=5000)
    negative: str = Field("", max_length=300)
    seed: int = Field(ge=0, le=2147483647)
    reference: str | None = None
    strength: float = Field(ge=0.2, le=0.9)


def reference_image(encoded):
    if encoded is None:
        return None, None
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_BYTES:
            raise ValueError
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG"]) as image:
            if (
                max(image.size) > 4096
                or image.width * image.height > 8_000_000
                or getattr(image, "is_animated", False)
            ):
                raise ValueError
            rgba = ImageOps.exif_transpose(image).convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            return ImageOps.pad(rgb, (1024, 1024), color="white"), hashlib.sha256(
                raw
            ).hexdigest()
    except Exception:
        raise HTTPException(422, "invalid_reference") from None


class SDXL:
    def __init__(self):
        import diffusers
        import torch
        from diffusers import (
            StableDiffusionXLImg2ImgPipeline,
            StableDiffusionXLPipeline,
        )
        from huggingface_hub import snapshot_download

        if not torch.cuda.is_available():
            raise RuntimeError("CUDA required")
        start = time.monotonic()
        folder = Path(
            snapshot_download(MODEL, revision=REVISION, local_files_only=True)
        )
        self.text = StableDiffusionXLPipeline.from_pretrained(
            str(folder),
            variant="fp16",
            **precision_kwargs(
                StableDiffusionXLPipeline.from_pretrained,
                diffusers.__version__,
                torch.float16,
            ),
            use_safetensors=True,
            local_files_only=True,
            add_watermarker=False,
        )
        self.pipes = OffloadedSDXL(self.text, StableDiffusionXLImg2ImgPipeline)
        self.resource = torch.cuda.get_device_name(0)
        self.load = time.monotonic() - start
        self.cold = True

    def __call__(self, q, image, stop):
        import psutil
        import torch

        start = time.monotonic()
        torch.cuda.reset_peak_memory_stats()

        def check(pipe, index, timestep, kwargs):
            if stop.is_set() or time.monotonic() - start > 900:
                raise InterruptedError
            return kwargs

        pipeline = self.pipes.select(image is not None)
        pipeline.set_progress_bar_config(disable=True)
        settings = dict(num_inference_steps=30, guidance_scale=6.0)
        if image is not None:
            settings["strength"] = q.strength
            options = dict(image=image)
        else:
            options = dict(height=1024, width=1024)
        # Record truncation explicitly and avoid logging truncated private text.
        truncated = any(
            len(tok(q.prompt, truncation=False, verbose=False).input_ids)
            > tok.model_max_length
            for tok in [pipeline.tokenizer, pipeline.tokenizer_2]
        )
        with torch.inference_mode():
            out = pipeline(
                prompt=q.prompt,
                negative_prompt=q.negative or None,
                generator=torch.Generator(device="cuda:0").manual_seed(q.seed),
                callback_on_step_end=check,
                **settings,
                **options,
            ).images[0]
        torch.cuda.synchronize()
        metrics = dict(
            load_s=self.load,
            inference_s=time.monotonic() - start,
            first=self.cold,
            peak_gpu_bytes=torch.cuda.max_memory_allocated(),
            rss_bytes=psutil.Process().memory_info().rss,
        )
        self.cold = False
        settings.update(
            truncated=truncated,
            scheduler=type(pipeline.scheduler).__name__,
            scheduler_config=scheduler_details(pipeline),
            model_cpu_offload=True,
            **self.pipes.settings,
            size=1024,
            padding="white" if image else None,
        )
        return out, settings, metrics


def create_service(engine, token):
    if len(token) < 32 or not token.isascii():
        raise ValueError("Set a private high-entropy access key")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    lock = threading.Lock()
    slot = {}

    @app.middleware("http")
    async def authorize(req: Request, call_next):
        if "origin" in req.headers or not secrets.compare_digest(
            req.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
        ):
            return Response(status_code=401)
        if req.method == "POST":
            n = req.headers.get("content-length", "")
            if (
                len(n) > 8
                or not n.isdecimal()
                or int(n) > 14 * 1024**2
                or "transfer-encoding" in req.headers
            ):
                return Response(status_code=413)
        response = await call_next(req)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return Response(status_code=422)

    @app.get("/health")
    def health():
        return dict(
            model=MODEL,
            revision=REVISION,
            status="busy" if slot else "ready",
            reference=True,
            negative=True,
            resource=engine.resource,
        )

    def expire(job):
        with lock:
            if slot.get("job") is job:
                slot.clear()

    def run(job, q, image, ref):
        try:
            delay = time.monotonic() - job["queued"]
            out, settings, metrics = engine(q, image, job["stop"])
            buf = io.BytesIO()
            out.save(buf, format="PNG")
            raw = buf.getvalue()
            if len(raw) > MAX_BYTES:
                raise ValueError
            metrics["queue_s"] = delay
            result = dict(
                png=base64.b64encode(raw).decode(),
                hash=hashlib.sha256(raw).hexdigest(),
                model=MODEL,
                revision=REVISION,
                reference_hash=ref,
                seed=q.seed,
                settings=settings,
                metrics=metrics,
            )
        except Exception:
            result = None
        with lock:
            if job["stop"].is_set():
                slot.clear()
                return
            job.update(state="completed" if result else "failed", result=result)
            timer = threading.Timer(120, expire, args=(job,))
            timer.daemon = True
            timer.start()

    @app.post("/jobs/{key}")
    def submit(key: str, q: Input):
        if (
            (q.model, q.revision) != (MODEL, REVISION)
            or len(key) != 32
            or not key.isalnum()
        ):
            raise HTTPException(422)
        with lock:
            if slot:
                raise HTTPException(409)
            image, ref = reference_image(q.reference)
            job = dict(
                key=key,
                state="running",
                queued=time.monotonic(),
                stop=threading.Event(),
            )
            slot["job"] = job
            threading.Thread(target=run, args=(job, q, image, ref), daemon=True).start()
        return {"id": key}

    def lookup(key):
        job = slot.get("job")
        if not job or job["key"] != key:
            raise HTTPException(404)
        return job

    @app.get("/jobs/{key}")
    def status(key: str):
        with lock:
            return {"state": lookup(key)["state"]}

    @app.get("/jobs/{key}/result")
    def result(key: str):
        with lock:
            job = lookup(key)
            if job["state"] != "completed":
                raise HTTPException(409)
            return job["result"]

    @app.delete("/jobs/{key}")
    def cancel(key: str):
        with lock:
            job = lookup(key)
            job["stop"].set()
            if job["state"] != "running":
                slot.clear()
        return {"deleted": True}

    return app


if __name__ == "__main__":
    import uvicorn
    from diffusers.utils import logging as diffusion_logging
    from transformers.utils import logging as transformer_logging

    transformer_logging.set_verbosity_error()
    diffusion_logging.set_verbosity_error()
    access = os.environ["SKETCH_TOKEN"]
    uvicorn.run(
        create_service(SDXL(), access),
        host="127.0.0.1",
        port=8879,
        access_log=False,
        limit_concurrency=6,
        ws="none",
        proxy_headers=False,
    )
