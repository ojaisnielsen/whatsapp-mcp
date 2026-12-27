@AGENTS.md

## This fork and where it runs

- Fork of verygoodplugins/whatsapp-mcp. Push to the fork, never upstream; `main` is what gets deployed.
- Upstream files are left unmodified except `.gitignore` and this file, so upstream merges stay easy. The fork adds `Dockerfile`, `compose.yaml`, `docker/`, `whatsapp-mcp-server/serve_http.py` and `pair.py`.
- Production: a container on the owner's Synology NAS, bearer token required, no published ports. Setup and gotchas: `docs/SYNOLOGY.md`.
