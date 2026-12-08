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
- **Live warnings** shows "the API is not answering": the API and its store are not hosted. To show
  it, run `aquawatch serve` locally or host the Docker stack somewhere that keeps a server running.
- **Ask AquaWatch** answers only with its built-in quick actions unless a Grok key is set.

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
