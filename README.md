# Iris inference on Azure

Event-driven Iris species classification on Azure. One JSON file contains four measurements in centimetres. The API returns a species, confidence, model version and inference duration.

## Contributors

- [Madhurasri Ravipati](https://github.com/ravipatimadhurasri) deployed the Azure services, tested the live pipeline, monitored costs and prepared the submission materials.
- [Nitish Kumar BALDIREDDY](https://github.com/Baldireddy) built the FastAPI endpoints, dispatcher, queue worker and dashboard.
- [Aravind Kumar GUTHA](https://github.com/GuthaAravind) wrote the API tests, built the Docker image and configured continuous integration.
- [Kishore Kora VENKATESULU](https://github.com/Kishore12112003) documented the dataset, trained the classifier and evaluated it against the baseline.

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


## Live environment

[Dashboard](https://stirisg6ybnxk65myho.z28.web.core.windows.net/) Â· [Latest predictions](https://func-iris-g6ybnxk65myho.azurewebsites.net/api/recent) Â· [API version](https://api-iris.yellowfield-380c7dab.francecentral.azurecontainerapps.io/version)

![Live Iris dashboard after valid uploads](docs/evidence/dashboard.png)

## Reproduce the deployment

1. Use the team's Azure for Students integration subscription. Check its allowed regions and supported Flex Consumption locations. The Iris resources run in France Central. Preserve the existing EUR 20 project budget with actual-spend thresholds of 20%, 50% and 80%.
2. Run CI to build and publish a public GHCR image. The checked-in ARM template bootstraps the tested Iris image. For a different subscription or project, substitute the image, resource names and public endpoints in the templates and dashboard script before deployment.
3. From Bash at the repository root, set `ALERT_EMAIL` to the approved recipient and run `bash infra/deploy.sh` with Azure CLI signed in. The script deploys the monitored storage, API and functions, assigns the app's three storage roles, publishes the website, and connects Event Grid once the dispatcher is available. See the [foundation](infra/iris-foundation.json) and [monitoring rule](infra/monitoring.json).
4. For continuous deployment, configure a user-assigned identity, `id-github-iris`, trusted by issuer `https://token.actions.githubusercontent.com` with audience `api://AzureADTokenExchange` and subject `repo:ravipatimadhurasri@270422351/dscc_pipeline@1482679648:environment:production`. Its Contributor role is scoped to `rg-projet-iris`. The GitHub production environment requires owner approval and permits deployment from main. Set the six `AZURE_*` identifiers/names referenced in the workflow and workflow switch `DEPLOY_ENABLED=true`. No client secret is needed.
5. A successful CI run on a push to main publishes the version and commit tags. Approve the protected deployment and compare the SHA in `GET /version` with the triggering commit. The deploy job updates the API and functions. Publish changed static assets using the two blob uploads in the setup script.
6. Upload `examples/valid.json` to the private input container under a unique filename. The worker persists an output blob and an inference row. The site fetches the latest 20 rows every 30 seconds.

```bash
curl -fsS -H 'Content-Type: application/json' --data-binary @examples/valid.json \
  https://api-iris.yellowfield-380c7dab.francecentral.azurecontainerapps.io/predict
```

## Message contract and duplicate delivery

An example BlobCreated event fragment follows. Azure supplies the exact ETag and content length.

```json
{"eventType":"Microsoft.Storage.BlobCreated","subject":"/blobServices/default/containers/input/blobs/example.json","eventTime":"2026-12-04T10:00:00Z","data":{"eTag":"0x8EXAMPLE","contentLength":77}}
```

The dispatcher enqueues `{"name":"example.json","etag":"0x8EXAMPLE","size":77,"timestamp":"2026-12-04T10:00:00+00:00"}`. The worker conditions the blob read on its ETag. It hashes filename and ETag, creates the output once, rereads the winning output, and upserts the result into Table Storage. Concurrent workers may both make an HTTP call, but converge on the first persisted result.

## Subscription constraints

| Constraint | Project choice |
|---|---|
| Student subscription restricts deployment regions | France Central was allowed and the Flex Consumption app was provisioned there. |
| The integration subscription already has a Cosmos DB Free Tier account | Used the permitted Table Storage fallback in the Iris storage account. |
| Device-code login was restricted by the school tenant | The standard interactive Azure CLI login succeeded in Chrome. |
| Cloud Shell session files were ephemeral | Published the function package from the authenticated local CLI. |
| Dedicated registry would add standing cost | Used a public GHCR package. |

## Live verification

- The valid dashboard sample completed in about 8.6 seconds from the blob event timestamp to the worker completion trace. The prediction was setosa with 98.1% confidence. Model inference alone took 3.50 ms.
- The invalid sample produced a rejection reason. The malformed message was found in the poison queue after the configured five attempts. The telemetry query recorded five failed worker requests. [Failure evidence](docs/evidence/negative-results.json)
- The API scaled to zero replicas when idle. Application Insights recorded both custom metrics. The alert fired on 4 December at 10:20 UTC. The action group has email delivery configured. [Alert evidence](docs/evidence/alerts.json)
- The workspace cap was 0.2 GB/day. The static website origin was the sole allowed CORS origin on the functions. [Interim cost report](docs/cost-report.pdf)

## Monitoring queries

Run the following queries in the Log Analytics workspace `log-iris`. Each image renders the query and the returned Azure data at the indicated collection time.

### Completed inferences per hour

```kusto
AppTraces
| where Message startswith 'inference_completed file='
| summarize Completed=count() by bin(TimeGenerated,1h)
| order by TimeGenerated asc
```

![Completed inferences per hour](docs/evidence/hourly.png)

### Five slowest files

```kusto
AppTraces
| parse Message with 'inference_completed file=' FileName ' duration_ms=' Duration:real
| where isnotnull(Duration)
| top 5 by Duration desc
| project TimeGenerated, FileName, Duration
```

![Five slowest files](docs/evidence/slowest.png)

### HTTP responses and function failures

```kusto
AppRequests
| where Name in ('recent','worker','dispatcher') or Url endswith '/predict'
| summarize Requests=count() by Name, ResultCode, Success
| order by Requests desc
```

![HTTP responses and function failures](docs/evidence/responses.png)

## Submission materials

The [walkthrough](docs/evidence-walkthrough.mp4) includes the recorded upload sequence, dashboard, rejection handling and fired alert. The [deployment run](https://github.com/ravipatimadhurasri/dscc_pipeline/actions/runs/47314453684) completed successfully on attempt 2. The live API reported the approved commit `f1454ab`, and the redeployed recent-results function returned three predictions. The [defence outline](docs/defence.md) includes timing and discussion prompts.

The [team time log](docs/time-log.md) lists Madhurasri Ravipati, Nitish Kumar BALDIREDDY, Aravind Kumar GUTHA, and Kishore Kora VENKATESULU. Each member reported 15 hours across 15 days. Madhurasri handled all Azure work using her student credits. The day-15 cost comparison and post-defence cleanup evidence are future observations.
