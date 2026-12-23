"""Fail closed on deployment configuration. Never print an environment value."""

import os

from stitchai_api.config import Settings


def problems():
    try:
        cfg = Settings()
    except (ValueError, RuntimeError):
        return [
            "API production settings are invalid. Check issuer, storage and TLS credentials."
        ]
    if cfg.env != "production":
        return ["Production validation is disabled."]
    out = []
    if not cfg.origins or any(".invalid" in s for s in cfg.origins):
        out.append("Explicit private HTTPS origins required.")
    if cfg.endpoint != os.getenv("NEXT_PUBLIC_SUPABASE_URL"):
        out.append("Studio and API identity providers differ.")
    if not os.getenv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "").startswith(
        "sb_publishable_"
    ):
        out.append("Studio needs its publishable key.")
    if any(
        k.startswith("NEXT_PUBLIC_")
        and ("sb_secret_" in v or cfg.service_key.get_secret_value() in v)
        for k, v in os.environ.items()
    ):
        out.append(
            "Private credential in public build inputs. Stop and rotate exposed keys."
        )
    if cfg.queue in ("digitize", "staging-v040"):
        out.append("Use a dedicated release queue.")
    return out


if __name__ == "__main__":
    errors = problems()
    for msg in errors:
        print(msg)
    if errors:
        raise SystemExit(1)
    print(
        "Static inputs passed. Live authentication, tenant, storage and worker tests still required."
    )
