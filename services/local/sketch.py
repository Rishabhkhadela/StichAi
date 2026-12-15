"""Owner-configured, fixed-origin inference adapter. No model imports in Studio."""

import base64
import hashlib
import http.client
import ipaddress
import json
import re
import time
from contextlib import closing, suppress
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

PRESETS = {
    "Clean outline sketch": "continuous dark contours, open interiors",
    "Flat-color artwork": "solid separated color fields",
    "Traditional ornamental design": "rhythmic ornamental curves with open spacing",
    "Floral design": "distinct petals and leaves, flowing stems",
    "Bridal design": "graceful wedding motifs with airy ornament",
    "Character patch": "expressive silhouette and a bold patch rim",
    "Monogram": "legible initials, generous open counters",
    "Decorative border": "horizontal repeating trim, even spacing",
    "Minimalist design": "simple shapes, ample negative space",
    "Custom": "clear silhouette",
}


def expand(brief, prompt):
    style = PRESETS[brief.get("preset", "Custom")]
    parts = [prompt, style, "Flat illustration, crisp boundaries, no thread texture"]
    for key in (
        "subject",
        "composition",
        "colors",
        "style",
        "symmetry",
        "background",
        "detail",
        "category",
        "application",
        "width_mm",
        "height_mm",
        "constraints",
    ):
        if brief.get(key):
            parts.append(f"{key.replace('_', ' ')} {brief[key]}")
    return ". ".join(parts)


class Endpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    endpoint: str
    token: SecretStr = Field(min_length=32, max_length=256)
    model: str = Field(pattern=r"^[\w./-]{1,100}$")
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    timeout: int = Field(300, ge=1, le=900)
    max_concepts: int = Field(4, ge=1, le=4)

    @property
    def remote(self):
        return self.endpoint.startswith("https://")

    @model_validator(mode="after")
    def validate_origin(self):
        m = re.fullmatch(r"(https?)://([0-9.]+):([1-9][0-9]{0,4})", self.endpoint)
        if not m or int(m[3]) > 65535:
            raise ValueError("Use an explicit IPv4 address and port")
        ip = ipaddress.IPv4Address(m[2])
        if self.remote:
            if not ip.is_global or ip.is_multicast or ip.is_reserved:
                raise ValueError("External inference requires public unicast HTTPS")
        elif m[2] != "127.0.0.1":
            raise ValueError("Local inference is loopback only")
        if not re.fullmatch(r"[\w.-]+", self.token.get_secret_value(), re.ASCII):
            raise ValueError("Invalid access key")
        return self


class Failure(Exception):
    pass


def call(cfg, method, path, body=None, timeout=4, limit=16384):
    transport = (
        http.client.HTTPSConnection if cfg.remote else http.client.HTTPConnection
    )
    with closing(transport(cfg.endpoint.split("//")[1], timeout=timeout)) as conn:
        conn.request(
            method,
            path,
            json.dumps(body).encode() if body else None,
            {
                "Authorization": "Bearer " + cfg.token.get_secret_value(),
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise Failure(
                {409: "busy", 422: "invalid_input"}.get(response.status, "offline")
            )
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise Failure("invalid_output")
        return json.loads(raw)


def discover(cfg):
    if cfg is None:
        return None
    if not isinstance(cfg, Endpoint):
        return dict(
            model=cfg.model,
            revision=cfg.revision,
            status="unverified",
            max_concepts=1,
            reference=False,
            remote=False,
            resource="Legacy executable",
        )
    info = dict(
        model=cfg.model,
        revision=cfg.revision,
        remote=cfg.remote,
        destination=cfg.endpoint,
        max_concepts=cfg.max_concepts,
        reference=False,
        status="offline",
    )
    try:
        h = call(cfg, "GET", "/health", timeout=2)
        if (h["model"], h["revision"]) != (cfg.model, cfg.revision):
            return {**info, "status": "model_mismatch"}
        if h["status"] in ("ready", "busy", "unavailable"):
            info.update(
                status=h["status"],
                reference=h["reference"] is True,
                resource=str(h["resource"])[:100],
            )
    except Exception:
        pass
    return info


def infer(cfg, request, seed, ref, checkpoint):
    key = "/jobs/" + uuid4().hex
    body = dict(
        prompt=request["expanded"],
        seed=seed,
        strength=request["strength"],
        model=cfg.model,
        revision=cfg.revision,
        reference=base64.b64encode(ref).decode() if ref else None,
    )
    try:
        call(cfg, "POST", key, body, timeout=checkpoint())
        while True:
            status = call(cfg, "GET", key, timeout=checkpoint())["state"]
            if status == "completed":
                result = call(
                    cfg,
                    "GET",
                    key + "/result",
                    timeout=checkpoint(),
                    limit=14 * 1024**2,
                )
                data = base64.b64decode(result["png"], validate=True)
                if (
                    hashlib.sha256(data).hexdigest() != result["hash"]
                    or result["seed"] != seed
                    or result["reference_hash"] != request["reference_hash"]
                    or result["model"] != cfg.model
                    or result["revision"] != cfg.revision
                ):
                    raise Failure("invalid_output")
                return data, result["settings"], result["metrics"]
            if status not in ("queued", "running"):
                raise Failure("inference_failed")
            time.sleep(0.3)
    finally:
        with suppress(Exception):
            call(cfg, "DELETE", key, timeout=1)
