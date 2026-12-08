# SkillPath AI

SkillPath AI is a career-development web app. You upload your resume, and the app finds your skills and estimates your level in each one. It then compares those skills with a target IT or cybersecurity role and builds an ordered learning pathway with free resources to close the gap.

**Live app:** [mynotes-ae8c6.firebaseapp.com](https://mynotes-ae8c6.firebaseapp.com/login)

## Contents

- [Overview](#overview)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [Installation](#installation)
- [User manual](#user-manual)
- [API reference](#api-reference)
- [Testing and coverage](#testing-and-coverage)
- [CI/CD and deployment](#cicd-and-deployment)
- [Code review process](#code-review-process)
- [Performance benchmarks](#performance-benchmarks)
- [Known limitations](#known-limitations)
- [Repository structure](#repository-structure)
- [Licensing and acknowledgments](#licensing-and-acknowledgments)

## Overview

1. **Sign in** with email and password or with Google.
2. **Add your resume.** Upload a PDF or Word (.docx) file, or paste the text. The resume is read in memory and is never stored; only the results are saved.
3. **Check your skills.** Two JobBERT models (Zhang et al., 2022) tag skill and knowledge phrases. A catalog of 64 skills and 474 aliases matches those phrases to known skills, and each skill gets an estimated level from 0 (None) to 5 (Expert), with the reasons shown. You can change any level, add or remove skills, and match or leave out phrases the catalog didn't recognize.
4. **Choose a goal.** Pick one of 12 target roles built from O\*NET occupation data, and set how many hours a week you can study.
5. **Follow your pathway.** The app orders the steps so prerequisites come first and the most important ready step is next. Each step lists resources (41 of the 42 are free). Marking a step done updates your readiness and the weeks left.

The AI only suggests: your own levels always replace the model's estimates, and those levels drive the gap analysis and the pathway.

## Technology stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| Front end | React 19, React Router 7, Redux Toolkit | User interface, routing and app state |
| Build and quality | Vite 8, Biome, Vitest | Development server, production build, lint and unit tests |
| Styling | Bootstrap 5, Font Awesome | Layout and icons |
| Back end | Firebase Cloud Functions (2nd gen), Python 3.14, `us-central1` | Callable functions for analysis, goals and account deletion |
| AI models | [jjzha/jobbert_skill_extraction](https://huggingface.co/jjzha/jobbert_skill_extraction), [jjzha/jobbert_knowledge_extraction](https://huggingface.co/jjzha/jobbert_knowledge_extraction) via Hugging Face Transformers and CPU-only PyTorch | Tag skill (soft) and knowledge (hard) phrases in resume text |
| Document parsing | pypdf, python-docx | Read text from PDF and Word files in memory |
| Data | Firebase Realtime Database | Per-user results, levels, goals and progress |
| Authentication | Firebase Authentication (email/password, Google) | Sign-in; every function and database rule requires it |
| Hosting | Firebase Hosting | Serves the built web app |
| Occupational data | O\*NET Web Services | Source of the 12 target roles (built offline into `roles.json`) |
| CI/CD | GitHub Actions | Lint, test and build on every pull request; deploy on merge to `main` |

## Architecture

```mermaid
flowchart LR
    B["Web app (React + Vite)<br/>Firebase Hosting"] -->|sign in| AUTH[Firebase Authentication]
    B -->|reads own record, saves levels and progress| DB[("Realtime Database<br/>users/{uid}")]
    B -->|callable functions, resume sent in the request| FN["Cloud Functions 2nd gen<br/>Python 3.14, us-central1"]
    FN -->|two JobBERT models| HF[Hugging Face model files]
    FN -->|saves results only| DB
    FN --> CAT["Catalog JSON<br/>64 skills, 12 roles, 42 resources"]
    ONET[O*NET Web Services] -.->|offline script| CAT
    GH[GitHub Actions] -->|build and deploy on merge to main| B
```

### Resume pipeline (`get_resume_dashboard`)

1. **Read.** The file (base64) or pasted text arrives inside the request and is turned into text in memory. Nothing is written to Cloud Storage.
2. **Check.** `resume_check.py` scores whether the text looks like a resume. A clear "not a resume" stops here, before the expensive models run, unless the user chooses to continue.
3. **Extract.** Both JobBERT models tag the text (B/I/O token labels). Phrases scoring below 0.55 are dropped, and the rest are matched to catalog skills through their aliases. If the models can't load, the catalog matcher works alone and the load is retried after 300 seconds.
4. **Estimate levels.** Each skill gets a level from 0 to 5 based on years of experience, how often it's mentioned and related evidence, with the reasons saved alongside it.
5. **Save.** The skills (with short evidence lines), education, resume check, file name and character count are saved under `users/{uid}/resumeAnalysis`. The resume text is not kept.

### Gap analysis and pathway (`select_target_role`)

- **Readiness** = Σ min(have, need) × importance ÷ Σ need × importance across the role's required skills.
- **Pathway order:** Kahn's topological sort with a priority heap. Prerequisites always come first; among the steps that are ready, the highest priority is the one with the greatest importance × gap (boosted for interests), plus a bonus for steps that unlock others. The steps are grouped into up to three phases of similar total hours.

### Data model (Realtime Database)

All data lives under `users/{uid}`. The root denies all access, and a user can read only their own record.

| Key | Written by | Contents |
| --- | --- | --- |
| `name`, `email`, `phone`, `color` | User | Profile details (length-limited strings) |
| `resumeAnalysis`, `resumeRevision` | Cloud Function | Saved analysis results; the user can only delete them |
| `skillLevels/{skillId}` | User | Whole number 0–5 that replaces the model's estimate |
| `skillAddedAt/{skillId}` | User | When a skill was added by hand |
| `dismissedPhrases/{phrase}` | User | Unrecognized phrases the user left out |
| `profile` | Cloud Function | Target role, latest analysis ID, last update |
| `analyses/{analysisId}` | Cloud Function | Gap analysis and pathway |
| `progress/{analysisId}/{skillId}` | User | When a pathway step was marked done (only if that analysis exists) |

Cloud Storage rules deny all reads and writes. The bucket is only touched by `delete_my_account`, which removes files that versions before resume privacy left behind.

## Installation

### Prerequisites

| Tool | Version | Needed for |
| --- | --- | --- |
| Git | any recent | Cloning the repository |
| Node.js and npm | 24 or later (CI tests 24.x and 26.x) | Web app |
| Python | 3.14 (the Cloud Functions runtime and the CI version) | Cloud Functions and Python tests |
| Firebase CLI | latest: `npm install -g firebase-tools` | Emulators and deployment |
| Java JDK | 11 or later | Only for the local Firebase emulators |

### 1. Clone and install the web app

```bash
git clone https://github.com/bryanhirano/SkillPath.git
cd SkillPath
npm ci
```

### 2. Add the Firebase web configuration

Create a file named `.env` in the repository root. Copy the values from the Firebase console: **Project settings → General → Your apps → SDK setup and configuration**.

```bash
VITE_FIREBASE_API_KEY=...
VITE_FIREBASE_AUTH_DOMAIN=...
VITE_FIREBASE_DATABASE_URL=...
VITE_FIREBASE_PROJECT_ID=...
VITE_FIREBASE_STORAGE_BUCKET=...
VITE_FIREBASE_MESSAGING_SENDER_ID=...
VITE_FIREBASE_APP_ID=...
VITE_FIREBASE_MEASUREMENT_ID=...
```

`.env` and `*.local` files are listed in `.gitignore`. Never commit them.

### 3. Set up the Cloud Functions environment

The Firebase CLI expects the virtual environment at `functions/venv`.

```bash
cd functions
python3.14 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt   # includes CPU-only PyTorch, a large download
pip install pytest pylint         # development tools used by CI
cd ..
```

### 4. Run the app

**Option A: against the live Firebase project** (needs access to `mynotes-ae8c6`):

```bash
npm run dev
```

Open the address that Vite prints (usually `http://localhost:5173`).

**Option B: fully local with the Firebase emulators:**

1. Add `VITE_USE_FIREBASE_EMULATORS=true` to a root `.env.local` file. The web app then connects to the Auth (9099), Database (9000) and Functions (5001) emulators.
2. Optionally, add `SKILLPATH_NER=off` to `functions/.env.local` to skip downloading the two 430 MB models. The catalog matcher still finds skills.
3. Start the emulators and the web app in two terminals:

```bash
firebase login
firebase emulators:start     # Emulator UI at http://localhost:4000
npm run dev                  # second terminal
```

The emulated database starts empty, so create an account in the app first.

### 5. Check your setup

```bash
npm run lint                                   # Biome
npm test                                       # Vitest: 30 tests
npm run build                                  # production build in dist/
pylint --source-roots=functions $(git ls-files '*.py')
cd functions && python -m pytest               # 96 tests, 112 subtests
```

### Environment variables

| Variable | Where | Purpose |
| --- | --- | --- |
| `VITE_FIREBASE_*` | root `.env` | Firebase web configuration (required) |
| `VITE_USE_FIREBASE_EMULATORS` | root `.env.local` | `true` connects the dev server to the emulators |
| `SKILLPATH_NER` | `functions/.env.local` or function environment | `off` disables the JobBERT models (catalog matcher only) |
| `SKILLPATH_NER_MODELS` | same | Comma-separated Hugging Face model IDs to use instead of the two defaults |
| `ONET_API_KEY` | your shell or `functions/.env` | Only for `functions/scripts/build_roles_from_onet.py` |

To rebuild the role catalog from O\*NET:

```bash
cd functions
python scripts/build_roles_from_onet.py --dry-run   # print the changes, write nothing
python scripts/build_roles_from_onet.py             # rewrite skillpath/data/roles.json
```

## User manual

| Page | What you do there |
| --- | --- |
| **Sign in / Create account** (`/login`, `/new`) | Sign in with email and password or **Continue with Google**. New accounts need a first name, last name, email and a password of at least 6 characters. **Forgot your password?** sends a reset email. |
| **Resume** (`/resume`) | Upload a PDF or .docx file under 5 MB (older .doc files aren't supported; PDFs can have up to 50 pages), or paste up to 100,000 characters. The first read can take up to a minute while the models load. If the document doesn't look like a resume, the app explains why and offers **Use a different file** or **It's my resume, continue**. You can also skip this step and add skills by hand. |
| **Skills** (`/skills`) | Review each skill found, with its level (None, Awareness, Beginner, Intermediate, Advanced or Expert) and **How we estimated** it. Change a level, **Go back to the estimate**, remove a skill, or add one by typing its name (for example Docker or Splunk). Phrases the models found but the catalog didn't recognize can be matched to a skill or left out. |
| **Goal** (`/goal`) | Optionally enter your current role, pick one of the 12 target roles (each shows its O\*NET code and number of required skills), set the hours you can study each week (1–40, default 6), and select **Build my pathway**. |
| **Pathway** (`/training`) | Steps are grouped into up to three phases, each with resources, hours and the readiness you'll reach. **Mark as done** updates "Where you stand", your projected readiness and the weeks left. "Also worth exploring" lists optional extras. If you change your skills, the pathway is rebuilt and steps you marked done are kept. |
| **Dashboard** (`/dashboard`) | Shows your readiness for the target role, your skills and your goal. **Replace resume** starts a new analysis. |
| **Account** (`/account`) | Shows what SkillPath stores about you. **Delete my account** asks for your password (or a Google sign-in) again, then deletes your data and your login. |

## API reference

The web app calls five Firebase **callable** functions (HTTPS) in `us-central1`. Every function requires a signed-in user and works only on that user's own data.

```js
import { getFunctions, httpsCallable } from "firebase/functions";

const fn = httpsCallable(getFunctions(undefined, "us-central1"), "get_resume_dashboard", { timeout: 300000 });
const { data } = await fn({ resume: { fileName: "cv.pdf", file: base64 } });
```

| Function | Memory, CPU | Concurrency | Timeout | Source |
| --- | --- | --- | --- | --- |
| `get_resume_dashboard` | 4 GiB, 2 | 1 | 300 s | `functions/main.py` |
| `identify_resume_skills` | default | default | default | `functions/main.py` |
| `list_target_roles` | default | default | default | `functions/target_job.py` |
| `select_target_role` | 4 GiB, 2 | 1 | 300 s | `functions/target_job.py` |
| `delete_my_account` | default | default | default | `functions/account.py` |

All functions run with `max_instances=10`. Every function can return `unauthenticated` if the caller isn't signed in.

### `get_resume_dashboard`

Analyzes a new resume, or returns the results saved from the last one.

- **Request:** `{ resume?: { fileName, file } | { text }, acceptNonResume?: boolean }`. `file` is base64. Send `acceptNonResume: true` with the same document after the user chooses to continue past "not a resume". Leave out `resume` to get the saved results.
- **Response:** `{ status, cached, cacheVersion, resumeRevision, generatedAt, source: { fileName, characterCount }, skills[], unmapped[], model, analysis, resumeCheck: { verdict, score, reasons, accepted } }`. Each skill has `skillId`, `name`, `category`, `level`, `estimatedLevel`, `userSet`, `levelReasons`, `evidence` and `confidence`.
- **Errors:** `invalid-argument` (missing, unreadable, too large or wrong file type); `failed-precondition` with `details.reason = "not_a_resume"`, `reasons` and `score`; `not-found` (no saved results yet); `aborted` (a newer upload finished first); `internal`.

### `identify_resume_skills`

Returns the skills from the last saved analysis, with the user's own levels applied.

- **Request:** `{}`
- **Response:** `{ status, skills[], unmapped[] (up to 15 { text, count }), model }`
- **Errors:** `not-found` if no resume has been analyzed.

### `list_target_roles`

Returns everything the Goal and Skills pages need to pick a role and add skills.

- **Request:** `{}`
- **Response:** `{ status, roles[] ({ id, title, onetCode, onetTitle, requirementCount }), skills[] ({ id, name, category, aliases }), categories, catalogVersion, savedTarget, latestAnalysisId, latestAnalysis }`

### `select_target_role`

Saves the target role and, if skills are sent, runs the gap analysis and builds the pathway.

- **Request:** `{ target: { roleId } | { title, jobDescription }, skills?: [{ skillId, level }], preferences?: { hoursPerWeek, pace, formats, freeOnly, interests }, currentRole? }`. Job descriptions are limited to 20,000 characters.
- **Response:** `{ status, target, analysisId, analysis }`. `analysis` includes `requirements`, `inputSkills`, `preferences`, `pathway` (steps and phases), `electives` and `summary`, and it is also saved under `users/{uid}/analyses/{analysisId}`.
- **Errors:** `invalid-argument` (unknown role or invalid input).

### `delete_my_account`

Deletes the user's database record, any files left in Storage, and the login.

- **Request:** `{}`. The user must have signed in within the last five minutes.
- **Response:** `{ status: "success", filesDeleted }`
- **Errors:** `failed-precondition` with `details.reason = "requires_recent_login"`; `internal` (safe to retry: each step can be repeated).

## Testing and coverage

| Suite | Command | Result on `main` (commit `3879a61`) |
| --- | --- | --- |
| Python unit tests (pytest) | `cd functions && python -m pytest` | 96 passed, 112 subtests passed |
| Front-end unit tests (Vitest) | `npm test` | 30 passed in 6 files |
| Python lint | `pylint --source-roots=functions $(git ls-files '*.py')` | Passes in CI |
| Web lint and format | `npm run lint` (`biome ci`) | Passes in CI |

Some tests break things on purpose and check that the system recovers:

- `test_model_failure_falls_back_to_catalog`
- `test_one_model_failing_keeps_the_other`
- `test_failed_load_is_retried_after_the_wait_not_before`
- `test_repeating_after_a_partial_delete_finishes_the_job`
- `progress.test.js`, which checks that the web app's readiness and step updates match numbers produced by the Python engine (`progress.fixture.json`)

### Coverage

**Python: 85.6% of executable lines (2,143 of 2,503)**, measured on commit `3879a61` with Python's built-in `trace` module. No extra package is needed:

```bash
cd functions
python -m trace --count --summary --missing --coverdir=/tmp/cov --module pytest -q
```

| Module | Lines | Covered |
| --- | ---: | ---: |
| `skillpath/education.py` | 184 | 99.5% |
| `skillpath/onet_roles.py` | 152 | 98.7% |
| `skillpath/resume_check.py` | 109 | 97.2% |
| `skillpath/engine.py` | 61 | 93.4% |
| `skillpath/extraction.py` | 435 | 92.4% |
| `skillpath/resume_input.py` | 95 | 91.6% |
| `skillpath/gap.py` | 116 | 91.4% |
| `skillpath/occupations.py` | 23 | 91.3% |
| `skillpath/pathway.py` | 307 | 90.9% |
| `account.py` | 55 | 89.1% |
| `main.py` | 220 | 88.2% |
| `skillpath/catalog.py` | 213 | 86.4% |
| `skillpath/targets.py` | 79 | 86.1% |
| `skillpath/onet_job_profiler.py` | 345 | 62.3% |
| `skillpath/text_extract.py` | 52 | 40.4% |
| `target_job.py` | 56 | 35.7% |
| **Total** | **2,503** | **85.6%** |

The lowest three are the live O\*NET API client (which the tests don't call), text clean-up helpers, and the target-role handlers, which are tested through `skillpath/targets.py` rather than directly.

**Front end:** coverage isn't measured yet. To measure it, run `npm install -D @vitest/coverage-v8`, then `npx vitest run --coverage`.

There are no end-to-end browser tests of the full upload flow.

## CI/CD and deployment

| Workflow | File | Runs on | What it does |
| --- | --- | --- | --- |
| **CI** | `.github/workflows/integration-check.yml` | Every pull request to `main` and every push to `main` | **build** (Node 24.x and 26.x): `npm ci`, `npm run lint`, `npm test`, `npm run build`. **pylint** (Python 3.14): install requirements, run pylint on every tracked `.py` file, run pytest. |
| **Deploy to Firebase Hosting on merge** | `.github/workflows/deploy-on-merge-to-main.yml` | Push to `main` | `npm ci && npm run build`, then deploys `dist/` to the live Hosting channel of `mynotes-ae8c6` |

Cloud Functions and security rules are deployed by hand from a machine that is signed in to the project:

```bash
firebase use default                                   # mynotes-ae8c6, from .firebaserc
firebase deploy --only functions,database,storage
npm run build && firebase deploy --only hosting        # manual Hosting deploy, if ever needed
```

`firebase.json` serves `dist/` with a rewrite of every path to `/index.html`, so React Router handles the routes.

## Code review process

1. Changes are made on the `dev` branch (or a feature branch) and pushed to GitHub.
2. A pull request into `main` triggers the CI workflow, which runs four checks: build on Node 24.x, build on Node 26.x, and the Python job (pylint and pytest).
3. The team reviews the changes together in a weekly call. A teammate merges the pull request once the checks pass and the review is agreed.
4. The merge to `main` deploys the web app automatically.

**Example:** [Pull request #8](https://github.com/bryanhirano/SkillPath/pull/8) (`bryanhirano/dev` → `main`) was merged by `emiliomacias20` as commit `3879a61` on December 5, 2026, with 4/4 checks passing and the note "Merge has been reviewed and agreed upon."

## Performance benchmarks

These numbers were measured on the production deployment in December 2026.

| Measure | Tool | Result |
| --- | --- | --- |
| Dashboard page load | Chrome Lighthouse (performance) | Score 98; First Contentful Paint 0.7 s; Largest Contentful Paint 0.7 s; Total Blocking Time 0 ms; Cumulative Layout Shift 0; Speed Index 1.6 s |
| `list_target_roles` (5 calls) | Chrome DevTools, Network tab | 259–416 ms |
| New resume analysis (`get_resume_dashboard`) | Chrome DevTools, Network tab | 39.29 s for one upload |
| `select_target_role` | Cloud Run console | p50 52 ms; p95 under 0.1 s; 5xx error rate 0.144% |
| `get_resume_dashboard` (saved and new results combined) | Cloud Run console | p50 99 ms; p95 about 88 s |
| `get_resume_dashboard` latency chart, December 5, 2026 | Cloud Run console | p95 1.21 min (p99 1.28 min) at 4:05 PM; p95 2.95 min (p99 3.03 min) at 9:35 PM |
| Load test | Team test | 11 of 11 uploads succeeded at light load. In a burst of 10 simultaneous uploads, 8 succeeded (55 s on average) and 2 timed out waiting for an instance. |

Functions that don't run the models answer in under half a second. The JobBERT models (about 430 MB each) are the bottleneck: each instance handles one analysis at a time, and a cold instance has to download and load both models first.


## Repository structure

```text
SkillPath/
├── .github/workflows/
│   ├── integration-check.yml          # CI: lint, test and build (Node + Python)
│   └── deploy-on-merge-to-main.yml    # Deploy Hosting on merge to main
├── functions/                         # Python Cloud Functions
│   ├── main.py                        # get_resume_dashboard, identify_resume_skills
│   ├── target_job.py                  # list_target_roles, select_target_role
│   ├── account.py                     # delete_my_account
│   ├── requirements.txt
│   ├── scripts/build_roles_from_onet.py
│   ├── skillpath/                     # Engine: input, check, extraction, gap, pathway
│   │   └── data/                      # skills.json, roles.json, resources.json, O*NET data
│   └── tests/                         # pytest suite (96 tests)
├── skillpath-ai/src/                  # React web app
│   ├── components/                    # Pages: Login, ResumeUpload, ResumeSkills, GoalPage, Training, ResumeDashboard, AccountPage
│   ├── backend/                       # Firebase calls, progress and readiness logic
│   ├── actions/, reducers/, store.jsx # Redux state
│   └── *.test.js(x)                   # Vitest suite (30 tests)
├── index.html                         # Vite entry point
├── vite.config.ts, biome.json, package.json
├── firebase.json, .firebaserc         # Firebase services, emulators and Hosting
├── database.rules.json                # Realtime Database rules
└── storage.rules                      # Storage rules (deny all)
```

## Licensing and acknowledgments

This project includes information from [O*NET Web Services](https://services.onetcenter.org/) by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA). Used under the [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) license. O*NET® is a trademark of USDOL/ETA. This project has modified all or some of this information. USDOL/ETA has not approved, endorsed, or tested these modifications.

The skill and knowledge models come from: Zhang, M., Jensen, K. N., Sonniks, S. D., & Plank, B. (2022). SkillSpan: Hard and soft skill extraction from English job postings. *Proceedings of NAACL-HLT 2022*, 4962–4984. https://doi.org/10.18653/v1/2022.naacl-main.366. Model licenses belong to their authors, as stated on each Hugging Face model card.

React, Vite, Firebase, Bootstrap, Redux, PyTorch, Transformers and the other packages keep their own licenses and terms.

SkillPath gives informational guidance only. Its readings of resumes, skill levels and gaps don't guarantee employment, qualification or career outcomes.
