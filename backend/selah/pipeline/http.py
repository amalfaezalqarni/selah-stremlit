"""POST with retries, turning provider failures into clear error codes."""
import time

import httpx

from ..errors import PipelineError


def post(service: str, url: str, *, timeout: float, attempts: int = 3, **kwargs) -> httpx.Response:
    last = PipelineError(f"{service}_unavailable")
    for attempt in range(attempts):
        try:
            response = httpx.post(url, timeout=timeout, **kwargs)
        except httpx.TimeoutException:
            last = PipelineError(f"{service}_timeout", "The provider did not answer in time")
        except httpx.HTTPError as exc:
            last = PipelineError(f"{service}_unavailable", type(exc).__name__)
        else:
            status = response.status_code
            if status < 400:
                return response
            detail = f"HTTP {status}: {response.text[:300]}"
            if status in (401, 403):
                raise PipelineError(f"{service}_auth", detail)
            if status == 402:
                raise PipelineError(f"{service}_quota", detail)
            if status == 404:
                raise PipelineError(f"{service}_model_unavailable", detail)
            if status != 429 and status < 500:
                raise PipelineError(f"{service}_rejected", detail)
            last = PipelineError(f"{service}_quota" if status == 429 else f"{service}_unavailable", detail)
        if attempt < attempts - 1:
            time.sleep(2 * (attempt + 1))
    raise last
