"""Worker job registry (spec 010 T005).

The queue is declared here so the worker boots with it known. `q_analysis` is
created by migration 0034, not by the worker: a consumer that created its own
queue would make the schema depend on deploy order.
"""

from worker.jobs.compute_analysis import QUEUE_NAME as ANALYSIS_QUEUE

#: job_type -> handler. One entry for now; `compute_analysis` is the only
#: consumer spec 010 ships.
JOBS: dict[str, str] = {"compute_analysis": ANALYSIS_QUEUE}

__all__ = ["ANALYSIS_QUEUE", "JOBS"]
