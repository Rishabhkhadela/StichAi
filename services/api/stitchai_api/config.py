import os
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qs, urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveInt,
    SecretStr,
    model_serializer,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

ENGINE = "0.10.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STITCHAI_", hide_input_in_errors=True)
    env: Literal["development", "production", "test"] = "development"
    host: str = "127.0.0.1"
    port: PositiveInt = 8000
    database_url: SecretStr = SecretStr("postgresql+psycopg://stitch@localhost/stitch")
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    queue: str = Field("digitize", pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    issuer: str = ""
    audience: str = Field(default="authenticated", min_length=1)
    jwks: str = ""
    provider: Literal["local", "supabase"] = "local"
    root: Path = Path(".private")
    endpoint: str = ""
    bucket: str = Field("private", pattern=r"^[a-zA-Z0-9_-]+$")
    service_key: SecretStr = SecretStr("")
    max_upload_bytes: PositiveInt = 10485760
    max_side: PositiveInt = 4096
    max_pixels: PositiveInt = 16000000
    regions: PositiveInt = 64
    compact_regions: bool = False
    edges: PositiveInt = 50000
    vertices: PositiveInt = 20000
    stitches: int = Field(100000, ge=10, le=100000)
    records: int = Field(200000, ge=1, le=200000)
    events: int = Field(200000, ge=1, le=200000)
    preview: PositiveInt = 1024
    artifact_bytes: PositiveInt = 33554432
    temp_bytes: PositiveInt = 134217728
    # Private folder on the worker for finished readings of artwork, so that a changed
    # version does not read the same picture again. Without a folder nothing is kept.
    readings: Path | None = None
    readings_mib: int = Field(512, ge=16, le=65536)
    readings_days: int = Field(1, ge=1, le=30)
    concurrency: PositiveInt = 1
    timeout: PositiveInt = 180
    active: PositiveInt = 2
    queued: PositiveInt = 12
    # The two above hold for one person, these for everyone together. Without
    # `service_active`, the number of workers is the only bound.
    service_active: PositiveInt | None = None
    service_queued: int = Field(100, ge=1, le=500)
    large_active: PositiveInt = 1
    origins: list[str] = []
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    download_expiry: PositiveInt = 60
    requests_per_minute: PositiveInt = 60
    reads_per_minute: PositiveInt = 600
    ingress_per_minute: PositiveInt = 2400
    worker_memory_kib: int = Field(786432, ge=131072, le=8388608)
    # Memory for all jobs of one worker container. Without it, the limit of the
    # container or the memory of the computer decides.
    memory_budget_mib: PositiveInt | None = None
    upload_slots: int = Field(2, ge=1, le=16)
    # Controller test files are for qualified operators. A deployment turns them on.
    experimental: bool = False

    @model_validator(mode="after")
    def check(self):
        for raw in [*self.origins, self.issuer, self.endpoint]:
            if not raw:
                continue
            u = urlsplit(raw)
            if (
                not u.hostname
                or u.username is not None
                or u.password is not None
                or u.query
                or u.fragment
                or any(c.isspace() for c in raw)
                or chr(92) in raw
                or u.path not in (("/auth/v1", "") if raw == self.issuer else ("",))
            ):
                raise ValueError("expected a trusted origin or issuer")
        if any(
            not o.startswith(("https://", "http://localhost:")) or "*" in o
            for o in self.origins
        ):
            raise ValueError("explicit origins required")
        if self.env == "production" and not self.issuer:
            raise ValueError("issuer required")
        if self.provider == "supabase" and (
            not self.endpoint.startswith("https://")
            or not self.service_key.get_secret_value()
        ):
            raise ValueError("storage endpoint and key required")
        if self.issuer or self.jwks or self.env == "production":
            if (
                not self.issuer.startswith("https://")
                or self.jwks != self.issuer + "/.well-known/jwks.json"
            ):
                raise ValueError("trusted HTTPS issuer and matching JWKS required")
        if self.env == "production":
            db = urlsplit(self.database_url.get_secret_value())
            broker = urlsplit(self.redis_url.get_secret_value())
            if (
                os.getenv("STUDIO_BROWSER_TEST")
                or os.getenv("STUDIO_PERF")
                or self.issuer != self.endpoint + "/auth/v1"
                or self.audience != "authenticated"
                or self.endpoint.endswith(".invalid")
                or "your_project" in self.endpoint.lower()
                or not self.service_key.get_secret_value().startswith("sb_secret_")
                or len(self.service_key.get_secret_value()) < 32
                or db.scheme != "postgresql+psycopg"
                or not db.hostname
                or parse_qs(db.query).get("sslmode") != ["verify-full"]
                or broker.scheme != "rediss"
                or not broker.hostname
                or parse_qs(broker.query).get("ssl_cert_reqs") != ["required"]
            ):
                raise ValueError(
                    "production requires matched hosted identity, private storage and verified TLS services"
                )
            if (
                self.provider != "supabase"
                or any(
                    not urlsplit(x.get_secret_value()).password
                    for x in (self.database_url, self.redis_url)
                )
                or any(not o.startswith("https://") for o in self.origins)
            ):
                raise ValueError(
                    "private hosted storage, HTTPS origins and explicit service credentials required"
                )
        return self


# Settings added after the first saved versions, with the value that means "unused".
LATER: dict = dict(
    controller=None,
    interpretation="regions",
    artwork=None,
    crop=None,
    exclude=[],
    cloth_rgb=None,
    surroundings_rgb=None,
    areas=[],
    shades="few",
    object_revisions=[],
    visits=None,
)
Tone = Annotated[int, Field(ge=0, le=255)]
Pixel = Annotated[float, Field(ge=-1, le=65536)]


class Area(BaseModel):
    """A part of the picture that a person marked as artwork or as bare cloth."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    kind: Literal["artwork", "cloth"]
    points: list[tuple[Pixel, Pixel]] = Field(min_length=3, max_length=400)


class Design(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    schema_version: Literal[1] = 1
    width_mm: float = Field(30, ge=1, le=400)
    max_colors: int = Field(8, ge=1, le=16)
    merge_delta: float = Field(0, ge=0, le=10)
    bounds: Literal["artwork", "canvas"] = "artwork"
    strategy: Literal["auto", "running", "satin", "tatami"] = "auto"
    running_max_mm: float = Field(0.9, ge=0.5, le=1)
    satin_max_mm: float = Field(6, ge=1, le=7)
    running_length: float = Field(2.5, ge=0.5, le=4)
    satin_spacing: float = Field(0.4, ge=0.3, le=0.8)
    tatami_angle: float = Field(0, ge=0, lt=180)
    underlays: list[Literal["NONE", "CENTER_WALK", "EDGE_WALK", "ZIGZAG", "TATAMI"]] = (
        Field(default=["NONE"], max_length=4, min_length=1)
    )
    compensation_mm: float = Field(0, ge=0, le=1)
    optimized: bool = True
    machine: Literal["strict-dst"] = "strict-dst"
    # Test file for one controller, beside the strict check. Never a qualified export.
    controller: (
        Literal["brother-pr1050x-j5", "brother-pr1050x-j8", "melco-summit-j4"] | None
    ) = None
    hoop_width: float = Field(100, ge=1, le=500)
    hoop_height: float = Field(100, ge=1, le=500)
    size: int = Field(384, ge=128, le=1536)
    fabric: Literal["linen", "plain", "dark", "denim"] = "linen"
    # "regions" traces flat color areas. "objects" reads lines, fills and layers.
    # "auto" keeps a complete region result and tries objects otherwise.
    interpretation: Literal["regions", "objects", "auto"] = "regions"
    artwork: int | None = Field(None, ge=0, le=15)
    crop: tuple[int, int, int, int] | None = None
    exclude: list[tuple[int, int, int, int]] = Field(default=[], max_length=8)
    # Colors of the picture as red, green, blue: bare cloth, and the wall or table
    # around a photographed cloth. None lets the object reading find them.
    cloth_rgb: tuple[Tone, Tone, Tone] | None = None
    surroundings_rgb: tuple[Tone, Tone, Tone] | None = None
    # Outlines in pixels of the picture. They overrule the reading.
    areas: list[Area] = Field(default=[], max_length=64)
    # "close" keeps light and dark shades of one color as threads of their own.
    shades: Literal["few", "close"] = "few"
    object_revisions: list[dict] = Field(default=[], max_length=200)
    # Search a thread order with more stops that this machine setting can carry. The
    # result is only offered. The owner decides about the added stops.
    visits: Literal["brother-pr1050x-j5", "brother-pr1050x-j8"] | None = None

    @model_serializer(mode="wrap")
    def compact(self, handler):
        # Versions saved before these fields existed must keep their exact hash.
        out = handler(self)
        for key, empty in LATER.items():
            if key in out and out[key] == empty:
                del out[key]
        return out

    @model_validator(mode="after")
    def layers(self):
        if len(set(self.underlays)) != len(self.underlays) or (
            "NONE" in self.underlays and len(self.underlays) > 1
        ):
            raise ValueError("invalid layers")
        return self


class Problem(Exception):
    def __init__(self, code, status=422, detail=None):
        # `detail` is a short plain sentence for the person who sent the request.
        self.code, self.status, self.detail = code, status, detail
        super().__init__(code)
