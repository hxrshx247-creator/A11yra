# A11yra

[![CI](https://github.com/hxrshx247-creator/A11yra/actions/workflows/ci.yml/badge.svg?branch=main)][ci] [![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**The problem:** when a Word handout has no title, undescribed images, or “click here” links, students who use a screen reader miss part of the lesson.

A11yra helps teachers find and repair those barriers, then share the result in a reader each student can adjust.

**[Try the live demo][demo]** · [Screenshots](#screenshots) · [Setup](#setup) · [Code map](#code-map) · [Submission evidence][evidence]

![A11yra home page with the headline Learning that fits every reader and buttons to upload a document or try a sample audit](docs/screenshots/landing.png)

## How it works

1. **Audit.** Upload a `.docx` and A11yra checks its title, language, headings, image descriptions, table headers, and link text.
2. **Fix.** Each finding explains what is wrong and why it matters. The teacher reviews and approves every change.
3. **Re-audit.** A second audit verifies which fixes worked.
4. **Share.** Export a repaired Word file or an offline HTML reader, or publish a learner link you can revoke.

## Screenshots

**The audit explains each barrier and who it affects.**

![Audit page listing six checks, four marked Needs attention, beside a finding for an image with no alt text](docs/screenshots/audit-findings.png)

**The teacher approves every fix.**

![Fix page with the image finding on the left and a form for approving its alt text on the right](docs/screenshots/approve-fix.png)

**Students adjust the page to suit them.**

![Stacks and Queues learner reader with the Low vision preset, high contrast, large text, and a table of contents](docs/evidence/reader-low-vision.png)

## Try it in two minutes

1. Open the [live demo][demo] and select **Try a messy handout** to start a guest audit of the Stacks and Queues lecture.
2. Choose **Review fix** on the title, language, image, and link findings. Apply the values in [the example result](#example-result).
3. Select **Re-audit document**, then **Run re-audit**. Check the verified fixes and select **Continue to export** to download and open the offline HTML reader.

## Example result

The Stacks and Queues sample went from **2 of 6 checks passed** to **6 of 6** after four verified repairs.

- **Document title** changed from missing to “Stacks and Queues.”
- **Default language** changed from missing to English (India), `en-IN`.
- **Image description** changed from missing to “Stacks remove the most recently added item first. Queues remove the earliest added item first.”
- **Link text** changed from “click here” to “Further reading on stacks and queues.”

| Original screen reader preview | Repaired screen reader preview |
| --- | --- |
| ![Original preview shows a missing title and language](docs/evidence/screen-reader-original.png) | ![Repaired preview shows Stacks and Queues as the title and en-IN as the language](docs/evidence/screen-reader-repaired.png) |

[Original Word file](docs/evidence/original-lecture.docx) · [Repaired Word file](docs/evidence/repaired-lecture.docx) · [Recorded results](docs/evidence/live-results.json)

Download a fresh offline HTML from the [live demo][demo] and open it in a browser to try the reading settings.

## Setup

Docker is the quickest way to run everything. To work on the code, run the API and frontend directly.

### Docker

Use Docker Compose 2.24 or newer. From the repository root, run this command.

```sh
docker compose up --build --wait
```

Open [the local A11yra app](http://127.0.0.1:5173/) and choose **Try a sample audit**. Create an account or sign in to open the lecture. Run `docker compose down` to stop the services. Docker volumes retain the local database and files.

### Run locally without Docker

Use Python 3.12 and Node.js 24, the versions used in CI. This setup uses SQLite and applies migrations at startup. Run the API and frontend in separate terminals.

<details>
<summary>Windows PowerShell</summary>

API terminal, from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

Frontend terminal, from the repository root:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

</details>

<details>
<summary>macOS or Linux</summary>

API terminal, from the repository root:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
../.venv/bin/python -m uvicorn app.main:app --port 8000
```

Frontend terminal, from the repository root:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

</details>

Both setups serve [the local A11yra app](http://127.0.0.1:5173/). The defaults work without an API key or mail provider. For configuration, see [the environment template](.env.example).

<details>
<summary>Use alternate ports</summary>

If the default ports are occupied, use the following commands after installing the dependencies. This example uses API port `8005` and Vite port `5175`.

API terminal, from `backend` (PowerShell):

```powershell
$env:A11YRA_PUBLIC_URL = 'http://127.0.0.1:5175'
$env:A11YRA_CORS_ORIGINS = 'http://127.0.0.1:5175'
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8005
```

Frontend terminal, from the repository root (PowerShell):

```powershell
$env:A11YRA_DEV_API_PORT = '8005'
npm.cmd --prefix frontend run dev -- --port 5175
```

Open [the local app on port 5175](http://127.0.0.1:5175/). Use that exact origin in `A11YRA_CORS_ORIGINS` so sign-in accepts requests from Vite. On macOS or Linux, use `export NAME=value` for the same variables, `../.venv/bin/python` in the API terminal, and `npm` in the frontend terminal.

</details>

## Code map

A Word file passes through the backend in this order: `core` validates it, `audit` finds barriers, `repair` applies approved fixes, `audit` runs again, and `export` builds the files learners receive.

| Path | What it does |
| --- | --- |
| [backend/app/audit/](backend/app/audit/) | The six checks, scoring, re-audit, and screen reader preview |
| [backend/app/repair/](backend/app/repair/) | Applies approved fixes to the working copy |
| [backend/app/export/](backend/app/export/) | Word, HTML, and ZIP exports, plus the page preview |
| [backend/app/product/](backend/app/product/) | Accounts, workspaces, saved documents, plans, and retention |
| [backend/app/core/](backend/app/core/) | Configuration, upload validation, and file storage |
| [backend/app/api/routes.py](backend/app/api/routes.py) | Audit, repair, and export API endpoints |
| [backend/migrations/](backend/migrations/) | Database migrations |
| [backend/tests/](backend/tests/) | Backend tests, using the sample documents in [backend/fixtures/](backend/fixtures/) |
| [frontend/src/pages/](frontend/src/pages/) | Teacher screens: upload, audit, fix, compare, and export |
| [frontend/src/components/](frontend/src/components/) | Shared interface components |
| [reader/](reader/) | The learner reader and the browser tests |
| [docs/](docs/) | Deployment, operations, accessibility testing, and [submission evidence][evidence] |

The stack is React, TypeScript, and Vite in front of FastAPI and python-docx. When running locally, the app serves [interactive API docs](http://127.0.0.1:5173/api/docs).

## Verification

[GitHub Actions][ci] runs these checks automatically on every push and pull request:

- Backend tests, linting, the TypeScript check, and the production build
- Browser tests of the teacher workflow and learner reader, including automated accessibility scans
- Color contrast checks
- Dependency audits, PostgreSQL migrations, and a full Docker Compose run

The [December 22, 2026 run](https://github.com/hxrshx247-creator/A11yra/actions/runs/51127299846) passed all four jobs, including **152 backend tests**, **12 browser tests**, and **132 contrast checks**. To run the checks yourself, see [CONTRIBUTING.md](CONTRIBUTING.md).

The project owner has also completed Word Accessibility Checker and browser zoom checks. **NVDA verification is still pending.** See the [manual accessibility checklist](docs/ACCESSIBILITY-TEST.md).

## What you can upload

Upload an educational **Word document (.docx)**, such as a lecture, syllabus, worksheet, or handout, or open the bundled sample. Documents can contain paragraphs, headings, images, tables, lists, and hyperlinks. A11yra validates the package and stores an original and a working copy.

For eligible findings, teachers can supply or approve a document title, default language tag, image description or decorative designation, descriptive link text, table header row, or heading level.

## What you get

- **Audit and verification results.** Six check results, findings with supporting evidence and repair guidance, a Word layout preview, and an approximate linear screen reader preview. Re-audit shows verified fixes, remaining findings, new findings, and items needing review.
- **Repaired Word document.** Download `a11yra-repaired.docx` with approved repairs. Applied fixes must be re-audited before downloading.
- **Offline HTML.** Download `a11yra-reader.html` and open the single file directly in a browser.
- **Offline HTML ZIP.** Download `a11yra-reader.zip`, extract it, and open `index.html`. The bundle includes the reader assets and document images.
- **Published learner link.** Share an HTML snapshot through a link that can expire or be revoked. Anyone holding a valid link can open the snapshot.

Both offline formats include a table of contents, heading navigation, image descriptions and table headers where available, and adjustable reading settings. Learners can select text sizes from **100% to 200%**, line spacing, light/dark/high contrast themes, font and spacing options, and motion preferences. The **Low vision**, **Dyslexia-friendly**, and **Focus** presets provide starting points.

The wider blue reading ruler follows pointer movements smoothly and also supports a keyboard-controlled position slider. Optional single-key shortcuts, keyboard help, saved preferences where browser storage is available, and read-along with a suitable local voice support navigation and reading. A print layout supports the browser's Print or Save as PDF function.

Deployments with advanced workspace tools enabled also provide audit history, workspace activity, dashboard summaries, activity and dashboard CSV exports, and an account-data JSON export.

## Privacy and limitations

Uploads and working copies are private. Working files expire after 24 hours by default. Audit history defaults to 7 days on free workspaces and 30 days on paid plans, subject to the deployment cap. Teachers can delete uploads and revoke published reader links. See the [security policy](SECURITY.md), [security notes](docs/SECURITY-NOTES.md), and [deployment guide](docs/DEPLOYMENT.md).

A11yra checks common barriers it can detect in a DOCX. Teachers still need to review reading order, the meaning of headings and descriptions, and complex content such as equations or scanned pages. The score measures the checks A11yra evaluated. A11yra does not certify WCAG conformance.

## History and credits

- The [first repository commit](https://github.com/hxrshx247-creator/A11yra/commit/79e6144) records the initial Word audit, repair, and export workflow on November 11, 2026.
- The [hackathon demo commit](https://github.com/hxrshx247-creator/A11yra/commit/c9a1732) records the sample lecture, screen reader previews, re-audit flow, and reader presets on November 12, 2026. Later commits added the formatted Word preview and finding highlights.
- A11yra uses React, Vite, FastAPI, python-docx, and Mammoth. The site bundles [Fraunces and Atkinson Hyperlegible Next](frontend/public/fonts) with their font licenses. Render hosts the demo.

[MIT license](LICENSE)

[demo]: https://a11yra-api.onrender.com/
[evidence]: docs/evidence/README.md
[ci]: https://github.com/hxrshx247-creator/A11yra/actions/workflows/ci.yml
