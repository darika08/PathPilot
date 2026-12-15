# PathPilot
# PathPilot

🚀 **Live Demo:** https://pathpilot-web-692l.onrender.com/

A full-stack career intelligence platform.
PathPilot is an AI-assisted student career intelligence platform for exploring career directions and planning the skills to build next. It combines profile-based recommendations, resume skill extraction, personalized learning milestones, and interview practice in a responsive education-focused interface.

The frontend keeps the supplied warm orange and gold visual direction, with rounded white panels, spacious type, and a friendly student illustration.

## Features

- Student registration and login with salted PBKDF2-SHA256 password hashes; sign-out revokes the active server session.
- Student profile with education, career goal, skills, and interests.
- Content-based career recommendations with relative fit scores, matched skills, and skill gaps.
- Resume PDF analysis with selectable-text extraction, detected catalog skills, career fit, and missing skills.
- Career roadmaps with staged learning milestones and persisted completion state.
- Career-specific interview prompts with structured-answer feedback.
- Student dashboard with profile completion, recommendations, roadmap progress, and skill chart.
- Responsive React interface backed by FastAPI REST endpoints and SQLite persistence.

Interview coaching uses transparent rules; recommendations use a small curated catalog and TF-IDF similarity plus exact skill overlap. See [limitations](#limitations) before treating a score as advice.

## Technology stack

| Area | Technologies |
| --- | --- |
| Frontend | React, JavaScript, CSS, React Router, Recharts, Vite |
| Backend | Python, FastAPI, Uvicorn, REST |
| Database | SQLite |
| Recommendation engine | scikit-learn TF-IDF and cosine similarity |
| Resume processing | PyMuPDF |
| Verification | Python unittest, FastAPI TestClient, Playwright |

## Run locally

Requirements: Python 3.10+ and Node.js 20.19+ or 22.12+ (Vite 8 requirement).

1. In a terminal, install backend packages and start the API:

   ```powershell
   cd backend
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   Copy-Item .env.example .env
   uvicorn main:app --reload --env-file .env
   ```

2. In a second terminal, install and start the frontend:

   ```powershell
   cd frontend
   npm ci
   Copy-Item .env.example .env
   npm run dev
   ```

3. Open the Vite URL (normally http://127.0.0.1:5173). Create an account. The API is at http://127.0.0.1:8000 and its interactive docs are at `/docs`.

The SQLite database is created at `backend/pathpilot.db`. Resume analysis requires PyMuPDF and only accepts text-based PDF files up to 5 MB. Set `VITE_API_URL` in `frontend/.env` when the API is hosted elsewhere.

### Environment variables

| Variable | Example/default | Purpose |
| --- | --- | --- |
| `PATHPILOT_DB` | `./pathpilot.db` | Backend SQLite file path, relative to the backend process working directory. |
| `PATHPILOT_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated browser origins allowed to call the API. |
| `VITE_API_URL` | `http://127.0.0.1:8000/api` | Frontend API base URL, embedded at build time. |

## Verification

Verification run on 2026-12-14 with Python 3.14 and Node.js 24. The Python integration/unit suite is:

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The browser workflow uses Playwright and the running local API and frontend. First start both servers using the commands above, then run:

```powershell
cd frontend
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\..\work\playwright-browsers"
New-Item -ItemType Directory -Force $env:PLAYWRIGHT_BROWSERS_PATH | Out-Null
npx playwright install chromium
npm run test:e2e
```

The browser workflow covers landing, client-side password validation, registration, profile save/reload, ranked career exploration, skill gaps, roadmap completion, invalid and valid resume uploads, interview feedback, sign-out, and login with the same test account. It writes browser captures to `outputs/PathPilot-Landing.png` and `outputs/PathPilot-Dashboard.png`. Focused API tests cover structured short-password validation, two distinct recommendation profiles, missing-skill reporting, PDF type/content/size validation, and database persistence. See [documentation/project-report.md](documentation/project-report.md) for the final results.

### Captures

![PathPilot landing page](outputs/PathPilot-Landing.png)

![PathPilot student dashboard](outputs/PathPilot-Dashboard.png)

## Architecture and data model

```text
React + Vite ── JSON / multipart REST ── FastAPI ── SQLite
                                      ├── scikit-learn TF-IDF matcher
                                      └── PyMuPDF resume text extraction
```

SQLite tables: `users`, `profiles`, `skills`, `student_skills`, `student_interests`, `career_paths`, `career_skill_requirements`, `milestones`, `analyses`, and `interview_sessions`. Student-to-skill and career-to-skill relationships use join tables. Milestones have a per-user/career/title uniqueness constraint. Career definitions live in `backend/careers.json` and the matching model is in `backend/ml.py`.

## API

All endpoints use the `/api` prefix. Authenticated endpoints expect `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/register` | Create an account and return a session token |
| `POST` | `/api/login` | Validate credentials and return a session token |
| `POST` | `/api/logout` | Revoke the current bearer token |
| `GET` | `/api/me` | Read the signed-in student's profile |
| `PUT` | `/api/profile` | Save education, goal, skills, and interests |
| `GET` | `/api/dashboard` | Load profile progress and top recommendations |
| `GET` | `/api/careers` | List career catalog entries |
| `GET` | `/api/recommendations` | Rank all careers for the signed-in profile |
| `GET` | `/api/roadmap/{career_id}` | Create/read that career's staged milestones |
| `PATCH` | `/api/milestones/{id}` | Toggle a student's milestone completion |
| `POST` | `/api/resume` | Analyze a PDF upload (5 MB maximum) |
| `POST` | `/api/interview` | Evaluate a career-specific practice response |
| `GET` | `/api/health` | Health check |

FastAPI's interactive schema is available at `http://127.0.0.1:8000/docs` while the API is running.

## Recommendation model and evaluation

The vectorizer uses unigram/bigram TF-IDF with English stop words over each career's title, category, summary, skills, and interest labels. A student's skills and interests are transformed using the same vocabulary. Cosine similarity contributes 30% of the displayed relative score; exact skill coverage contributes 70%. The report exposes matched and missing required skills so the score is inspectable. Empty profiles return zero scores. There is no learned outcome classifier, held-out validation set, or measured precision/recall: no labelled student-to-career outcome dataset is bundled. Do not interpret the score as a probability, job-market forecast, or validated psychometric assessment. The small PathPilot career catalog is hand-curated product content, not a representative external training dataset.

For production evaluation, curate a consented, representative labelled dataset, split by student (not row), compare a popularity/skill-overlap baseline to this matcher, and report top-k relevance and calibration by education group before using outcomes to tune weights.

## Data sources, licensing, and limitations

`backend/careers.json` is a small original, manually authored demo catalog (6 illustrative career profiles); it is not copied from or calibrated against an external job taxonomy. Consequently the current build does not claim real labour-market coverage. A credible expansion source is the European Commission's [ESCO classification and download portal](https://esco.ec.europa.eu/en/use-esco/download), which provides occupations and linked skills in CSV and other formats. Its download flow requires selecting a package and accepting the portal statement; no ESCO archive is included in this build. Review the chosen dataset's terms and version before importing it. The current catalog has no external dataset license to attribute.

Interview feedback is simple structural coaching, not generative AI or expert evaluation. Resume extraction depends on selectable text and exact skill-name detection; scanned PDFs, synonyms, project quality, and credentials are not understood. The UI does not store resume files; only detected report metadata is persisted. Add HTTPS, rate limiting, token expiry/rotation, account deletion, stricter file scanning, backups, and a production secret/session strategy before public deployment. The current deployment setup is for local demonstration; public deployment still requires hosting configuration and persistent disk for SQLite.

## API overview

`POST /api/register`, `POST /api/login`, `GET /api/me`, `PUT /api/profile`, `GET /api/dashboard`, `GET /api/careers`, authenticated `GET /api/recommendations`, `GET /api/roadmap/{career_id}`, `PATCH /api/milestones/{id}`, `POST /api/resume`, `POST /api/interview`, `GET /api/health`. FastAPI `/docs` provides schemas and interactive calls.

## Deploy

Build the frontend with `npm run build` and serve `frontend/dist` from a static host. Run the backend with `uvicorn main:app --host 0.0.0.0 --port 8000`, set `VITE_API_URL` at frontend build time, configure the API CORS origins for the deployed frontend, and attach persistent storage to the SQLite DB path. Keep the API and frontend on HTTPS. Provider accounts, DNS, persistent volumes, and environment values must be configured by the deployer; no service is deployed by this repository.

## Project layout

```text
backend/       FastAPI app, SQLite schema, ML matcher, API tests
frontend/      React app, Playwright flow, resume test fixture
documentation/ Project report and verification notes
outputs/       Project report PDF and verified app screenshots
```

## Limitations

- The catalog has six manually authored career profiles, not a representative external labour-market dataset.
- Fit scores are relative ranking signals, not validated probabilities or job outcome predictions.
- Resume analysis detects exact skill phrases in selectable PDF text; it does not OCR scans or infer synonyms.
- Interview feedback is rule-based and does not assess factual correctness.
- Add token expiry, rate limiting, account deletion, file scanning, backups, HTTPS, and operational controls before public deployment.

## GitHub publication

The project can be pushed after you review the staged source and choose a repository URL. These commands are examples only; they do not run as part of setup:

```powershell
git remote add origin <GITHUB_REPOSITORY_URL>
git push -u origin main
```

No remote is configured and this project has not been published. Add a `LICENSE` file after choosing the license you want to grant.

## Project report

See [documentation/project-report.md](documentation/project-report.md) for the submission-oriented summary, system design, methodology, results status, and known limitations. No test or model metric is claimed unless actually measured.
