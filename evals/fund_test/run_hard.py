"""Run the hard question set against a running enterprise-rag-platform (AGT-081).

Same environment variables as run_baseline.py (RAG_BASE_URL, RAG_TEST_EMAIL, RAG_TEST_PASSWORD).
Run:
    uv run --no-project --with httpx python run_hard.py
Output goes to results/hard/. Grading is by hand against expected_answer (see README).
"""

import json
import os
import time

import httpx
import run_baseline as rb

OUT = rb.HERE / "results" / "hard"


def ingest(client):
    """Upload each hard-set PDF and wait for it."""
    timings = {}
    for path in sorted((rb.HERE / "hard_docs").glob("*.pdf")):
        started = time.monotonic()
        with path.open("rb") as handle:
            response = rb.post(
                client,
                "/ingestion/pdf",
                files={"file": (path.name, handle, "application/pdf")},
            )
        response.raise_for_status()
        job_id = response.json()["job_id"]
        while True:
            job = client.get(f"/ingestion/jobs/{job_id}").json()
            if job["status"] in ("done", "failed"):
                break
            if time.monotonic() - started > 1200:
                raise TimeoutError(path.name)
            time.sleep(5)
        timings[path.name] = {
            "status": job["status"],
            "seconds": round(time.monotonic() - started),
            "error": job.get("error"),
        }
        print(path.name, timings[path.name], flush=True)
    return timings


def ask(client, questions, config):
    answers = []
    for item in questions:
        started = time.monotonic()
        response = rb.post(
            client, "/generation/query", json={"query": item["question"], **config}
        )
        seconds = round(time.monotonic() - started, 1)
        body = (
            response.json()
            if response.status_code == 200
            else {"error": response.status_code}
        )
        answers.append(
            {
                "id": item["id"],
                "type": item["type"],
                "question": item["question"],
                "expected": item["expected_answer"],
                "evidence": item["evidence"],
                "seconds": seconds,
                "response": body,
            }
        )
        print(item["id"], response.status_code, seconds, flush=True)
    return answers


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    questions = json.loads(
        (rb.HERE / "questions_hard.json").read_text(encoding="utf-8")
    )
    with httpx.Client(base_url=os.environ["RAG_BASE_URL"], timeout=300) as client:
        rb.login(client)
        (OUT / "ingestion.json").write_text(
            json.dumps(ingest(client), indent=2), encoding="utf-8"
        )
        for name, config in rb.CONFIGS.items():
            print("---", name, flush=True)
            (OUT / f"answers_{name}.json").write_text(
                json.dumps(ask(client, questions, config), indent=2), encoding="utf-8"
            )


if __name__ == "__main__":
    main()
