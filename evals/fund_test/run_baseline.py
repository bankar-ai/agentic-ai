"""Run the plain-RAG baseline against a running enterprise-rag-platform (AGT-061).

Credentials come from the environment, never from this repository:
    RAG_BASE_URL, RAG_TEST_EMAIL, RAG_TEST_PASSWORD
Run:
    uv run --no-project --with httpx python run_baseline.py
"""

import json
import os
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent
OUT = HERE / "results"

# "default" is what a plain chat request gets; "tuned" gives plain RAG its best chance.
CONFIGS = {
    "default": {"top_k": 5, "rerank": False, "expand_sections": False},
    "tuned": {"top_k": 10, "rerank": True, "expand_sections": True},
}


def post(client, path, **kwargs):
    """POST, waiting out the platform's per-minute rate limit."""
    while True:
        response = client.post(path, **kwargs)
        if response.status_code != 429:
            return response
        time.sleep(int(response.headers.get("retry-after", "30")) + 1)


def login(client):
    credentials = {"email": os.environ["RAG_TEST_EMAIL"], "password": os.environ["RAG_TEST_PASSWORD"]}
    registered = client.post("/auth/register", json=credentials)
    if registered.status_code not in (201, 409):
        registered.raise_for_status()
    response = client.post("/auth/login", json=credentials)
    response.raise_for_status()
    client.headers["x-csrf-token"] = response.json()["csrf_token"]


def ingest(client):
    """Upload each PDF not already ingested, and wait for it."""
    listed = client.get("/documents", params={"limit": 50})
    listed.raise_for_status()
    have = json.dumps(listed.json())
    timings = {}
    for path in sorted((HERE / "docs").glob("*.pdf")):
        if path.name in have:
            continue
        started = time.monotonic()
        with path.open("rb") as handle:
            response = post(client, "/ingestion/pdf", files={"file": (path.name, handle, "application/pdf")})
        response.raise_for_status()
        job_id = response.json()["job_id"]
        while True:
            job = client.get(f"/ingestion/jobs/{job_id}").json()
            if job["status"] in ("done", "failed"):
                break
            if time.monotonic() - started > 900:
                raise TimeoutError(path.name)
            time.sleep(5)
        timings[path.name] = {"status": job["status"], "seconds": round(time.monotonic() - started),
                              "error": job.get("error")}
        print(path.name, timings[path.name], flush=True)
    return timings


def dump_chunks(client):
    """Collect the stored chunk text, to check how tables parsed."""
    chunks = {}
    for query in ["fund factsheet", "exit load", "expense ratio", "holding sector net assets",
                  "risk performance", "addendum exceptions"]:
        response = post(client, "/retrieval/query", json={"query": query, "top_k": 50})
        response.raise_for_status()
        for chunk in response.json()["results"]:
            chunks[chunk["chunk_id"]] = {k: chunk[k] for k in
                                         ("source_filename", "section_path", "page_start", "page_end", "text")}
    return sorted(chunks.values(), key=lambda c: (c["source_filename"], c["page_start"]))


def ask(client, questions, config):
    answers = []
    for item in questions:
        started = time.monotonic()
        response = post(client, "/generation/query", json={"query": item["q"], **config})
        seconds = round(time.monotonic() - started, 1)
        body = response.json() if response.status_code == 200 else {"error": response.status_code}
        answers.append({"id": item["id"], "question": item["q"], "expected": item["answer"],
                        "seconds": seconds, "response": body})
        print(item["id"], response.status_code, seconds, flush=True)
    return answers


def main():
    OUT.mkdir(exist_ok=True)
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    with httpx.Client(base_url=os.environ["RAG_BASE_URL"], timeout=300) as client:
        login(client)
        timings = ingest(client)
        if timings:
            (OUT / "ingestion.json").write_text(json.dumps(timings, indent=2), encoding="utf-8")
        (OUT / "chunks.json").write_text(json.dumps(dump_chunks(client), indent=2), encoding="utf-8")
        for name, config in CONFIGS.items():
            print("---", name, flush=True)
            answers = ask(client, questions, config)
            (OUT / f"answers_{name}.json").write_text(json.dumps(answers, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
