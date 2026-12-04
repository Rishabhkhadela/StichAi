from stitchai_schemas import HealthResponse
def test_schema(): assert HealthResponse(status="ok",service="api",version="1").status=="ok"
