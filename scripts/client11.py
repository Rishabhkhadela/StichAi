"""Run with STITCHAI_TOKEN and a local PNG/JPEG path. No server secrets required."""

import os
import sys
import time
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import httpx


def main():
    data = Path(sys.argv[1]).read_bytes()
    base = os.environ.get("STITCHAI_API", "http://127.0.0.1:8000/api/v1")
    with httpx.Client(
        base_url=base,
        headers={"Authorization": "Bearer " + os.environ["STITCHAI_TOKEN"]},
        timeout=30,
    ) as c:

        def post(path, **kw):
            return c.post(path, **kw).raise_for_status().json()

        w = post("workspaces", json={"name": "Studio"})
        p = post("projects", json={"name": "Sample", "workspace_id": w["id"]})
        root = "projects/" + p["id"]
        src = post(
            root + "/uploads",
            content=data,
            headers={
                "Content-Type": "image/png"
                if data.startswith(b"\x89PNG")
                else "image/jpeg"
            },
        )
        assert sha256(data).hexdigest() == src["sha256"]
        v = post(
            root + "/versions",
            json={"source_id": src["id"], "config": {"width_mm": 30}},
        )
        j = post(
            "jobs",
            json={"version_id": v["id"], "export": True},
            headers={"Idempotency-Key": str(uuid4())},
        )
        path = "jobs/" + j["id"]
        for _ in range(600):
            j = c.get(path).raise_for_status().json()
            print(j["id"], j["state"], j["stage"], j["progress"])
            if j["state"] == "SUCCEEDED":
                break
            if j["state"] in ("CANCELLED", "FAILED"):
                raise SystemExit(j["error"])
            time.sleep(1)
        else:
            raise TimeoutError(j["id"])
        print(c.get(path + "/results").raise_for_status().json())
        out = Path(j["id"])
        out.mkdir()
        for a in c.get(path + "/artifacts").raise_for_status().json():
            name = a["name"]
            if Path(name).name != name:
                raise ValueError("invalid artifact name")
            b = c.get("artifacts/" + a["id"] + "/download").raise_for_status().content
            if sha256(b).hexdigest() != a["sha256"]:
                raise ValueError("checksum mismatch")
            (out / name).write_bytes(b)


if __name__ == "__main__":
    main()
