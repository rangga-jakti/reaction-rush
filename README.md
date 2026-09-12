# Reaction Rush
Reaction Rush is a browser reaction-time game built with:
- FastAPI
- SQLite
- Vanilla JavaScript
- HTML/CSS
## Local development
### Backend
```powershell
cd backend
python -m uvicorn main:app --host 127.0.0.1 --port 8000
Frontend
cd frontend
python -m http.server 5500
Open:
http://127.0.0.1:5500
Current features5-round reaction testPersonal BestGlobal leaderboardDaily ChallengeDaily leaderboardFriend ChallengeShare ResultPersistent browser player identityAtomic run submission protectionServer-side reaction-time validationProduction-oriented CORS configuration
QA Read-only regression QA:
powershell -ExecutionPolicy Bypass -File .\reaction-rush-v0.9.2-readonly-qa.ps1
Current baseline:v1.0.0 - 75/75 PASS'@ | Set-Content README.md -Encoding UTF8
### Lalu cek hasilnya
```powershell
Get-Content .\README.md
```powershell
v1.0.0 - 75/75 PASS
