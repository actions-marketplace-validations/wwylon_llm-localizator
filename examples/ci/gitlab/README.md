# GitLab CI component

The same checks as the GitHub Action: `validate --strict` and the hardcoded-string report. Copy
`llm-localizator-check.yml` into your repository and `include:` it as shown at the top of the file. Needs GitLab 17+
(`spec:inputs`) and a Docker runner.

Status: its script ran in a `python:3.12-slim` container on 2026-12-11; it has not run on a GitLab server, and it is
not in the GitLab CI/CD catalog (that needs a GitLab project).
