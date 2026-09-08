import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.live import router as live_router

from app.api import fires
from app.api.map import router as map_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

app = FastAPI(title="Fire Detection API")

# Allows your frontend (running on a different port, e.g. localhost:3000)
# to call this API from the browser. Tighten this before deploying publicly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(fires.router, prefix="/api")
app.include_router(map_router)
app.include_router(live_router)

@app.get("/")
def root():
    return {"status": "ok", "service": "fire-detection-api"}