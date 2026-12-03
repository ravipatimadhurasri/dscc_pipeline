# Iris inference on Azure

Capstone starter for an event-driven Iris species classifier. One JSON file contains four measurements in centimetres. The API returns a species, confidence, model version and inference duration.

```mermaid
flowchart LR
    A[Blob input] --> B[Event Grid dispatcher]
    B -->|invalid| C[Blob rejected]
    B -->|valid| D[Storage Queue]
    D --> E[Function worker]
    D -->|five failed attempts| F[Poison queue]
    E --> G[FastAPI on Container Apps]
    E --> H[Blob output]
    E --> I[Table Storage]
    I --> J[Recent results function]
    J --> K[Static dashboard]
```

## Train and test locally

Use Python 3.12. The training script uses the corrected Iris data bundled with scikit-learn, attributed to Fisher through the [UCI Iris dataset](https://archive.ics.uci.edu/dataset/53/iris) under CC BY 4.0. It uses a stratified 80/20 split with seed 42, standardizes the four measurements and fits logistic regression. It compares test accuracy and macro F1 with a majority-class baseline.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements.txt pytest==8.4.2 httpx==0.28.1 ruff==0.14.6
.\.venv\Scripts\python.exe model/train.py
.\.venv\Scripts\python.exe -m ruff check api model functions
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

Run the following from a second terminal.

```powershell
curl.exe -fsS http://localhost:8000/health
curl.exe -fsS -H "Content-Type: application/json" --data-binary "@examples/valid.json" http://localhost:8000/predict
curl.exe -sS -H "Content-Type: application/json" --data-binary "@examples/invalid.json" http://localhost:8000/predict
```

On the 30 held-out examples, model 1.0.0 reached 93.3% accuracy and 0.933 macro F1. The majority-class baseline reached 33.3% accuracy and 0.167 macro F1. The artifact is 1,057 bytes. Median single-row inference took 0.284 ms on the local Windows CPU, measured over 100 calls. This measurement excludes HTTP latency and model loading.

Training writes `model/model-1.0.0.joblib` and `model/evaluation.json`. Build from the repository root with `docker build -f api/Dockerfile -t iris-api:local .`.

## Azure setup and evidence

1. Have the team designate one Azure for Students integration subscription. Use the brief's region checks to record the allowed regions, Flex Consumption availability and chosen region. Check Cosmos DB Free Tier capacity. This starter implements the brief's Table Storage fallback. Record the applicable subscription restriction if using it in the submission.
2. Create and tag the project resource group with `projet=dscc` and `equipe=<team>`. Set the $25 budget and notifications at 20%, 50% and 80% before uploading test traffic.
3. Provision a Standard LRS storage account with versioning, containers `input`, `output`, `rejected`, `models`, queue `inference-requests`, table `Inferences` and static website hosting. Use unique input filenames so a later upload cannot replace the ETag before its event is processed.
4. Create the Log Analytics workspace with the 0.2 GB/day cap, workspace-based Application Insights, one Container Apps environment and a Container App with external port 8000, 0.25 vCPU, 0.5 GiB, zero to two replicas and readiness/liveness probes on `/health`. Initially publish a GHCR image and make the package public so Azure can pull it. Set the API's `APPLICATIONINSIGHTS_CONNECTION_STRING` through Azure configuration.
5. Provision one Python 3.12 Flex Consumption Function App with 512 MB and Application Insights. Enable its system-assigned identity. The owner grants that identity Storage Blob Data Owner, Storage Queue Data Contributor and Storage Table Data Contributor on project storage. Set `BLOB_URL`, `QUEUE_URL`, `TABLE_URL` to the corresponding account service origins, `PipelineQueue__queueServiceUri` to the queue origin and `API_URL` to the Container App origin. Keep the Function App's host storage configuration in Azure.
6. Replace `REPLACE_WITH_FUNCTION_ORIGIN` in the dashboard script with the HTTPS Function App origin. Upload the two web files to the static website container and allow that exact website origin in Function App CORS.
7. For the public-repository workflow, create the `production` environment with a required reviewer. The owner configures the GitHub user-assigned managed identity with federated subject `repo:OWNER/REPOSITORY:environment:production`, issuer `https://token.actions.githubusercontent.com` and audience `api://AzureADTokenExchange`. Scope Contributor to the project group. Set the `AZURE_*` GitHub variables referenced in the workflow. Enable deployments with the repository variable `DEPLOY_ENABLED=true` when the initial infrastructure is ready.
8. After deploying Functions, create the Event Grid subscription targeting `dispatcher` with event type `Microsoft.Storage.BlobCreated` and subject prefix `/blobServices/default/containers/input/`. Upload the two examples. Verify a result, a rejection reason and automatic dashboard refresh. For a poison scenario, enqueue one message with a missing blob in the project queue and record its move after five failed attempts.
9. Use the three queries in `docs/observability.kql`, capture their results, and configure an Application Insights alert for prediction failures or latency with an email action group. Record the fired alert and check scale-to-zero after traffic stops.
10. Record actual tagged costs on day 15 and compare them with the estimate. Capture the deployment, uploads, dashboard and monitoring in the five-minute recording. Keep the team time log as work happens. After the defence, obtain approval from the subscription owner before deleting the project group and capture cleanup evidence.

The dispatcher publishes JSON such as `{"name":"valid.json","etag":"0x8EXAMPLE","size":76,"timestamp":"2026-12-03T12:00:00+00:00"}`. The corresponding Event Grid fields are `eventType=Microsoft.Storage.BlobCreated`, `subject=/blobServices/default/containers/input/blobs/valid.json`, `eventTime` and `data.eTag` / `data.contentLength`.

The worker keys output blobs by a hash of the filename and ETag, uses the committed blob as the source for metadata and upserts the result into Table Storage. A concurrent duplicate can call inference twice before the first result is written. Both executions converge on the first persisted result.

## Submission status

Model training, Ruff and four API tests passed locally on Windows with Python 3.13. The container targets Python 3.12. Its image build, Azure provisioning commands, subscription validation, deployed integration tests, screenshots, cost report, team time log and recordings are pending.
