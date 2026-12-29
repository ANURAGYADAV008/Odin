"""ODIN Day 5 — fleet: run independent harness jobs concurrently.

Concept: `run_fleet` maps `{name, workdir, task}` jobs onto a thread pool,
building one harness per job with `make_harness(workdir)`.

Design rules:
- Every job returns a result dict, including failures as `<type>: <message>`.
- Results are returned in input order regardless of completion order.
- Exceptions are captured per job and never cancel the rest of the fleet.
"""

from concurrent.futures import ThreadPoolExecutor
from typing import Callable


def _run_job(job: dict, make_harness: Callable) -> dict:
    """Run one job and convert success or failure into a result dictionary."""
    name = job.get("name")
    try:
        harness = make_harness(job["workdir"])
        report = harness.run(job["task"])
        return {"name": name, "ok": True, "report": report}
    except Exception as exc:  # one failed job must not take down the fleet
        return {"name": name, "ok": False, "report": f"{type(exc).__name__}: {exc}"}


def run_fleet(
    jobs: list[dict],
    make_harness: Callable,
    max_workers: int = 4,
) -> list[dict]:
    """Run `jobs` concurrently and return their results in input order."""
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_run_job, job, make_harness) for job in jobs]
        return [future.result() for future in futures]
