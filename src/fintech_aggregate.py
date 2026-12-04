"""Aggregate fintech listings and queue each source for an observable run."""

from __future__ import annotations

import json
import hashlib
import os
import time
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class InfraiError(RuntimeError):
    """A business response from Infrai was rejected."""


@dataclass(frozen=True)
class Listing:
    name: str
    url: str
    summary: str
    risk: str


@dataclass(frozen=True)
class PaymentEvent:
    event_id: str
    amount_minor: int
    currency: str
    risk: str


@dataclass(frozen=True)
class AuditNotification:
    event_id: str
    action: str
    reason: str


def risk_for(summary: str) -> str:
    """Mark language that needs review before an action is taken."""
    sensitive = ("guaranteed", "instant approval", "no checks", "anonymous")
    return "review" if any(term in summary.lower() for term in sensitive) else "normal"


def decide_payment(event: PaymentEvent) -> AuditNotification:
    action = "review" if event.risk == "review" else "notify"
    return AuditNotification(event.event_id, action, f"risk={event.risk}; currency={event.currency}")


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.key = key
        self.base_url = base_url.rstrip("/")

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        encoded = json.dumps(body).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=encoded,
            headers={
                "Authorization": f"Bearer {self.key}",
                "Content-Type": "application/json",
                "Idempotency-Key": hashlib.sha256(encoded).hexdigest(),
            },
            method="POST",
        )
        for attempt in range(3):
            try:
                with urlopen(request, timeout=30) as response:
                    raw = response.read()
                    status = response.status
                    retry_after = None
            except HTTPError as error:
                raw = error.read()
                status = error.code
                retry_after = error.headers.get("Retry-After")
            except URLError as error:
                if attempt == 2:
                    raise InfraiError(str(error.reason)) from error
                time.sleep(2**attempt)
                continue
            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                detail = envelope.get("error", {})
                if status == 429 and attempt < 2:
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay)
                    continue
                raise InfraiError(str(detail))
            if status >= 500:
                raise InfraiError(f"transport status {status}")
            return envelope.get("data", {})
        raise InfraiError("request retry budget exhausted")

    def search(self, query: str) -> list[dict[str, Any]]:
        result = self.post("/v1/web/search", {"query": query, "max_results": 5, "include_domains": [], "exclude_domains": []})
        return result.get("results", [])

    def scrape(self, url: str) -> dict[str, Any]:
        return self.post("/v1/web/scrape", {"url": url, "format": "markdown"})

    def queue_source(self, queue: str, source: str) -> dict[str, Any]:
        return self.post("/v1/queue/publish", {"queue": queue, "payload": {"source": source}})


def aggregate(client: InfraiClient, query: str, queue: str) -> list[Listing]:
    """Queue source URLs, then scrape the returned sources and apply review policy."""
    listings: list[Listing] = []
    for result in client.search(query):
        url = result["url"]
        client.queue_source(queue, url)
        page = client.scrape(url)
        summary = str(page.get("content", result.get("title", "")))[:500]
        listings.append(Listing(result.get("title", url), url, summary, risk_for(summary)))
    return listings


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    listings = aggregate(InfraiClient(key), "fintech payment providers", "fintech-sources")
    print(json.dumps([listing.__dict__ for listing in listings], indent=2))


if __name__ == "__main__":
    main()
