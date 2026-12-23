import pytest

from scripts.private_beta_check import problems
from scripts.sew_sheets import preview, table


@pytest.fixture
def environment(monkeypatch):
    opts = {
        "ENV": "production",
        "PROVIDER": "supabase",
        "ENDPOINT": "https://project.example.org",
        "ISSUER": "https://project.example.org/auth/v1",
        "JWKS": "https://project.example.org/auth/v1/.well-known/jwks.json",
        "ORIGINS": '["https://preview.example.org"]',
        "QUEUE": "isolated1322",
        "SERVICE_KEY": "sb_secret_" + "x" * 36,
        "DATABASE_URL": "postgresql+psycopg://qa:test@localhost/db?sslmode=verify-full",
        "REDIS_URL": "rediss://qa:test@localhost/0?ssl_cert_reqs=required",
    }
    for key, value in opts.items():
        monkeypatch.setenv("STITCHAI_" + key, value)
    monkeypatch.setenv("NEXT_PUBLIC_SUPABASE_URL", opts["ENDPOINT"])
    monkeypatch.setenv(
        "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_" + "x" * 30
    )


def test_private_config(environment, monkeypatch):
    assert not problems()
    monkeypatch.setenv("NEXT_PUBLIC_BROKEN", "sb_secret_" + "x" * 36)
    assert problems() and "sb_secret_" not in str(problems())
    monkeypatch.delenv("NEXT_PUBLIC_BROKEN")
    monkeypatch.setenv("STITCHAI_ORIGINS", "[]")
    assert problems()


@pytest.mark.parametrize(
    "name",
    [
        "NEXT_PUBLIC_SUPABASE_URL",
        "STITCHAI_REDIS_URL",
        "STITCHAI_DATABASE_URL",
        "STITCHAI_SERVICE_KEY",
    ],
)
def test_private_config_rejects_mismatch(environment, monkeypatch, name):
    monkeypatch.setenv(name, "not-a-service")
    assert problems() and "not-a-service" not in str(problems())


def test_sheet_only_draws_needle_down():
    rows = [
        ("JUMP", 2, 1),
        ("STITCH", 4, 3),
        ("COLOR_CHANGE", 0, 0),
        ("STITCH", 4, 1),
        ("END", 0, 0),
    ]
    pts = [(0, 0), (2, 1), (6, 4), (6, 4), (10, 5), (10, 5)]
    svg = preview(rows, pts, [{"hex": "#011234"}, {"hex": "#455667"}])
    assert svg.count("<path") == 2 and "M6 -4L10 -5" in svg and "#455667" in svg
    assert "&lt;name&gt;" in table(["Event"], [("<name>",)])
