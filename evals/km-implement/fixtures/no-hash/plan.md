# Burndown (saved by /km-burndown): example#1 Add widget export

Prose plan goes here.

```json km-plan
{
  "schema": "km-plan/v1",
  "status": "ready",
  "as_of": "2026-12-01T00:00:00Z",
  "ticket": {"url": "https://github.com/example/repo/issues/1", "updated_at": "2026-11-30T12:00:00Z"},
  "repo": {"slug": "example/repo", "default_branch": "main", "base_sha": "abc1234"},
  "file_budget": 3,
  "criteria": [
    {"id": "C1", "text": "Export endpoint returns CSV", "state": "not_started"},
    {"id": "C2", "text": "Auth required", "state": "proven", "evidence": "src/auth.go:40"}
  ],
  "slices": [
    {
      "id": "S1",
      "owns": ["C1"],
      "paths": ["src/export.go", "src/export_test.go"],
      "file_count": 2,
      "validation": ["go test ./src/..."],
      "done_when": ["GET /export returns 200 text/csv", "unauthorized returns 401"],
      "brief": "Add the export handler in src/export.go reusing the existing auth middleware."
    }
  ],
  "holds": [],
  "in_flight": []
}
```
