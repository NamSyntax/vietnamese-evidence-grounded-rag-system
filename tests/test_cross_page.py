"""Real two-page reference regression. No external downloads in the test suite."""

import json
import os
import time
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.core.config import Settings


@pytest.mark.integration
def test_reference_49_through_api(tmp_path):
    corpus = os.getenv("VEGRAG_TEST_CORPUS")
    if not corpus:
        pytest.skip("Set VEGRAG_TEST_CORPUS to the pinned public benchmark directory")
    pdf = Path(corpus) / "33751-1-20201185-118672-2020-qh14.pdf"
    question = "Thời hạn cấp giấy phép môi trường đối với hồ sơ thuộc thẩm quyền của Ủy ban nhân dân cấp tỉnh là bao lâu?"
    with (
        pymupdf.open(pdf) as original,
        TestClient(
            create_app(
                Settings(
                    data_dir=tmp_path,
                    mode="lexical",
                    generator="extractive",
                    redis_url=None,
                    ocr=False,
                    rerank=False,
                )
            )
        ) as client,
    ):
        root = "/api/v1"
        token = client.post(root + "/sessions").json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        doc = None
        for end in (42, 41):
            with pymupdf.open() as excerpt:
                excerpt.insert_pdf(original, from_page=0, to_page=end - 1)
                data = excerpt.tobytes()
            r = client.post(
                root + "/documents",
                files={"file": ("pages.pdf", data)},
                data={"replace_id": doc} if doc else {},
            )
            assert r.status_code == 202
            doc = r.json()["id"]
            for _ in range(200):
                entry = client.get(root + "/documents").json()[0]
                if entry["status"] not in ("queued", "processing"):
                    break
                time.sleep(0.05)
            assert entry["pages"] == end
            body = {"query": question, "document_ids": [doc]}
            events = [json.loads(s) for s in client.post(root + "/ask", json=body).iter_lines()]
            assert events[-1]["type"] == "final"
            result = events[-1]["data"]
            if end == 42:
                assert result["status"] == "answered"
                assert (
                    "30 ngày" in result["answer"]
                    and "nhận được đầy đủ hồ sơ hợp lệ" in result["answer"]
                )
                assert {r["page"] for r in result["sources"][0]["regions"]} == {41, 42}
                url = f"{root}/documents/{doc}/pdf?version={entry['version']}"
                assert client.get(url).content == data
            else:
                assert client.get(url).status_code == 404
                assert result["status"] == "abstained" and not result["sources"]
        assert client.delete(f"{root}/documents/{doc}").status_code == 204
        assert client.post(root + "/ask", json=body).status_code == 404
