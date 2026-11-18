---
inclusion: fileMatch
fileMatchPattern: ["**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx", "**/*.css", "**/*.html", "**/package.json"]
---

# Frontend standards

- Use the repo's existing stack, tooling and lockfile first (framework, package manager,
  linters, test runner). The defaults below are for a new UI only.
- New UI default: React + TypeScript, built with Vite, `npm` with a committed lockfile;
  install with `npm ci`. Ask before adding an npm dependency.
- TypeScript is pinned `~6.0` because typescript-eslint 8.x supports only `<6.1`; revisit
  when typescript-eslint supports TS 7.
- Keep a typed API client in one place; it must match the backend contract. Define or
  update the contract first and flag any mismatch instead of guessing.
- Handle loading and error states; keep the bundle small (check `vite build` output).
- Bundle all assets; no scripts or styles from external CDNs.
- Before reporting, run the repo's own scripts where they exist (`npm run lint`,
  `npm run typecheck`, `npm test`, `npm run build`); otherwise ESLint, `tsc --noEmit`,
  `vitest run` (component or smoke tests) and `vite build`. Tests and dev dependencies never reach
  `dist/` or the image.
- Serving: the built `dist/` is embedded in the Go binary with `embed`, or served as its
  own static container. The Dockerfile and CI belong to devops: report how the UI is
  built and served.
