# Putting the dashboard online (Streamlit Community Cloud)

The dashboard is a Streamlit app, so it is hosted on **Streamlit Community Cloud** (free, built for
Streamlit, deploys straight from GitHub). Vercel cannot run it: Streamlit needs a server that stays
on with a live WebSocket connection, and Vercel only runs short functions with a size cap that
pandas, scikit-learn and Streamlit go over.

## Deploy (about 5 minutes, once)

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with the GitHub account that
   owns `Quad3211/AquaWatch`.
2. Click **Create app** → **Deploy a public app from GitHub**, then fill in:

   | Field | Value |
   |---|---|
   | Repository | `Quad3211/AquaWatch` |
   | Branch | the branch to show (e.g. `main` once merged, or `phase-d/api-live-dashboard-map`) |
   | Main file path | `app.py` |
   | App URL | pick one, e.g. `aquawatch-jamaica` |

3. Open **Advanced settings** and choose **Python 3.12**. Leave **Secrets** empty (see below).
4. Click **Deploy**. The first build installs the packages (a few minutes); the first page load
   then learns the normal pattern from the simulated data (about 20 seconds). After that it is cached.

Every push to the chosen branch redeploys automatically.

## What works online

- Every research tab: overview, map, charts, pretend leak, warnings, how well it works, DMA sizing.
- Uploading your own CSV and your own zone positions (they stay in that browser session only).
- **Live warnings** needs the API. Without it, the tab says "the API is not answering". To connect
  it, host the API on Railway (next section) and add its address and key to the app's secrets.
- **Ask AquaWatch** answers only with its built-in quick actions unless a Grok key is set.

## Hosting the API on Railway (for the Live warnings tab)

Streamlit Cloud cannot run the API: it needs a server that stays on and a disk that keeps its
SQLite store. Railway runs the existing `Dockerfile` with a volume. `railway.json` sets the start
command (`services/start_api.sh`), the health check (`/health`) and restarts.

1. In Railway, create a project from this GitHub repo and the branch the app deploys from.
2. Add a **volume** mounted at `/data` (the store is `/data/aquawatch.db`).
3. Set the service's variables:

   | Variable | Value | Why |
   |---|---|---|
   | `AQUAWATCH_API_KEY` | a long random string (e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`) | Every endpoint except `/` and `/health` needs it in the `X-API-Key` header |
   | `AQUAWATCH_SEED_DEMO` | `1` | First start on an empty store: load the simulated data and score it once |
   | `RAILWAY_RUN_UID` | `0` | Railway volumes are owned by root; the image's own user cannot write to them |

4. Generate a public domain for the service. `https://<domain>/health` should answer `"status": "ok"`.
5. In Streamlit Cloud, **App settings → Secrets**, add:

   ```toml
   AQUAWATCH_API_URL = "https://<domain>"
   AQUAWATCH_API_KEY = "<the same key>"
   ```

The key is one shared secret between the dashboard and the API, not per-person logins. Anyone who
opens the public dashboard can still press the workflow buttons, because the dashboard holds the
key. That is fine for a demo on simulated data; a real pilot needs proper logins (build guide E4).
The store keeps crew changes across restarts. To start the demo again, delete the volume's
`aquawatch.db` (or the volume) and redeploy. Cost: Railway's trial credit, then about $5 a month.

Without a key set, the API is open to anyone who finds the address, and `start_api.sh` prints a
warning. Never commit the key; keep it only in Railway's variables and Streamlit's secrets.

## Secrets: do not add your Grok key to a public app

Anyone who opens a public app can use the chat, and every question would be charged to your key.
If you must demo the chat online, add it under **App settings → Secrets** (never in the repo):

```toml
GROK_API_KEY = "..."
```

Streamlit exposes top-level secrets as environment variables, which is where AquaWatch looks.
Remove it after the demo, and set a spending limit with your provider.

## Honesty and safety

- The simulated-data banner and "investigate, not leak confirmed" wording stay on every page.
- The map's positions for the simulated areas are made up and labelled as such.
- Nothing hosted connects to, controls or reads from any real utility system.
- Never upload real utility data or real infrastructure locations to a public app.
