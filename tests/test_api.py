import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.core.config import Settings

ROOT = "/api/v1"


@pytest.fixture()
def http(tmp_path):
    with TestClient(
        create_app(
            Settings(
                data_dir=tmp_path,
                mode="lexical",
                generator="extractive",
                redis_url=None,
                rerank=False,
            )
        )
    ) as client:
        yield client


def issue(client):
    token = client.post(ROOT + "/sessions").json()["token"]
    return {"Authorization": "Bearer " + token}


def wait(client, auth):
    for _ in range(120):
        row = client.get(ROOT + "/documents", headers=auth).json()[0]
        if row["status"] not in ("processing", "queued"):
            return row
        time.sleep(0.05)
    pytest.fail("Worker did not finish")


def test_retrieve_cite_replace_and_delete(http):
    auth, other = issue(http), issue(http)
    assert http.get(ROOT + "/documents").status_code == 401
    doc = http.post(ROOT + "/demo", headers=auth).json()
    assert wait(http, auth)["status"] == "ready"
    path = f"{ROOT}/documents/{doc['id']}"
    pdf = path + "/pdf?version=" + doc["version"]
    question = {
        "query": "Mỗi năm nhân viên được nghỉ phép bao nhiêu ngày?",
        "document_ids": [doc["id"]],
    }
    assert http.get(pdf, headers=auth).content.startswith(b"%PDF")
    assert http.get(pdf, headers=other).status_code == 404
    assert http.delete(path, headers=other).status_code == 404
    assert http.post(ROOT + "/ask", headers=other, json=question).status_code == 404
    r = http.post(ROOT + "/ask", headers=auth, json=question)
    events = [json.loads(x) for x in r.iter_lines()]
    assert events[-1]["type"] == "final"
    final = events[-1]["data"]
    assert "12 ngày" in final["answer"] and "[1]" in final["answer"]
    assert final["sources"][0]["regions"][0]["page"] == 1
    assert final["sources"][0]["version"] == doc["version"]
    data = Path("data/handbook.pdf").read_bytes()
    replacement = http.post(
        ROOT + "/documents",
        headers=auth,
        files={"file": ("copy.pdf", data)},
        data={"replace_id": doc["id"]},
    )
    assert replacement.status_code == 202
    assert wait(http, auth)["version"] != doc["version"]
    assert http.get(pdf, headers=auth).status_code == 404
    assert http.delete(path, headers=auth).status_code == 204
    assert http.post(ROOT + "/ask", headers=auth, json=question).status_code == 404
    assert http.delete(ROOT + "/sessions/current", headers=auth).status_code == 204
    assert http.get(ROOT + "/documents", headers=auth).status_code == 401


def test_bad_pdf_and_input_limits(http):
    h = issue(http)
    for name, b in [("x.pdf", b"invalid"), ("foo.jpg", b"%PDF-1.0")]:
        assert (
            http.post(ROOT + "/documents", headers=h, files={"file": (name, b)}).status_code == 415
        )
    assert (
        http.post(
            ROOT + "/documents", headers=h, files={"file": ("../../broken.pdf", b"%PDF-1.0")}
        ).status_code
        == 202
    )
    row = wait(http, h)
    assert row["status"] == "failed" and row["name"] == "broken.pdf"
    assert (
        http.post(ROOT + "/ask", headers=h, json={"query": " ", "document_ids": ["x"]}).status_code
        == 422
    )


def test_require_known_body_size_before_spooling(http):
    auth = issue(http)
    r = http.post(ROOT + "/documents", headers=auth, content=iter([b"abc"]))
    assert r.status_code == 411
    r = http.post(ROOT + "/ask", headers={**auth, "Content-Length": "1000000"}, content=b"{}")
    assert r.status_code == 413
