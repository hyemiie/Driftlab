import uvicorn
from fastapi import APIRouter, Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session
from driftwatch.api.projects import project_router
from driftwatch.api.batches import router as batch_router
from driftwatch.db.session import get_db
from driftwatch.api import api, auth, reference
from driftwatch.api.monitoring import router as monitoring_router
from driftwatch.api.keys import router as keys_router
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Driftwatch")

health_router = APIRouter(prefix="/api/v1", tags=["main"])


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@health_router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


app.include_router(health_router)
app.include_router(project_router)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(reference.router, prefix="/api/v1")
app.include_router(batch_router, prefix="/api/v1")
app.include_router(api.router)
app.include_router(monitoring_router, prefix="/api/v1")
app.include_router(keys_router, prefix="/api/v1")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
