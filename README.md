# Ultravision

Ultravision is a personal, on-demand API for the two Corinth Canal road
crossings at Poseidonia and Isthmia. Each request fetches the current
Topvision page, discovers its live notice images, runs local Greek OCR, and
returns one road-status snapshot.

`open` and `closed` always describe whether **cars can use the road
crossing**. They never describe whether the canal is open to ships.

## Behavior

- `GET /v1/status` returns both crossings from one observation.
- Every authenticated call performs fresh upstream downloads and OCR.
- Results, history, and images are never cached or persisted.
- The number and filenames of upstream images are not assumed.
- Endpoint filenames are never treated as status evidence.
- Greek notice statements determine `open`, `closed`, or `unknown`.
- A failure for one crossing returns a partial `200` response.
- Failure to obtain any reliable crossing state returns structured `502`.
- All API responses include `Cache-Control: no-store`.

Example:

```json
{
  "result": "complete",
  "observed_at": "2026-07-26T21:10:00+03:00",
  "summary_el": "Ποσειδωνία: Ανοιχτή\nΗ γέφυρα είναι ανοιχτή\nΊσθμια: Κλειστή έως 21:30\nΗ γέφυρα θα παραμείνει κλειστή έως 21:30",
  "crossings": {
    "poseidonia": {
      "state": "open",
      "closure_window": null,
      "text_el": "Η γέφυρα είναι ανοιχτή",
      "confidence": 96.4,
      "notices": [],
      "warnings": []
    },
    "isthmia": {
      "state": "closed",
      "closure_window": {
        "starts_at": "2026-07-26T20:55:00+03:00",
        "ends_at": "2026-07-26T21:30:00+03:00"
      },
      "text_el": "Η γέφυρα θα παραμείνει κλειστή...",
      "confidence": 94.2,
      "notices": [],
      "warnings": []
    }
  }
}
```

## Run with Docker Compose

1. Copy `.env.example` to `.env`.
2. Replace `ULTRAVISION_API_TOKEN` with at least 32 random characters.
3. Start the service:

```powershell
docker compose up -d --build
docker compose ps
```

The container binds to `127.0.0.1:8000` by default so a host reverse proxy can
publish it through HTTPS. Change `ULTRAVISION_PORT` in `.env` if needed.

Test it from PowerShell:

```powershell
$token = (Get-Content -LiteralPath ".env" |
  Select-String -Pattern "^ULTRAVISION_API_TOKEN=").
  Line.Split("=", 2)[1]
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/status" -Headers $headers
```

The reverse proxy should preserve the `Authorization` header and should not
cache `/v1/status`. Do not put the token in a query string.

## Apple Shortcut

Create one shortcut named **Corinth Canal Bridges**:

1. Add a **URL** action containing `https://your-api.example/v1/status`.
2. Add **Get Contents of URL**:
   - Method: `GET`
   - Header: `Authorization`
   - Value: `Bearer YOUR_TOKEN`
3. Read the dictionary value `summary_el`.
4. Pass it to **Show Notification**, with title `Corinth Canal Bridges`.
5. In the shortcut details, enable **Show on Apple Watch**.

Running this shortcut from the iPhone or Apple Watch performs a fresh status
check.

For CarPlay, create a personal automation:

1. Choose the **CarPlay** trigger and **Connects**.
2. Add **Run Shortcut** and select **Corinth Canal Bridges**.
3. Select **Run Immediately**.

Every CarPlay reconnection intentionally performs another request and shows
another notification. There is no cooldown.

## Deploy to Google Cloud Run

Cloud Run can build the existing `Dockerfile`, expose it through managed HTTPS,
and scale the service to zero when it is idle.

Prerequisites:

- A Google Cloud project with billing enabled.
- The [Google Cloud CLI](https://cloud.google.com/sdk/docs/install), authenticated
  with `gcloud auth login`.
- A real `ULTRAVISION_API_TOKEN` in `.env`, or in the current process environment.

From the repository root, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\deploy-cloud-run.ps1 `
  -ProjectId "your-google-cloud-project-id"
```

The script defaults to the Milan region (`europe-west8`). It enables the
required APIs, grants the default build identity the narrowly scoped Cloud Run
Builder role, creates a dedicated runtime service account, stores the API token
in Secret Manager, builds the container, and deploys these conservative settings:

- 1 vCPU and 1 GiB memory
- concurrency of 1
- zero minimum and one maximum instance
- container port 8000

The Cloud Run service permits public network access so Apple Shortcuts can reach
it, while `/v1/status` remains protected by the application's bearer token. The
script prints the resulting health and status URLs. Re-running it deploys the
latest source and only creates a new secret version when the local token changes.

Cloud Run's free tier is usage-limited rather than a guarantee of a zero bill.
Review Google Cloud billing alerts before treating the deployment as unattended.

Test the deployed service with a GET request:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\test-cloud-run.ps1
```

The script always checks the public `GET /openapi.json` endpoint. If
`ULTRAVISION_API_TOKEN` is set in the current environment, it also checks the
authenticated `GET /v1/status` endpoint. Override `-BaseUrl` when testing
another Cloud Run deployment.

## Development

Install the package and tests into a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[test]"
.\.venv\Scripts\python -m pytest
```

Tesseract with the Greek `ell` language pack is required for live OCR. The
Docker image installs both automatically.

### Inspect images before OCR

Set `ULTRAVISION_OCR_DEBUG_DIR` in `.env` to save exactly what arrives from the
upstream source and what Tesseract receives:

```dotenv
ULTRAVISION_OCR_DEBUG_DIR=debug/ocr
```

Start the API normally. Pydantic Settings reads the value and passes the typed
directory through the status service into the OCR call; the OCR module never
reads environment variables directly.

After a status request, open the capture directory:

```powershell
Invoke-Item .\debug\ocr
```

Each crossing notice produces a uniquely named pair:

- `*-original.png` is the downloaded source image.
- `*-prepared.png` is the grayscale, contrasted, resized, and sharpened image
  passed to Tesseract.

The feature is disabled when `ULTRAVISION_OCR_DEBUG_DIR` is unset. Captures are
ignored by Git and may contain upstream notice text, so do not publish them.

To compare Tesseract against the unmodified source image, disable preprocessing
in `.env`:

```dotenv
ULTRAVISION_OCR_PREPROCESSING_ENABLED=false
```

Preprocessing is enabled by default. When disabled, `*-prepared.png` is the
unchanged image passed to Tesseract, making side-by-side OCR comparisons possible.
