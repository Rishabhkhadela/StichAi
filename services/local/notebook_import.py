"""Bounded, private handoff for the official SDXL notebooks. Never extract a ZIP."""

import hashlib
import io
import json
import re
import sqlite3
import stat
import struct
import time
import zipfile
from contextlib import closing
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

LIMIT = 16 * 1024**2
HASH = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
SECONDS = Annotated[float, Field(gt=0, le=86400)]
BYTES = Annotated[int, Field(gt=0, le=2**44)]
TEXT = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]
LABEL = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[\w .+()/:-]+$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Environment(Strict):
    gpu: LABEL
    devices: int = Field(ge=1, le=64)
    cuda: LABEL
    free_bytes: BYTES
    total_bytes: BYTES
    python: LABEL
    platform: Literal["kaggle", "colab"]
    versions: dict[LABEL, LABEL]
    # With hooks installed directly on CPU there may be no CUDA allocations yet.
    load_peak_bytes: int = Field(ge=0, le=2**44)
    load_s: SECONDS
    download_s: SECONDS
    snapshot_bytes: Literal[6941187536]


class Settings(Strict):
    width: Literal[768]
    height: Literal[768]
    steps: Literal[25]
    guidance: Literal[7.0]
    device: Literal["cuda:0"]
    dtype: Literal["float16"]
    scheduler: Literal["DPMSolverMultistepScheduler"]
    strength: float | None = Field(ge=0.2, le=0.9)
    vae_slicing: bool
    vae_tiling: bool
    truncated: bool


class Result(Strict):
    file: str = Field(pattern=r"^image-0[0-5]\.png$")
    sha256: HASH
    operation: Literal["smoke", "concept", "reference", "refinement"]
    original: TEXT
    expanded: TEXT
    negative: TEXT
    seed: int = Field(ge=0, le=2147483647)
    settings: Settings
    reference_hash: HASH | None
    duration_s: SECONDS
    peak_bytes: BYTES
    rss_bytes: BYTES


class Manifest(Strict):
    schema_version: Literal["stitchai.gpu.1"]
    run: str = Field(pattern="^[a-f0-9]{32}$")
    model: Literal["stabilityai/stable-diffusion-xl-base-1.0"]
    revision: Literal["462165984030d82259a11f4367a4eed129e94a7b"]
    environment: Environment
    batch_s: SECONDS
    items: list[Result] = Field(min_length=1, max_length=6)


class MeasuredSettings(Settings):
    model_cpu_offload: Literal[True]
    scheduler_config: dict[LABEL, str | bool | int | float | None] = Field(
        max_length=24
    )


class MeasuredResult(Result):
    operation: Literal["smoke", "concept", "reference", "refinement", "development"]
    settings: MeasuredSettings
    session: str = Field(pattern="^[a-f0-9]{32}$")
    runtime: Environment
    reserved_bytes: BYTES


class MeasuredManifest(Manifest):
    schema_version: Literal["stitchai.gpu.2"]
    mode: Literal["SMOKE", "DEVELOPMENT"]
    items: list[MeasuredResult] = Field(min_length=1, max_length=6)


def check(condition):
    if not condition:
        raise ValueError("Invalid result package")


def unique_pairs(pairs):
    obj = dict(pairs)
    check(len(pairs) == len(obj))
    return obj


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_package(raw):
    # Bound both the central directory and member count before ZipFile parses it.
    check(22 <= len(raw) <= LIMIT and raw.startswith(b"PK\x03\x04"))
    sig, disk, origin, n, count, length, offset, comment = struct.unpack(
        "<4s4H2IH", raw[-22:]
    )
    check(
        sig == b"PK\x05\x06"
        and not (disk or origin or comment)
        and 3 <= n == count <= 8
    )
    check(length <= 4096 and offset + length == len(raw) - 22)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos = z.infolist()
        check(len(infos) == count and len(set(z.namelist())) == count)
        end = 0
        for info in infos:
            name = info.orig_filename
            check(
                name == info.filename
                and re.fullmatch(r"manifest\.(json|sha256)|image-0[0-5]\.png", name)
            )
            check(
                not (info.extra or info.comment or info.flag_bits)
                and info.header_offset == end
            )
            check(stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG))
            check(
                info.compress_type == zipfile.ZIP_STORED
                and info.file_size == info.compress_size
            )
            check(
                0 < info.file_size <= (2 * 1024**2 if name.endswith(".png") else 65536)
            )
            check(struct.unpack_from("<HH", raw, end + 26) == (len(name), 0))
            end += 30 + len(name) + info.file_size
        check(end == offset)
        body = z.read("manifest.json")
        check(z.read("manifest.sha256") == digest(body).encode())
        obj = json.loads(body.decode("utf8"), object_pairs_hook=unique_pairs)
        check(isinstance(obj, dict))
        cls = (
            MeasuredManifest
            if obj.get("schema_version") == "stitchai.gpu.2"
            else Manifest
        )
        report = cls.model_validate(obj)
        dev = getattr(report, "mode", None) == "DEVELOPMENT"
        env = report.environment
        check(
            set(env.versions)
            == {
                "torch",
                "diffusers",
                "transformers",
                "accelerate",
                "safetensors",
                "huggingface-hub",
                "Pillow",
                "psutil",
                "numpy",
            }
        )
        check(max(env.free_bytes, env.load_peak_bytes) <= env.total_bytes)
        check(len(report.items) + 2 == count)
        if not dev:
            check(report.items[0].operation == "smoke" and report.items[0].seed == 42)
        check(sum(i.reference_hash is None for i in report.items) <= 4)
        seen = set()
        seeds = set()
        images = []
        for index, item in enumerate(report.items):
            check(item.file == f"image-{index:02d}.png" and item.seed not in seeds)
            check((item.operation == "development") == dev)
            if dev:
                check(
                    1000 <= item.seed < 1028
                    and item.seed == report.items[0].seed + index
                    and report.items[0].seed % 4 == 0
                )
            else:
                check((item.operation == "smoke") == (index == 0))
            if isinstance(item, MeasuredResult):
                config = item.settings.scheduler_config
                check(
                    config.get("solver_order") == 2
                    and config.get("algorithm_type") == "dpmsolver++"
                )
                rt = item.runtime
                check(
                    set(rt.versions) == set(env.versions)
                    and max(rt.free_bytes, rt.load_peak_bytes) <= rt.total_bytes
                )
                check(item.peak_bytes <= item.reserved_bytes <= rt.total_bytes)
                check(item.session != report.run or rt == env)
            guided = item.operation in ("reference", "refinement")
            check(
                guided
                == (item.reference_hash is not None)
                == (item.settings.strength is not None)
            )
            check(not guided or item.reference_hash in seen)
            check(
                item.sha256 not in seen
                and item.peak_bytes <= getattr(item, "runtime", env).total_bytes
            )
            data = z.read(item.file)
            check(digest(data) == item.sha256 and data.endswith(b"IEND\xaeB\x60\x82"))
            # Official writer emits only RGB, non-interlaced PNGs without metadata.
            check(
                data[:8] == b"\x89PNG\r\n\x1a\n"
                and data[16:29] == struct.pack(">IIBBBBB", 768, 768, 8, 2, 0, 0, 0)
            )
            pos = 8
            chunks = []
            while pos < len(data):
                check(len(chunks) < 64)
                chunks.append(data[pos + 4 : pos + 8])
                pos += 12 + int.from_bytes(data[pos : pos + 4], "big")
            check(
                pos == len(data)
                and len(chunks) >= 3
                and chunks == [b"IHDR"] + [b"IDAT"] * (len(chunks) - 2) + [b"IEND"]
            )
            with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
                im.verify()
            with Image.open(io.BytesIO(data), formats=["PNG"]) as im:
                im.load()
                check(im.size == (768, 768) and im.mode == "RGB" and not im.is_animated)
            seeds.add(item.seed)
            seen.add(item.sha256)
            images.append(data)
    return report, images


def import_batch(store, project, raw):
    try:
        report, images = validate_package(raw)
    except Exception:
        raise HTTPException(
            422,
            "Invalid SDXL result ZIP. Check the original notebook download, manifest and hashes.",
        ) from None
    header = report.model_dump(exclude={"items"})
    imported = {}
    with store.lock, closing(sqlite3.connect(store.db)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute(
            "SELECT 1 FROM briefs WHERE id=? AND archived=0", (project,)
        ).fetchone():
            raise HTTPException(404, "Project unavailable")
        used = db.execute(
            "SELECT COALESCE(sum(length(art)),0) FROM concepts"
        ).fetchone()[0]
        count = db.execute(
            "SELECT count(*) FROM concepts WHERE owner=?", (project,)
        ).fetchone()[0]
        if used + sum(map(len, images)) > 512 * 1024**2 or count + len(images) > 128:
            raise HTTPException(507, "Artwork storage limit reached")
        for item, data in zip(report.items, images, strict=True):
            key = uuid4().hex
            parent = imported.get(item.reference_hash)
            meta = dict(
                **header,
                **item.model_dump(),
                kind="Notebook import",
                prompt=item.original,
                package_sha256=digest(raw),
                attestation="self-reported",
            )
            db.execute(
                "INSERT INTO concepts VALUES(?,?,?,?,?,?,?)",
                (
                    key,
                    project,
                    parent,
                    item.sha256,
                    json.dumps(meta),
                    time.time(),
                    data,
                ),
            )
            imported[item.sha256] = key
    return {"ids": list(imported.values()), "sha256": digest(raw)}
