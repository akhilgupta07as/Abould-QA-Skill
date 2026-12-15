# APIs
- Ask for Swagger/OpenAPI or a Postman collection and build `requests[]` from it.
- Check the response body with `expect_text`, since some APIs return 200 with an error inside.
- Find out about rate limits first. A wall of 429 responses measures the limiter, not the system.
- For a requests-per-second target, replace the `ramping-vus` scenario with `ramping-arrival-rate`.
