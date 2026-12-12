# Docker image

```
docker build -t llm-localizator packaging/docker
```

Mount your project (the folder with `.llm-localize.toml`) at `/project`.

**Checks and translation from the command line** (works everywhere):

```
docker run --rm -v "$PWD:/project" llm-localizator validate
```

**Review server, Linux:** `docker run --network host -v "$PWD:/project" llm-localizator`, then open
http://127.0.0.1:8770.

**Review server next to n8n or another container:** give the other container the same network
(`network_mode: "service:llm"`); it then reaches the server at `http://127.0.0.1:8770` (see `compose.yaml`). The
token is in the server's output.

**Not supported: opening the server in a browser through `-p` on Windows or macOS.** The server accepts only loopback
connections on purpose; publishing the port would need that protection removed. Use `pipx install llm_localizator`
there instead.

A local model (Ollama) on the host is not reachable as `127.0.0.1` from a container except with `--network host`.
