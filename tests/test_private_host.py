"""The package for one private Linux host, as far as it can be checked without Docker."""

import json
import os
import re
import shutil
import ssl
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from stitchai_api import backup
from stitchai_api.config import Settings
from stitchai_api.storage import Local, Supabase

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "infrastructure/private"


class Rows:
    """A database that knows some files."""

    def __init__(self, rows):
        self.rows = [list(rows), []]

    def execute(self, _):
        return self.rows.pop(0)


def stored(root, names=("a", "b", "c")):
    store, rows = Local(SimpleNamespace(root=root)), []
    for name in names:
        key, data = f"workspaces/w/{name}.bin", name.encode() * 40
        rows.append((key, store.save(key, data, "x/y"), len(data), "x/y"))
    return store, rows


def test_stored_files_come_back_from_a_copy(tmp_path):
    store, rows = stored(tmp_path / "one")
    copy = tmp_path / "copy"
    assert backup.save(Rows(rows), store, copy) == dict(files=3, copied=3, failed=0)
    # A second run goes on where the first one stopped.
    (copy / "files" / rows[1][0]).unlink()
    assert backup.save(Rows(rows), store, copy)["copied"] == 1
    assert backup.check(copy) == dict(files=3, failed=0)
    other = Local(SimpleNamespace(root=tmp_path / "two"))
    done = backup.restore(Rows(rows), other, copy)
    assert done == dict(files=3, copied=3, failed=0)
    for key, sha, size, _ in rows:
        assert sha256(other.read(key, size)).hexdigest() == sha
    assert backup.restore(Rows(rows), other, copy)["copied"] == 0


def test_a_damaged_copy_is_never_restored(tmp_path):
    store, rows = stored(tmp_path / "one")
    copy = tmp_path / "copy"
    backup.save(Rows(rows), store, copy)
    (copy / "files" / rows[0][0]).write_bytes(b"x" * rows[0][2])
    assert backup.check(copy)["failed"] == 1
    other = Local(SimpleNamespace(root=tmp_path / "two"))
    done = backup.restore(Rows(rows), other, copy)
    assert done == dict(files=3, copied=2, failed=1)
    assert not other.exists(rows[0][0])


def test_a_damaged_stored_file_is_reported_and_the_rest_is_copied(tmp_path):
    store, rows = stored(tmp_path / "one")
    store.path(rows[2][0]).write_bytes(b"changed")
    copy = tmp_path / "copy"
    assert backup.save(Rows(rows), store, copy) == dict(files=3, copied=2, failed=1)
    listed = json.loads((copy / backup.LIST).read_text())
    assert set(listed) == {rows[0][0], rows[1][0]}
    # A file that is there already is compared and never replaced.
    before = store.path(rows[2][0]).read_bytes()
    assert backup.restore(Rows(rows), store, copy)["failed"] == 1
    assert store.path(rows[2][0]).read_bytes() == before


@pytest.mark.parametrize("status, there", [(200, True), (400, False), (404, False)])
def test_a_missing_file_of_the_bucket_is_no_fault(monkeypatch, status, there):
    settings = Settings(
        provider="supabase", endpoint="https://x.supabase.co", service_key="k"
    )
    answer = httpx.Response(status, request=httpx.Request("HEAD", "https://x"))
    monkeypatch.setattr(httpx, "head", lambda *a, **k: answer)
    assert Supabase(settings).exists("a/b") is there


def service(text, name):
    found = re.search(rf"^  {name}:\n((?:    .*\n|\n)+)", text, re.M)
    assert found, name
    return found[1]


def test_only_the_gateway_listens_and_everything_has_a_limit():
    text = (ROOT / "compose.private.yaml").read_text(encoding="utf8")
    body = text.split("\nservices:\n")[1].split("\nnetworks:\n")[0]
    names = re.findall(r"^  (\w+):$", body, re.M)
    assert set(names) == {
        *("postgres", "redis", "migrate", "dispatcher"),
        *("worker", "api", "web", "gateway"),
    }
    for name in names:
        mine = service(body, name)
        assert "mem_limit:" in mine, name
        assert ("ports:" in mine) == (name == "gateway"), name
    assert "networks: [data]\n" in service(body, "postgres")
    assert "networks: [data]\n" in service(body, "redis")
    assert "data: {internal: true}" in text
    # The two files name the same services, so no setting is lost by a wrong name.
    base = (ROOT / "compose.staging.yaml").read_text(encoding="utf8")
    for name in ("migrate", "dispatcher", "worker", "api", "web"):
        assert service(base, name)
    gateway = (PRIVATE / "Caddyfile").read_text(encoding="utf8")
    assert "abort @stranger" in gateway and "{$ALLOWED_RANGES}" in gateway


def test_the_example_addresses_are_accepted_once_the_gaps_are_filled(monkeypatch):
    """The addresses of the example fit the strict rules of production."""
    for key in list(os.environ):
        if key.startswith(("STITCHAI_", "STUDIO_")):
            monkeypatch.delenv(key)
    text = (ROOT / "infrastructure/staging.env.example").read_text(encoding="utf8")
    given = dict(re.findall(r"^(STITCHAI_\w+)=(.+)$", text, re.M))
    fill = dict(YOUR_PROJECT="sample", POSTGRES_PASSWORD="pw1", REDIS_PASSWORD="pw2")
    fill |= dict(YOUR_PRIVATE_HOST="stitchai.internal")
    for key, value in given.items():
        for a, b in fill.items():
            value = value.replace(a, b)
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("STITCHAI_SERVICE_KEY", "sb_secret_" + "x" * 30)
    settings = Settings()
    assert settings.env == "production"
    assert settings.origins == ["https://stitchai.internal"]
    assert settings.database_url.get_secret_value().endswith("/certs/ca.crt")


ONLY_LOCKED = """
import re, sys
from importlib import metadata


def norm(name):
    return re.sub("[-_.]+", "-", name.lower())


locked = {norm(line.split("==")[0]) for line in open(sys.argv[1]) if "==" in line}
known = metadata.packages_distributions()


class Refuse:
    def find_spec(self, name, path=None, target=None):
        owners = {norm(n) for n in known.get(name.split(".")[0], ())}
        if owners and not owners & locked and not any("stitchai" in n for n in owners):
            raise ModuleNotFoundError(f"{name} is not in the locked list", name=name)


sys.meta_path.insert(0, Refuse())
import alembic.command, uvicorn.protocols.http.h11_impl
import celery.bin.control, celery.bin.worker, celery.concurrency.prefork
from stitchai_api import backup, main, worker

main.create_app()
worker.app.connection_for_read("rediss://:x@redis:6379/0?ssl_cert_reqs=required")
"""


def test_the_services_start_with_the_locked_packages_alone():
    """The image holds only these. The test tools bring more, which hides a gap."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("STITCHAI_")}
    env["PYTHONPATH"] = os.pathsep.join(p for p in sys.path if p)
    call = [sys.executable, "-c", ONLY_LOCKED, str(ROOT / "services/api/runtime.lock")]
    done = subprocess.run(call, env=env, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-800:]


def test_certificates_fit_their_services_and_are_never_replaced(tmp_path):
    bash = shutil.which("bash")
    if not bash or not shutil.which("openssl"):
        pytest.skip("needs bash and openssl")
    if os.name == "nt" and "system32" in bash.lower():
        pytest.skip("this bash is only an entry to Linux")
    shutil.copy(PRIVATE / "certificates.sh", tmp_path)

    def run(*args):
        call = [bash, "certificates.sh", *args]
        return subprocess.run(call, cwd=tmp_path, capture_output=True, text=True)

    assert run("no/host").returncode == 1 and not (tmp_path / "certs").exists()
    done = run("stitchai.internal")
    assert done.returncode == 0, done.stderr
    certs = tmp_path / "certs"
    for name, host in (
        ("postgres", "postgres"),
        ("redis", "redis"),
        ("gateway", "stitchai.internal"),
    ):
        # Loading fails unless key and certificate belong together.
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(certs / f"{name}.crt", certs / f"{name}.key")
        assert shake(server, certs / "ca.crt", host) is None
        assert "Hostname mismatch" in shake(server, certs / "ca.crt", "other")
    before = {p.name: p.read_bytes() for p in certs.iterdir()}
    assert run("stitchai.internal").returncode == 1
    assert {p.name: p.read_bytes() for p in certs.iterdir()} == before


def shake(server, authority, host):
    """A whole TLS greeting in memory. Returns the fault, or None."""
    client = ssl.create_default_context(cafile=authority)
    a, b, c, e = (ssl.MemoryBIO() for _ in range(4))
    one = client.wrap_bio(a, b, server_hostname=host)
    two = server.wrap_bio(c, e, server_side=True)
    try:
        for _ in range(4):
            for side, out, to in ((one, b, c), (two, e, a)):
                try:
                    side.do_handshake()
                except ssl.SSLWantReadError:
                    pass
                to.write(out.read())
    except ssl.SSLCertVerificationError as fault:
        return str(fault)
    return None if one.version() else "no connection"
