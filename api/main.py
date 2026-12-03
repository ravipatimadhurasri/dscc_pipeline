import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from time import perf_counter

from fastapi import FastAPI, Request
from joblib import load
from pydantic import BaseModel, ConfigDict, Field

MODEL_VERSION = "1.0.0"
DEFAULT_MODEL = Path(__file__).resolve().parents[1] / "model" / f"model-{MODEL_VERSION}.joblib"
telemetry_enabled = bool(os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"))
if telemetry_enabled:
    from azure.monitor.opentelemetry import configure_azure_monitor

    configure_azure_monitor()

from opentelemetry import metrics  # noqa: E402

meter = metrics.get_meter(__name__)
inferences = meter.create_counter("inference.count")
latency = meter.create_histogram("inference.latency", unit="ms")


class Measurement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sepal_length: float = Field(gt=0, le=20, strict=True)
    sepal_width: float = Field(gt=0, le=20, strict=True)
    petal_length: float = Field(gt=0, le=20, strict=True)
    petal_width: float = Field(gt=0, le=20, strict=True)


@asynccontextmanager
async def startup(app: FastAPI):
    start = perf_counter()
    app.state.model, app.state.labels = load(os.getenv("MODEL_PATH", DEFAULT_MODEL))
    app.state.load_ms = (perf_counter() - start) * 1000
    app.state.lock = Lock()
    app.state.count = 0
    app.state.total_ms = 0.0
    yield


app = FastAPI(title="Iris inference", version="1.0.0", lifespan=startup)


@app.get("/health")
def health(request: Request):
    return {"status": "ok", "model_load_ms": request.app.state.load_ms}


@app.get("/version")
def version():
    return {
        "api_version": app.version,
        "model_version": MODEL_VERSION,
        "revision": os.getenv("APP_REVISION", "local"),
    }


@app.post("/predict")
def predict(measurement: Measurement, request: Request):
    state = request.app.state
    start = perf_counter()
    probabilities = state.model.predict_proba([[
        measurement.sepal_length,
        measurement.sepal_width,
        measurement.petal_length,
        measurement.petal_width,
    ]])[0]
    index = int(probabilities.argmax())
    duration = (perf_counter() - start) * 1000
    inference = {
        "prediction": state.labels[int(state.model.classes_[index])],
        "confidence": float(probabilities[index]),
        "model_version": MODEL_VERSION,
        "duration_ms": duration,
    }
    with state.lock:
        state.count += 1
        state.total_ms += duration
    inferences.add(1)
    latency.record(duration)
    return inference


@app.get("/metrics")
def get_metrics(request: Request):
    state = request.app.state
    with state.lock:
        return {
            "calls": state.count,
            "average_latency_ms": state.total_ms / state.count if state.count else 0,
        }
