---
inclusion: fileMatch
fileMatchPattern: ["**/*.go", "**/go.mod"]
---

# Go standards

- Use the Go version in the repo's `go.mod`. For new services default to
  `cmd/<app>/main.go` + `internal/`.
- Prefer the standard library (`net/http`, `log/slog`, `context`) and the repo's existing
  patterns over new dependencies. Pick routers/DB libraries per project and note why.
- Config from environment variables; document each one in the README.
- HTTP services: handle `SIGTERM` for graceful shutdown; expose `/healthz` (liveness) and
  `/readyz` (readiness).
- Tests: `go test ./...` must pass; add table-driven unit tests or an HTTP smoke test
  for every change. `go vet ./...` clean; `golangci-lint run` if the repo uses it.
- Build static binaries (`CGO_ENABLED=0`) unless a dependency needs cgo; say so if it does.
- Wrap errors with context (`fmt.Errorf("load config: %w", err)`); no panics in request paths.
