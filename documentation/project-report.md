# PathPilot - SVC Buildathon 2026 Project Report

**Project title:** PathPilot: Career Compass  
**Selected challenge:** Problem Statement 01 - AI-Powered Education & Career Intelligence Platform  
**Buildathon:** SVC AI/ML Buildathon 2026

## 1. Project Overview

PathPilot is a locally runnable student career exploration and planning MVP. A student can save an education and skills profile, explore ranked career paths, review skill matches and gaps, track a learning roadmap, analyze a text-based PDF resume, and practice career-specific interview questions. The project keeps recommendation scores inspectable and does not present them as validated career outcomes.

## 2. Problem Statement

SVC's official Problem Statement 01 is **AI-Powered Education & Career Intelligence Platform**. It lists career recommendation, resume analysis, personalized learning paths, and interview preparation among its possible areas. PathPilot selects those career-planning areas. Its resume and interview functions are text extraction and rule-based coaching, respectively; they are not generative AI systems. See the [official SVC Buildathon challenge and submission guide](https://www.svctechai.com/buildathon.html).

The project framing is that students may need help relating their current skills and interests to career directions and concrete next steps. The project does not claim to cover every feature listed in the official problem statement, such as admissions assistance, student management, or performance prediction.

## 3. Proposed Solution

PathPilot turns a student's profile into an explainable exploration workflow:

- Save education, a career goal, skills, and interests.
- Compare the profile against six illustrative career entries and show matched and missing skills.
- Create a staged roadmap and persist completed milestones.
- Extract recognized skill phrases from a selectable-text PDF and show a relative career fit.
- Practice a career-specific question and receive structure-focused feedback.

## 4. System Architecture

```text
React + Vite browser client
        | JSON and multipart HTTP; bearer-token authorization
        v
FastAPI REST service
   | SQLite: accounts, profiles, skills, roadmaps, analysis metadata, interview sessions
   | scikit-learn: TF-IDF career similarity and skill-overlap ranking
   ` PyMuPDF: selectable PDF text extraction
```

The frontend is a React single-page app. Its pages are local app state within the root route: Overview, Explore careers, My roadmap, Resume review, Interview practice, and My profile. FastAPI defines the JSON schemas and validation. SQLite schema is created and career data seeded when the backend module starts. Foreign keys link profiles, student skills/interests, milestones, analyses, and interview sessions to users; skills and career requirements use join tables. The app uses direct SQLite queries rather than an ORM.

## 5. Technologies and Tools Used

| Area | Tools |
| --- | --- |
| Frontend | React, JavaScript, CSS, React Router, Recharts, Vite |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Database | SQLite |
| Career ranker | scikit-learn TF-IDF and cosine similarity, plus explicit skill overlap |
| Resume processing | PyMuPDF |
| Verification | Python unittest, FastAPI TestClient, Playwright |
| Local packaging | Docker and Docker Compose configuration |

The tested local environment used Python 3.14.6, Node.js 24.21.0, and npm 11.19.0. Vite 8's declared Node requirement is Node 20.19+ or 22.12+.

## 6. Implementation Methodology

Registration validates email and an eight-character password minimum, hashes passwords with salted PBKDF2-HMAC-SHA256, creates a profile row, and returns a bearer token. Login verifies the password and rotates the active token. Logout calls an authenticated endpoint that clears the token in SQLite; the revoked token no longer authorizes requests. Profile updates replace the student's skill and interest sets and persist education, goal, and name.

The dashboard and career explorer use the authenticated recommendations endpoint. Career detail exposes matches, gaps, and catalog projects. Roadmap requests create idempotent milestones from the selected career's skills and projects; a separate endpoint toggles completion. Resume uploads are limited to PDF files up to 5 MB, parsed in memory, and not stored; only report metadata is saved. Interview prompts come from the career catalog; feedback uses answer length and simple discourse cues.

## 7. AI/ML Model Details

`backend/ml.py` uses scikit-learn's `TfidfVectorizer` with English stop words and unigram/bigram features. Each career document includes its title, category, description, required skills, and interest labels. A student's skills and interests are transformed with the same vectorizer and compared to career documents using cosine similarity. The displayed score combines 30% cosine similarity and 70% exact required-skill coverage. Matched and missing skills are listed separately using case-insensitive exact skill names.

This is a small content-based text-similarity ranker with a deterministic skill-overlap component. It is not a supervised outcome classifier and was not trained on student-to-career labels. The weight blend is heuristic. The automated tests verify bounded/sorted results, match explanations, and different rankings for two example profiles; they do not measure recommendation accuracy, relevance, calibration, fairness, or employment outcomes.

## 8. Dataset Information

The version-controlled `backend/careers.json` file contains six manually authored illustrative careers, each with skills, interests, descriptions, project ideas, and interview prompts. No external career archive, user dataset, or labelled training/evaluation dataset is bundled. User profiles are stored as application data and are not used to train the ranker. The European Commission ESCO classification is a possible future source for a broader, licensed and versioned taxonomy; it has not been downloaded or used in this project.

## 9. API Integrations

The frontend calls the local FastAPI service at `VITE_API_URL`. There are no third-party AI, analytics, or authentication API integrations. Authenticated endpoints use `Authorization: Bearer <token>`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | API health check |
| `POST` | `/api/register` | Create account and session |
| `POST` | `/api/login` | Verify credentials and issue a session |
| `POST` | `/api/logout` | Revoke current session token |
| `GET` | `/api/me` | Read the current profile |
| `PUT` | `/api/profile` | Create/update profile fields, skills, interests |
| `GET` | `/api/dashboard` | Profile completion, summary, recommendations, progress |
| `GET` | `/api/careers` | Read the career catalog |
| `GET` | `/api/recommendations` | Rank careers for the signed-in profile |
| `GET` | `/api/roadmap/{career_id}` | Create/read career milestones |
| `PATCH` | `/api/milestones/{id}` | Toggle milestone completion |
| `POST` | `/api/resume` | Analyze a text-based PDF upload |
| `POST` | `/api/interview` | Evaluate an answer to a catalog prompt |

Interactive API schemas are available at `/docs` when the local backend is running. The backend has no `/` route; `/` returns 404 by design, while `/api/health` is the health endpoint.

## 10. Screenshots of the Application

These are actual Playwright captures of the local application. The dashboard uses a synthetic test profile.

![PathPilot landing page](../outputs/PathPilot-Landing.png)

![PathPilot student dashboard](../outputs/PathPilot-Dashboard.png)

## 11. Challenges Faced

- A short password originally reached Pydantic validation and returned a structured 422 error that the frontend rendered as `[object Object]`. The form now validates the matching eight-character minimum and the API client formats structured validation errors.
- Logout initially cleared only browser storage. It now also revokes the active server-side token; backend and browser checks confirm that the old token is rejected and re-login succeeds.
- Scanned PDFs contain images instead of selectable text. PathPilot reports this clearly but does not include OCR; text-based exports are required.
- No labelled career outcome data is available, so the project uses an inspectable heuristic and makes no accuracy claim. Optional Google Fonts may be blocked in offline environments; the UI falls back to system fonts.

## 12. Future Enhancements

- Confirm the target deployment configuration, add HTTPS, rate limiting, token expiry, token hashing or secure cookies, account deletion, and database backups.
- Broaden the career taxonomy with a reviewed and licensed data source; evaluate relevance and calibration on a consented, representative, student-level held-out dataset before changing score weights.
- Add OCR and more robust skill synonyms to resume analysis, with file scanning and explicit retention controls.
- Expand interview feedback beyond structural cues and distinguish automated coaching from expert evaluation.
- Review the official submission form and its required participant/project details before submitting.

## Verification Evidence

Verification on 2026-12-14:

- **Backend:** 9/9 tests passed. Coverage includes registration, login, logout/revocation, profile create/update/persistence, structured password validation, two distinct recommendation profiles, skill gaps, PDF type/content/size validation, roadmap generation/progress persistence, interview responses, and ranker properties.
- **Browser:** 1/1 Playwright flow passed against the running API and frontend. It covered password validation, registration, profile, career exploration, skill gaps, roadmap progress, valid/invalid PDF upload, interview practice, logout, login again, and a 390-pixel view with no horizontal overflow. No unexpected application console or page errors were found. The deliberately invalid PDF returned 415; the optional Google Fonts request was denied in the offline test environment.
- **Build and dependencies:** clean offline `npm ci` passed; `npm audit --offline` reported zero vulnerabilities; `npm ls --depth=0` and `pip check` passed. The production frontend build passed with a 705 kB minified JavaScript chunk warning and React Router notices.
- **Live startup:** Vite returned HTTP 200, FastAPI `/api/health` returned `{"status":"ok"}`, and the loaded OpenAPI schema included `/api/logout`. The API root returned the expected 404 because no root route is defined.

The official SVC guide requests one PDF or DOCX up to 10 MB and names twelve documentation sections. This report is a PDF under that limit and covers those sections. The guide also requires a public GitHub repository link with a README, source, dependency files, and no committed secrets. This workspace has an empty local `main` branch but no commit or remote; no GitHub repository has been created or published. The final submission must wait until the source is reviewed, committed, and published by the project owner.

## Conclusion

PathPilot's core local flows are implemented and verified. The project provides career exploration and structured coaching as a demo, not a validated labor-market predictor or production service. The main remaining work is external submission and deployment preparation, broader evaluation, and stronger session/data controls.
