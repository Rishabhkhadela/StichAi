from fastapi.testclient import TestClient
from stitchai_api.main import app
def test_health():
 r=TestClient(app).get("/health"); assert r.status_code==200
 assert r.json()=={"status":"ok","service":"stitchai-api","version":"0.1.0"}
