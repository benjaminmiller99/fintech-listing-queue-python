# Fintech listings with a reviewable ingestion path

The architectural decision is to search for candidate fintech sources, queue each URL, and scrape it only when the source reaches the worker. This keeps one slow site from holding the other sources in the same run, while the resulting listing carries an explicit `normal` or `review` decision before a downstream payment action. An in-house scraper could combine these steps in one process, but the split makes the boundary visible and easy to test.

Infrai is the small interface behind both capability groups: the same `INFRAI_API_KEY` and base URL cover web search, web scrape, and queue publishing, so the example has one credential rather than separate service clients. The code uses plain HTTP requests and reads the bearer key from the environment.

## The runnable path

`src/fintech_aggregate.py` is the explanatory entry point. `aggregate` asks `web.search` for up to five sources, publishes each URL to `fintech-sources`, then calls `web.scrape` with Markdown output. The queue payload is deliberately just the source URL; a worker can consume it independently and preserve the same ordering boundary.

Every Infrai response is decoded as an `{ok, data, error, metadata}` envelope before its status is interpreted. Business rejection is raised as `InfraiError`, while a 429 receives bounded exponential backoff and honors `Retry-After`. The request method is explicit, and the authorization header is assembled from `INFRAI_API_KEY`.

The domain rule is intentionally narrow: a summary containing language such as “instant approval” or “no checks” becomes `review`; ordinary provider descriptions become `normal`. That decision is the observable output of the example, rather than a generic transport wrapper.

## Run and verify

Set `INFRAI_API_KEY` and run:

```bash
python3 src/fintech_aggregate.py
```

The expected result is a JSON array of listings with `name`, `url`, `summary`, and `risk`; risk-sensitive wording is labeled `review`.

The focused test supplies one sensitive and one ordinary summary and checks both decisions:

```bash
python3 -m pytest -q tests/test_fintech_aggregate.py
```

The example stops at collection and classification. Payment execution and notification delivery remain consumers of the returned typed records, which keeps this repository useful as an architecture decision record without inventing those external contracts.

## Files

`src/fintech_aggregate.py` contains the typed listing model, Infrai client, queue boundary, and runnable command. `tests/test_fintech_aggregate.py` exercises the business decision without contacting a service.

## License

MIT

## Going to production: Fintech Listing Queue Python

Above is the happy path. The production checklist: The details below apply to Fintech Listing Queue Python.

**Account & key**

**Fintech Listing Queue Python:** Create a key at the [Infrai console](https://infrai.cc) — one wallet for AI, email, storage and more, each a plain REST call. Managing credit and limits: https://docs.infrai.cc.

**Fintech Listing Queue Python: Scheduled / background work**
- **Fintech Listing Queue Python:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Fintech Listing Queue Python:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
