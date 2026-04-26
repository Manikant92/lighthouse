# SETUP — Lighthouse

Five minutes from clone to running app.

## 0. Prereqs

- macOS / Linux. Apple Silicon tested.
- Node 20+, Python 3.11+, `make`.
- [`uv`](https://docs.astral.sh/uv/) — Python package manager. `brew install uv` on macOS.
- [`pnpm`](https://pnpm.io/) — Node package manager. `brew install pnpm` on macOS.

## 1. Get an OpenMetadata Sandbox token

The hackathon sandbox is the live data source. Mint a personal-access token:

1. Open <https://sandbox.open-metadata.org> and sign in (Google OAuth works).
2. Click your avatar (top-right) → **Settings**.
3. Sidebar: **Bots & Tokens** (or **Personal Access Tokens** depending on the
   sandbox's deployed UI version). On 1.12.x it's under **Settings → Users
   → your user → Personal Access Token**.
4. Click **Generate Token**. Pick a 7-day expiry. Copy the JWT value
   (a long string starting with `eyJ...`).
5. Save it to `lighthouse/.env` as `OM_SANDBOX_TOKEN=eyJ...`.

> The sandbox is **shared and read-only by convention**. Lighthouse never
> issues write requests against it — the OM client wrapper has no
> POST/PATCH/PUT/DELETE methods.

Verify the token works:

```bash
curl -sf -H "Authorization: Bearer $OM_SANDBOX_TOKEN" \
  https://sandbox.open-metadata.org/api/v1/system/version
```

You should see `{"version":"1.12.x", ...}`.

## 2. Get an OpenAI API key

1. Visit <https://platform.openai.com/api-keys> and create a key.
2. Add to `lighthouse/.env` as `OPENAI_API_KEY=sk-...`.

Lighthouse uses **`gpt-4o-mini`** for low-cost calls (search relevance,
Slack message drafting) and **`gpt-4o`** for the final per-investigation
synthesis. Estimated cost per full demo run: well under $0.10.

## 3. Install + run

```bash
cd lighthouse
cp .env.example .env       # then edit .env with your real values
make install               # installs python + node deps
make smoke                 # verifies sandbox + OpenAI + that both apps boot
make dev                   # starts backend (:8000) and frontend (:3000)
```

Open <http://localhost:3000>.

## 4. Demo mode (no live sandbox required)

Demo mode replays captured fixtures and works even with `OM_SANDBOX_TOKEN`
unset or invalid. Toggle "Demo" in the UI header.

## Troubleshooting

- **`make smoke` fails with 401** — token expired. Re-mint per step 1.5.
- **`make smoke` succeeds but UI shows "sandbox unreachable"** — check the
  network indicator in the header; demo mode still works.
- **`uv` not found** — `brew install uv` (macOS) or follow
  <https://docs.astral.sh/uv/getting-started/installation/>.
- **Port 8000 / 3000 already in use** — set `LIGHTHOUSE_BACKEND_PORT` and
  `LIGHTHOUSE_FRONTEND_PORT` in `.env`.
