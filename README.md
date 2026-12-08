# ci-docker-pipeline

![CI](https://github.com/mustafa-yusuf-d/ci-docker-pipeline/actions/workflows/python-ci.yml/badge.svg)

A GitHub Actions pipeline that tests, lints, builds, scans and publishes a containerised Flask API (a copy of the MyaPay API) to GitHub Container Registry (GHCR).

## How the pipeline works

| Event | What happens |
|---|---|
| Pull request into `main` | Tests, lint, build, scan. **Nothing is published.** |
| Merge or push to `main` | Same, then the image is pushed to GHCR. |
| Push of a `v*.*.*` tag | Same, then the version tags are pushed (**untested**, see Limitations). |

`test` and `lint` run in parallel. `docker-build` runs only if both pass, so a failing build never produces an image. It builds once, scans that exact image, and only then pushes it.

## The image

- Multistage build: dependencies are installed in a full Python image, then copied into a slim runtime image.
- Runs as a non-root user (`appuser`).
- `.dockerignore` keeps `.env` (secrets) and `__pycache__` (version-specific bytecode) out of the build.

## Tags

| Event | Tags |
|---|---|
| PR | `sha-<commit>`, local only, used for the scan |
| `main` | `latest`, `sha-<commit>` |
| `v*.*.*` tag | `1.0.0`, `1.0` |

The package is **public** because it is linked to a public repo and inherits its visibility, so it can be pulled without logging in:

```
docker pull ghcr.io/mustafa-yusuf-d/myapay-api:latest
docker run -p 5000:5000 ghcr.io/mustafa-yusuf-d/myapay-api:latest
```

## Layer caching (Docker build cache in Actions)

| Run | `docker-build` job |
|---|---|
| Plain `docker build`, no cache | 22s |
| Buildx, cold cache | 1m 55s |
| Buildx, warm cache | 20s |
| First run on `main` | 1m 22s (miss, then saved its own cache) |

The build is small and already fast, so caching did not beat the plain build. A cold run costs extra to save the cache (43.5s on `main`'s first run). A PR can read `main`'s cache, but `main` cannot read a PR's.

## Security

- **Scan:** Trivy reports HIGH and CRITICAL findings and fails the pipeline on CRITICAL.
- **`ignore-unfixed`:** findings with no patch are hidden from both steps, so an unfixable critical would not block the pipeline. This is an accepted risk. At the last scan: 0 critical, 6 HIGH, all with fixes available in newer base images, and 0 in the Python packages.
- **Registry login:** the built-in `GITHUB_TOKEN`, no personal token. The job has only `contents: read` and `packages: write`.
- **Trivy action pinned to a commit SHA.** Version tags can be moved, and in March 2026 most tags of this action were rewritten to malicious code ([advisory](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23)). The other actions use version tags and are not SHA-pinned.

## Branch protection

A ruleset on `main` requires a pull request and the checks `test`, `lint` and `docker-build`, with no bypass and force pushes blocked. Tested by removing `import os` on a throwaway branch: `lint` and `test` failed, `docker-build` was skipped, and the merge was blocked.

## Limitations

- **Version-tag publishing is untested.** The trigger and tag patterns exist but I have not pushed a tag.
- **The multistage image is larger than the single-stage one** (measured with `docker image ls`). I have not investigated why.
- **`docker stop` takes 10 seconds.** The app runs as PID 1 and does not handle SIGTERM, so Docker sends SIGKILL after the timeout. A later fix is an init process or a production server such as gunicorn.
- **`BLE001` is ignored for `api/app.py`.** The routes deliberately catch any failure and return an error instead of crashing.
- **`/health` is liveness only.** It confirms the app responds, not that the database is reachable. A separate route checks the database.
