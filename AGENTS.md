# HomeRealm — agent quickstart

Repository: <https://github.com/x18908634363-hash/HomeRealm>

筑境 HomeRealm is a **local-first** web app for self-built house floor plans and facade
decoration. It is not a cloud service and does not require a login.

## Run locally

Requirements: Python 3.9+ (standard library only). No Node.js, pip package or database is
needed for the local app.

```bash
git clone https://github.com/x18908634363-hash/HomeRealm.git
cd HomeRealm
python3 start.py
```

On Windows, double-click `start.bat` or run `py -3 start.py`. On macOS/Linux,
`./start.sh` does the same. The launcher chooses 8787 or the next free port, binds only
`127.0.0.1`, and opens the default browser. Use `--no-browser` when a browser is not
available:

```bash
python3 start.py --no-browser
```

Then open the printed `http://127.0.0.1:<port>/` address.

## Data and boundaries

- Projects auto-save to `data/local-projects.json`. Cover images land in `data/previews/`.
- Both are runtime data and are ignored by Git. Do not commit a user's work.
- No network calls are needed after cloning. The app has no account system and no public
  MCP endpoint.
- Optional pure-static build: `python3 scripts/build_pages.py --out _site` (Pillow is
  required only if you also pass `--optimize-images`; see `requirements-pages.txt`).
- License: MIT for original code/theme/assets; third-party components and fonts retain
  their own licenses (`THIRD_PARTY_NOTICES.md`, `licenses/`). Asset provenance is in
  `ASSETS.md`.
