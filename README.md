# Reaction Rush

A browser reaction time game with a FastAPI backend, SQLite storage, and a vanilla JavaScript frontend. It includes a five round test, personal best, global and daily leaderboards, daily and friend challenges, shareable results, persistent browser player identity, and server side reaction time validation.

## Project layout

```text
backend/    FastAPI API, SQLite database, validation scripts
frontend/   HTML, CSS, and vanilla JavaScript game
tests/      repository hygiene tests run by CI
```

The two `reaction-rush-v0.9.x-readonly-qa.ps1` scripts are read only Windows QA checks. They inspect a running setup and do not change game data.

## Getting started

Backend, from the repository root:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Frontend, in a second terminal from the repository root:

```powershell
cd frontend
python -m http.server 5500
```

Open http://127.0.0.1:5500. The frontend calls the backend at http://127.0.0.1:8000 when served from localhost. `.env.example` documents `RR_ALLOWED_ORIGINS`; set it in the backend process environment if you serve the frontend from another origin.

## Tests

```bash
python -m unittest discover -s tests -v
```

CI runs the repository hygiene and daily game logic tests on every push and pull request. The PowerShell QA scripts remain the read only regression check for a running local setup.

## License

MIT. See [LICENSE](LICENSE).
