"""Disposable, loopback-only acceptance harness. Never imported by the deployed API."""

import json
import os
import time
from pathlib import Path
from uuid import uuid4

import jwt
import uvicorn
from benchmark_phase11 import artwork
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pale_artwork import pale
from PIL import Image, ImageDraw
from stitchai_api.config import Settings
from stitchai_api.main import create_app

if os.getenv("STITCHAI_ENV") != "test" or not os.getenv("STUDIO_BROWSER_TEST"):
    raise RuntimeError("isolated test infrastructure required")
issuer = "https://issuer.invalid/auth/v1"
s = Settings(issuer=issuer, jwks=issuer + "/.well-known/jwks.json")
assert s.provider == "local"
private = ec.generate_private_key(ec.SECP256R1())
api = create_app(s)
pub = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private.public_key()))
api.state.auth.keys.fetch_data = lambda: {
    "keys": [{**pub, "kid": "studio", "alg": "ES256", "use": "sig"}]
}
users = {x + "@test.invalid": str(uuid4()) for x in ["studio", "guest", "expired", "objects", "places", "corrections"]}
if os.getenv("STUDIO_RECOVERY_SUBJECT"):
    from uuid import UUID

    users["studio@test.invalid"] = str(UUID(os.environ["STUDIO_RECOVERY_SUBJECT"]))
auth = FastAPI()
auth.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000"],
    allow_methods=["POST"],
    allow_headers=["*"],
)


@auth.post("/token")
def login(body: dict):
    email = body.get("email")
    if email not in users or body.get("password") != os.environ["STUDIO_BROWSER_TEST"]:
        raise HTTPException(401)
    now = int(time.time())
    exp = now - 1 if email.startswith("expired") else now + 3600
    token = jwt.encode(
        dict(
            iss=issuer,
            aud="authenticated",
            iat=now - 5,
            exp=exp,
            sub=users[email],
            role="authenticated",
        ),
        private,
        algorithm="ES256",
        headers={"kid": "studio"},
    )
    return dict(
        access_token=token,
        token_type="bearer",
        expires_in=3600,
        refresh_token=str(uuid4()),
        user={
            "id": users[email],
            "email": email,
            "aud": "authenticated",
            "app_metadata": {},
            "user_metadata": {},
        },
    )


@auth.post("/logout")
def logout():
    return {}


api.mount("/auth/v1", auth)
tmp = Path(os.environ["STITCHAI_ROOT"])
tmp.mkdir(parents=True, exist_ok=True)
if os.getenv("STUDIO_PERF") == "1":
    users["studio@test.invalid"] = json.loads((tmp / "scenes.json").read_text())[
        "subject"
    ]
for name in ("single", "multi", "rounded", "corridor", "lettering", "pointed", "straight", "hole"):
    (tmp / (name + ".png")).write_bytes(artwork(name))
Image.open(tmp / "straight.png").convert("RGB").save(tmp / "straight.jpg")
# Two layers, a dot, and two marks smaller than one stitch.
k = 4
im = Image.new("RGB", (240 * k, 140 * k), "white")
pen = ImageDraw.Draw(im)
pen.rectangle([20 * k, 56 * k, 220 * k, 82 * k], fill=(30, 45, 105))
pen.line([60 * k, 14 * k, 70 * k, 126 * k], fill=(200, 150, 60), width=11 * k)
pen.ellipse([150 * k, 92 * k, 190 * k, 132 * k], fill=(190, 25, 49))
for x in (188, 228):
    pen.rectangle([x * k, 20 * k, (x + 2) * k, 22 * k], fill=(190, 25, 49))
im.resize((240, 140), Image.Resampling.LANCZOS).save(tmp / "layers.png")
(tmp / "pale.png").write_bytes(pale())
uvicorn.run(
    CORSMiddleware(
        api,
        allow_origins=["http://127.0.0.1:3000"],
        allow_headers=["*"],
        allow_methods=["*"],
    ),
    host="127.0.0.1",
    port=8000,
    access_log=False,
)
