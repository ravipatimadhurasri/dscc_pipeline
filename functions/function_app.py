import json
import logging
import os
from datetime import datetime, timezone
from functools import cache
from hashlib import sha256
from pathlib import PurePosixPath
from urllib.parse import unquote

import azure.functions as func
import httpx
from azure.core import MatchConditions
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.data.tables import TableClient
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient
from azure.storage.queue import QueueClient

app = func.FunctionApp()
http = httpx.Client(timeout=httpx.Timeout(45, connect=5))
MAX_BYTES = 4096
FIELDS = {"sepal_length", "sepal_width", "petal_length", "petal_width"}
QUEUE = "inference-requests"
PARTITION = "iris"


@cache
def credential():
    return DefaultAzureCredential()


@cache
def blobs():
    return BlobServiceClient(os.environ["BLOB_URL"], credential=credential())


@cache
def queue_client():
    return QueueClient(os.environ["QUEUE_URL"], QUEUE, credential=credential())


@cache
def table():
    return TableClient(os.environ["TABLE_URL"], "Inferences", credential=credential())


def identity(name, etag):
    return sha256(json.dumps([name, etag]).encode()).hexdigest()


def read_input(name, etag):
    client = blobs().get_blob_client("input", name)
    return client.download_blob(etag=etag, match_condition=MatchConditions.IfNotModified)


def validate(body):
    measurement = json.loads(body)
    if not isinstance(measurement, dict) or set(measurement) != FIELDS:
        raise ValueError("Expected the four Iris measurements")
    if any(type(value) not in (int, float) or not 0 < value <= 20
           for value in measurement.values()):
        raise ValueError("Measurements must be numbers greater than 0 and at most 20")
    return measurement


def write_once(blob, payload, **kwargs):
    try:
        blob.upload_blob(payload, overwrite=False, **kwargs)
    except ResourceExistsError:
        pass


@app.event_grid_trigger(arg_name="event")
def dispatcher(event: func.EventGridEvent):
    prefix = "/blobServices/default/containers/input/blobs/"
    if event.event_type != "Microsoft.Storage.BlobCreated" or not event.subject.startswith(prefix):
        return
    name = unquote(event.subject.removeprefix(prefix))
    data = event.get_json()
    etag = data["eTag"]
    size = int(data["contentLength"])
    message = {"name": name, "etag": etag, "size": size,
               "timestamp": event.event_time.isoformat()}
    try:
        if PurePosixPath(name).suffix.lower() != ".json":
            raise ValueError("Expected a JSON file")
        if not 0 < size <= MAX_BYTES:
            raise ValueError("Expected a file of 1 to 4096 bytes")
        validate(read_input(name, etag).readall())
    except (ValueError, UnicodeError) as error:
        # Stream rejected content from Azure without holding the entire blob in memory.
        key = identity(name, etag)
        source = read_input(name, etag)
        rejected = blobs().get_blob_client("rejected", f"{key}/source")
        write_once(rejected, source.chunks(), length=size)
        reason = blobs().get_blob_client("rejected", f"{key}/reason.json")
        write_once(reason, json.dumps({"fileName": name, "reason": str(error)}))
        logging.warning("Rejected input %s", name)
        return
    queue_client().send_message(json.dumps(message))


@app.queue_trigger(arg_name="message", queue_name=QUEUE, connection="PipelineQueue")
def worker(message: func.QueueMessage):
    data = json.loads(message.get_body())
    name, etag = data["name"], data["etag"]
    key = identity(name, etag)
    timestamp = datetime.fromisoformat(data["timestamp"]).astimezone(timezone.utc)
    # Azure Table Storage returns rows in ascending key order.
    ticks = timestamp.toordinal() * 86400000000 + (
        (timestamp.hour * 3600 + timestamp.minute * 60 + timestamp.second) * 1000000
        + timestamp.microsecond
    )
    row_key = f"{999999999999999999 - ticks:018d}-{key}"
    result = blobs().get_blob_client("output", f"{key}.json")
    try:
        record = json.loads(result.download_blob().readall())
    except ResourceNotFoundError:
        measurement = validate(read_input(name, etag).readall())
        response = http.post(f"{os.environ['API_URL'].rstrip('/')}/predict", json=measurement)
        response.raise_for_status()
        record = {
            "id": key, "fileName": name, "timestamp": timestamp.isoformat(),
            **response.json(),
        }
        write_once(result, json.dumps(record))
        # A concurrent worker may have written the winning result.
        record = json.loads(result.download_blob().readall())
    table().upsert_entity({"PartitionKey": PARTITION, "RowKey": row_key, **record})
    logging.info("inference_completed file=%s duration_ms=%.3f", name, record["duration_ms"])


@app.route(route="recent", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def recent(_request: func.HttpRequest):
    rows = table().query_entities("PartitionKey eq @partition",
                                 parameters={"partition": PARTITION}, results_per_page=20)
    from itertools import islice

    fields = ("id", "timestamp", "fileName", "prediction", "confidence", "model_version",
              "duration_ms")
    return func.HttpResponse(
        json.dumps([{field: row[field] for field in fields} for row in islice(rows, 20)]),
        mimetype="application/json",
    )
