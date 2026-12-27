# API v1

The browser and [CLI](../main.py) call the same HTTP routes. The server ships [interactive docs](http://127.0.0.1:8000/docs) and [OpenAPI JSON](http://127.0.0.1:8000/openapi.json).

| Method | Route under `/api/v1` | Contract |
|---|---|---|
| GET | `/health` | Liveness, retrieval mode and generator. No model loading. |
| POST | `/sessions` | 201 and a new opaque token. |
| GET | `/documents` | Session documents, versions, states, warnings, OCR pages and errors. |
| POST | `/demo` | 202 and the queued handbook. |
| POST | `/documents` | Multipart `file` and optional `replace_id`. Returns 202. |
| GET | `/documents/{id}/pdf?version={uuid}` | The authorized active version, served inline. |
| DELETE | `/documents/{id}` | Revoke the document and request cleanup. |
| POST | `/ask` | A JSON question. Returns newline-delimited JSON events. |
| DELETE | `/sessions/current` | Revoke the session and all its documents. |

Except for liveness and session creation, these routes require `Authorization: Bearer <token>`. The upload and question endpoints require Content-Length. Use the ID and version from a fresh document listing. Wait through `queued` and `processing`. Read warnings on `partial`. A failed replacement can leave the previous active version available with a warning. A missing session yields 401. A missing, revoked or foreign document yields 404. A busy worker or exceeded quota can return 409. Invalid requests may receive 411, 413, 415 or 422. Deletion returns 204 after cleanup or 202 with `X-Cleanup: pending` if the worker must retry.

## Example client

Run the local server, then execute the following with the project Python environment.

```python
import json
import time

import httpx

with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", timeout=180) as client:
    token = client.post("sessions").raise_for_status().json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    try:
        client.post("demo").raise_for_status()
        for _ in range(120):
            doc = client.get("documents").raise_for_status().json()[0]
            if doc["status"] in {"ready", "partial"}:
                break
            if doc["status"] == "failed":
                raise RuntimeError(doc["error"])
            time.sleep(0.5)
        else:
            raise TimeoutError("Ingestion did not finish")
        body = {"query": "Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?",
                "document_ids": [doc["id"]], "history": []}
        with client.stream("POST", "ask", json=body) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                event = json.loads(line)
                if event["type"] == "error":
                    raise RuntimeError(event["message"])
                if event["type"] == "final":
                    print(event["data"]["answer"])
                    for source in event["data"]["sources"]:
                        print(source["name"], source["regions"][0]["page"])
                    break
            else:
                raise RuntimeError("Incomplete answer")
    finally:
        client.delete("sessions/current").raise_for_status()
```

A question includes one or more document IDs. Optional `history` contains up to six objects with `role` (user or assistant) and `content`. Keep history scoped to the same documents. Only user text can provide hints.

## Stream contract

Consume one JSON object per line with media type `application/x-ndjson`. A cache hit can emit only `final`. Progress and checked content events carry a string `data`. A final event carries `data.answer`, `data.status`, `data.sources` and `data.trace`. The possible statuses are `answered`, `partial`, `abstained`, `clarify` and `conflict`. Final text includes the entire answer. Replace accumulated content with it rather than appending it.

The marker `[1]` maps to `sources` entry with integer `id=1`. A source supplies `document_id`, `version`, `name`, `heading`, `text` and `regions`. Each region has `page`, normalized `rect`, optional printed `label` and an `ocr` flag. Fetch that version using the session token. Reject stale sources if the PDF is no longer active.

An event of type `error` carries a `message` and terminates the stream. Discard unfinished responses, including disconnected streams without a final event. Use an abort signal or close the stream to stop waiting.
