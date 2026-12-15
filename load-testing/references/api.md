# APIs
- Ask for Swagger/OpenAPI or a Postman collection and build `requests[]` from it.
- Check the response body with `expect_text`, since some APIs return 200 with an error inside.
- Find out about rate limits first. A wall of 429 responses measures the limiter, not the system.
- For a requests-per-second target, replace the `ramping-vus` scenario with `ramping-arrival-rate`.
- WebSocket or SSE: `load_test.js` does not cover them. Write a script with `k6/ws` or `k6/experimental/websockets`, or use Artillery. Check reconnects, idle timeouts and memory per connection.
- gRPC: use `ghz` or k6's gRPC module, on your own staging only.
- AI or LLM features: agree a spend limit and owner approval first, and measure time to first token and provider rate limits.
