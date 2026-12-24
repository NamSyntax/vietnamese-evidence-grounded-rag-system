"""Reproduce the PDF and BM25 pilot for commit 07ce38a. Run with PYTHONPATH=. from the project root."""

import argparse
import csv
import hashlib
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.request import urlopen

import duckdb
import pymupdf

HF = "https://huggingface.co/datasets/NamSyntax/Vietnamese-Legal-QA-RAG/resolve/c07a3f1f812738bcf40b7ad4d709be9d174b19f6/data/"
GOV = "https://datafiles.chinhphu.vn/cpp/files/vbpq/"
CB = "https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2020/"
FILES = {
    "data.parquet": (
        HF + "train-00000-of-00001.parquet",
        "b1e6f22ef9706f8cf11c073a1c8a9a7a992125c9ba3e02cb48a1d1ade73e2971",
    ),
    "72.signed.pdf": (
        GOV + "2021/02/72.signed.pdf",
        "7ae84f135c67f2ccab442bb12d7011b8d00b62dfe7055d68e3179bfd1a2f9614",
    ),
    "59.signed.pdf": (
        GOV + "2020/07/59.signed.pdf",
        "f976142056c3f5b3b96198507834ab47138faaaa45ed4a399c44664ca959af41",
    ),
    "59tiep.pdf": (
        GOV + "2020/07/59tiep.pdf",
        "96e4d601a5fc8bba803169deb4a0d9b37a022c21cff0de1c7bf37fc1d68bdb81",
    ),
}
for folder, name, digest in [
    (
        "6/31674/",
        "31830-1-2020713-71459-2020-qh14.pdf",
        "9a322254a903d24e55b83c11b38d6f7ea26efa9f467578f1b27eedaad4c88498",
    ),
    (
        "6/31674/",
        "31833-1-2020715-71659-2020-qh14.pdf",
        "ed316e996f5c8cd1664e65df33c38d377339b451e016f364ee7b1d244adb7766",
    ),
    (
        "11/32703/",
        "33751-1-20201185-118672-2020-qh14.pdf",
        "2254ce1fa475bcce0c565f18e25d7ad18dd2fe15a170ef907935498eb4969a70",
    ),
    (
        "11/32703/",
        "33754-1-20201187-118872-2020-qh14.pdf",
        "a026d3175634d20300e794da652092b3fb83b7d9b8775b8ddc41101f65ef6b46",
    ),
]:
    FILES[name] = (CB + folder + name, digest)


def inputs(root):
    root.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in FILES.items():
        target = root / name
        if target.exists():
            data = target.read_bytes()
        else:
            with urlopen(url, timeout=90) as src:
                data = src.read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Input differs from the research snapshot: {name}")
        if not target.exists():
            target.write_bytes(data)


def norm(text):
    text = unicodedata.normalize("NFC", text).casefold()
    text = re.sub(r"\[chunk\s+\d+\]:?", " ", text)
    return " ".join(re.findall(r"\w+", text))


def deheader(text):
    return "\n".join(
        line
        for line in text.splitlines()
        if not re.fullmatch(r"(?:\d+|CÔNG BÁO/Số \d+ \+ \d+/Ngày [0-9-]+)", line.strip())
    )


def load(root):
    # These two modules belong to the April snapshot, not the v1 benchmark runner.
    from src.ingestion.pdf_loader import PDFIngestionPipeline
    from src.utils.nlp_utils import clean_vietnamese_text

    pipeline = PDFIngestionPipeline()
    joined = []
    parts, pages, orig, cleaned, articles, prefixes = [], [], [], [], [], []
    for name in FILES:
        if not name.endswith(".pdf"):
            continue
        path = root / name
        docs = pipeline.process_pdf(str(path))
        texts = [doc.metadata["original_text"] for doc in docs]
        with pymupdf.open(path) as pdf:
            body = [deheader(page.get_text()) for page in pdf]
        print(
            name,
            "pages/chunked/chunks/over1000/header/max",
            len(body),
            len({d.metadata["page"] for d in docs}),
            len(texts),
            sum(len(t) > 1000 for t in texts),
            sum("CÔNG BÁO/" in t for t in texts),
            max(map(len, texts), default=0),
        )
        if not name.startswith("3"):
            continue
        orig.extend(texts)
        body_text = "\n".join(body)
        parts.append(body_text)
        joined.extend(pipeline._hybrid_structural_chunking(clean_vietnamese_text(body_text)))
        pages.extend(body)
        for p in body:
            cleaned.extend(pipeline._hybrid_structural_chunking(clean_vietnamese_text(p)))
        # Controlled comparison only. Do not treat this regex as a production parser.
        sections = re.split(r"(?m)(?=^Điều \d+\.)", body_text)
        print("  article markers", len(sections) - 1)
        for section in sections:
            title = section.split("\n", 1)[0] if section.startswith("Điều ") else ""
            for chunk in pipeline._hybrid_structural_chunking(clean_vietnamese_text(section)):
                articles.append(chunk)
                prefixes.append(title if not chunk.startswith(title.strip()) else "")
    return parts, pages, orig, cleaned, joined, articles, prefixes


def index(texts, prefixes):
    # BM25, distinct query terms, no stopword list, no corpus tuning.
    postings = defaultdict(list)
    lengths = []
    for i, text in enumerate(texts):
        words = norm(prefixes[i] + " " + text).split()
        lengths.append(len(words))
        for word, tf in Counter(words).items():
            postings[word].append((i, tf))
    n = len(texts)
    avg = sum(lengths) / n
    k, b = 1.2, 0.75

    def rank(question):
        scores = [0.0] * n
        for w in sorted(set(norm(question).split())):
            post = postings.get(w, [])
            df = len(post)
            idf = math.log1p((n - df + 0.5) / (df + 0.5))
            for i, tf in post:
                scores[i] += idf * tf * (k + 1) / (tf + k * (1 - b + b * lengths[i] / avg))
        return sorted(range(n), key=scores.__getitem__, reverse=True)

    return rank


def pack(texts, order, budget):
    for i in order:
        if budget <= 0:
            break
        yield texts[i][:budget]
        budget -= len(texts[i])


def prepare(texts):
    return [" " + norm(t) + " " for t in texts]


def covered(spans, haystack):
    return int(all(any(s in t for t in haystack) for s in spans))


def shingles(text):
    words = text.split()
    if len(words) < 5:
        raise ValueError("Expected a passage of at least five tokens")
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def relaxed(spans, snippets):
    observed = set()
    for snippet in snippets:
        if len(snippet.split()) >= 5:
            observed.update(shingles(snippet))
    targets = [shingles(t) for t in spans]
    return int(all(len(target & observed) / len(target) >= 0.90 for target in targets))


def main(root, out):
    inputs(root)
    data = duckdb.read_parquet(str(root / "data.parquet")).fetchall()
    print("label counts", Counter((t, len(g)) for q, g, a, t in data))
    print(
        "label diagnostics",
        Counter(
            (t, any(w in q.casefold() for w in ("mức", "cụ thể", "phạt"))) for q, g, a, t in data
        ),
    )
    print("phạt", Counter(t for q, g, a, t in data if "phạt" in q.casefold()))
    print("cụ thể", Counter(t for q, g, a, t in data if "cụ thể" in q.casefold()))
    print(
        "unanswerable even",
        sum(i % 2 == 0 and t == "unanswerable" for i, (_, _, _, t) in enumerate(data, 1)),
    )
    parts, pages, orig, cleaned, joined, articles, prefixes = load(root)
    full = prepare(parts)
    sheet = prepare(pages)
    conditions = {"A": orig, "B": cleaned, "C": joined, "D": articles, "E": articles}
    pools = {tag: prepare(texts) for tag, texts in conditions.items()}
    engines = {
        tag: index(texts, prefixes if tag == "E" else [""] * len(texts))
        for tag, texts in conditions.items()
    }
    print("pool sizes", {tag: len(texts) for tag, texts in conditions.items()})
    records = []
    for n, (q, contexts, answer, label) in enumerate(data, 1):
        if label == "unanswerable":
            continue
        spans = [" " + norm(t) + " " for t in contexts]
        row = {
            "row_1based": n,
            "question_type": label,
            "n_contexts": len(spans),
            "in_full": covered(spans, full),
            "in_pages": covered(spans, sheet),
        }
        if row["in_full"]:
            for tag, texts in conditions.items():
                order = engines[tag](q)
                row[tag + "_pool"] = covered(spans, pools[tag])
                for budget in [4000, 6000, 8000]:
                    packed = prepare(pack(texts, order, budget))
                    row[f"{tag}_{budget}"] = covered(spans, packed)
                    if budget == 6000:
                        row[f"{tag}_relaxed"] = relaxed(spans, packed)
        records.append(row)
    keys = list(next(row for row in records if row["in_full"]))
    with out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=keys, lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    for label in ["all", "factoid", "multi-hop"]:
        matched = [r for r in records if r["in_full"] and label in ("all", r["question_type"])]
        print(label, {k: sum(r[k] for r in matched) for k in keys[3:]})
        print("pairs A,D at 6000", Counter((r["A_6000"], r["D_6000"]) for r in matched))
    aligned = [r for r in records if r["in_full"]]
    for group, sample in (
        ("across pages", [r for r in aligned if not r["in_pages"]]),
        ("within pages", [r for r in aligned if r["in_pages"]]),
        ("in both A and D pools", [r for r in aligned if r["A_pool"] and r["D_pool"]]),
    ):
        print(
            group,
            len(sample),
            {k: sum(r[k] for r in sample) for k in keys if k.endswith(("_6000", "_relaxed"))},
        )
    print("not aligned", [r["row_1based"] for r in records if not r["in_full"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache_dir", type=Path)
    parser.add_argument("output_csv", type=Path)
    args = parser.parse_args()
    main(args.cache_dir, args.output_csv)
