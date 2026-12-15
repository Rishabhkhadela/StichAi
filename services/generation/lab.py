"""Explicit download and offline evaluation. Never start an internet-facing listener."""

import argparse
import hashlib
import io
import json
import sys
import threading
import time
from pathlib import Path

from server import MODEL, REVISION, SDXL, Input

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/local"))
from sketch import expand  # noqa: E402

LOCK = "73e096c3c78c995abd27e8566f64159859a13d53069ae202fc7db3b92c990b3c"


def fetch():
    from huggingface_hub import snapshot_download

    files = [
        "model_index.json",
        "scheduler/scheduler_config.json",
        "tokenizer/*.json",
        "tokenizer/*.txt",
        "tokenizer_2/*.json",
        "tokenizer_2/*.txt",
    ]
    for folder in ("text_encoder", "text_encoder_2", "unet", "vae"):
        files.extend([folder + "/config.json", folder + "/*.fp16.safetensors"])
    start = time.perf_counter()
    root = Path(snapshot_download(MODEL, revision=REVISION, allow_patterns=files))
    paths = {p for name in files for p in root.glob(name)}
    size = sum(p.stat().st_size for p in paths)
    if size != 6941187536:
        raise RuntimeError("Unexpected snapshot size")
    print(
        json.dumps(
            dict(
                model=MODEL,
                revision=REVISION,
                bytes=size,
                download_s=time.perf_counter() - start,
            )
        )
    )


def run(split, out):
    from diffusers.utils import logging as dl
    from transformers.utils import logging as tl

    dl.set_verbosity_error()
    tl.set_verbosity_error()
    raw = (
        (ROOT / "datasets/creative131" / (split + ".json"))
        .read_bytes()
        .replace(b"\r\n", b"\n")
    )
    if split == "independent" and hashlib.sha256(raw).hexdigest() != LOCK:
        raise ValueError("Frozen cohort changed")
    out.mkdir(parents=True, exist_ok=False)
    engine = SDXL()
    for index, brief in enumerate(json.loads(raw)):
        original = brief["description"]
        prompt = expand(brief, original)
        q = Input(
            model=MODEL,
            revision=REVISION,
            seed=130100 + index,
            strength=0.55,
            prompt=prompt,
        )
        folder = out / f"{index:03d}"
        folder.mkdir()
        record = dict(
            brief=brief,
            original=original,
            expanded=prompt,
            model=MODEL,
            revision=REVISION,
            seed=q.seed,
            split=split,
            resource=engine.resource,
            started=time.time(),
            state="attempted",
        )
        (folder / "request.json").write_text(json.dumps(record, indent=2))
        try:
            image, settings, metrics = engine(q, None, threading.Event())
            stream = io.BytesIO()
            image.save(stream, format="PNG")
            data = stream.getvalue()
            (folder / "original.png").write_bytes(data)
            record.update(
                state="completed",
                settings=settings,
                metrics=metrics,
                pixels=image.size,
                sha256=hashlib.sha256(data).hexdigest(),
            )
        except Exception as exc:
            record.update(state="failed", error=type(exc).__name__)
        record["elapsed_s"] = time.time() - record["started"]
        (folder / "result.json").write_text(json.dumps(record, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["download", "development", "independent"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.mode == "download":
        fetch()
    elif args.output:
        run(args.mode, args.output)
    else:
        parser.error("Use a fresh --output directory")
