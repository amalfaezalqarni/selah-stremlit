"""Background analysis queue. State lives in the database so the interface can poll it."""
import json
import logging
from concurrent.futures import ThreadPoolExecutor

from .db import Database, now
from .errors import PipelineError
from .pipeline import runner

log = logging.getLogger("selah.jobs")


class Jobs:
    def __init__(self, db: Database, settings, run=runner.run) -> None:
        self.db, self.settings, self._run = db, settings, run
        self.pool = ThreadPoolExecutor(max_workers=settings.concurrent_jobs, thread_name_prefix="analysis")
        db.run("UPDATE calls SET status='failed', error_code='interrupted' WHERE status IN ('queued','processing')")

    def submit(self, call_id: int) -> bool:
        claimed = self.db.run(
            "UPDATE calls SET status='queued', stage=NULL, error_code=NULL, error_detail=NULL "
            "WHERE id=? AND status NOT IN ('queued','processing')", (call_id,))
        if claimed:
            self.pool.submit(self._work, call_id)
        return bool(claimed)

    def _work(self, call_id: int) -> None:
        row = self.db.one("SELECT * FROM calls WHERE id=?", (call_id,))
        if not row:
            return
        try:
            self.db.run("UPDATE calls SET status='processing' WHERE id=?", (call_id,))
            result = self._run(
                self.settings.audio_dir / row["stored_name"], self.settings,
                cached_transcript=json.loads(row["transcript"]) if row["transcript"] else None,
                agent_override=row["agent_speaker"],
                on_stage=lambda s: self.db.run("UPDATE calls SET stage=? WHERE id=?", (s, call_id)),
                on_transcript=lambda t: self.db.run("UPDATE calls SET transcript=? WHERE id=?",
                                                    (json.dumps(t, ensure_ascii=False), call_id)),
            )
            self.db.run("UPDATE calls SET status='completed', stage=NULL, result=?, duration=?, analyzed_at=? WHERE id=?",
                        (json.dumps(result, ensure_ascii=False), result["audio"]["duration"], now(), call_id))
            log.info("call %s analysed, timings=%s", call_id, result.get("timings"))
        except PipelineError as exc:
            log.warning("call %s failed: %s", call_id, exc.code)
            self._fail(call_id, exc.code, exc.detail)
        except Exception as exc:
            log.exception("call %s failed", call_id)
            self._fail(call_id, "internal_error", type(exc).__name__)

    def _fail(self, call_id: int, code: str, detail: str) -> None:
        self.db.run("UPDATE calls SET status='failed', stage=NULL, error_code=?, error_detail=? WHERE id=?",
                    (code, detail, call_id))
