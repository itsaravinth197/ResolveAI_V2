"""Structured (JSON-lines) request logging. No request bodies or tokens are logged."""
from __future__ import annotations
import json, logging, os, sys, time, uuid


class JsonFormatter(logging.Formatter):
    def format(self, r):
        base = dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(r.created)), level=r.levelname, logger=r.name, msg=r.getMessage())
        base.update(getattr(r, "extra_fields", {}))
        return json.dumps(base, default=str)


def configure_logging():
    logger = logging.getLogger("resolveai")
    if not logger.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(JsonFormatter() if os.getenv("RESOLVEAI_LOG_FORMAT", "json") == "json" else logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(h)
        logger.setLevel(os.getenv("RESOLVEAI_LOG_LEVEL", "INFO"))
        logger.propagate = False
    return logger


async def log_request(request, call_next, logger):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    response = await call_next(request)
    ms = round((time.perf_counter() - t0) * 1000, 1)
    if request.url.path.startswith("/api/"):
        logger.info("request", extra=dict(extra_fields=dict(request_id=rid, method=request.method, path=request.url.path, status=response.status_code, ms=ms)))
    response.headers["X-Request-ID"] = rid
    return response
