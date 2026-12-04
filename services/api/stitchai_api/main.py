from fastapi import FastAPI
from stitchai_schemas import HealthResponse
app=FastAPI(title="StitchAI API",version="0.1.0",description="Foundation only; digitizing routes planned.")
@app.get("/health",response_model=HealthResponse,tags=["system"])
def health(): return HealthResponse(status="ok",service="stitchai-api",version="0.1.0")
