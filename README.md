# CuraGraph AI – Elder Care POC

A proof of concept for an elder care platform by Arva Tech. It stores resident records, ingests care documents, extracts candidate facts with Claude, and lets a nurse approve or reject each fact before it enters a Temporal Knowledge Graph.

## 1. Progress

| Phase | Ticket | Scope | Status |
|---|---|---|---|
| 1 | Task 1 | Login for 3 roles, role permissions (backend and UI) | Done. T1.1 to T1.5 passed. |
| 1 | Task 2 | Create and list residents | Built. T2.x results to be recorded. |
| 1 | Task 3 | Document upload and text extraction (pypdf, python-docx, plain read, Claude for scanned PDFs) | Built. T3.x results to be recorded. |
| 2 | Ticket 4 | Ontology registry and validation, version shown in sidebar | **Closed.** T4.1 to T4.9 passed. |
| 2 | Ticket 5 | Temporal graph in Neo4j: fact model, current, point-in-time and history queries, uniqueness constraints | **Closed.** T5.1 to T5.8 and the 15 Dec check passed. Constraints must move into app startup code. |
| 2 | Ticket 6 | Fact extraction: Claude proposes facts, each is validated and saved as a candidate. Nothing reaches Neo4j. | **Partly done.** T6.1 to T6.6 pass (pytest). T6.7 passed for a text PDF. T6.8 and T6.9 pending. |
| 2 | Ticket 7 | Human review: Approve and Reject, status filter, source quote, decision log | **Partly done.** Approve and Reject work. A repeat decision returns 409. Edit, T7.7 to T7.9 pending. |
| 2 | Ticket 8 | Write approved facts to Neo4j with supersession and medicine matching | Not started |
| 2 | Ticket 8b | Conflict detection (for example, document age 68 vs date of birth 1946) | Not started |
| 2 | Ticket 9 | Ontology amendments by care manager, new ontology versions, manual reprocessing | Not started |
| 2 | Semantica | Spike on matching and conflicts, during Ticket 8 | Not started (agreed) |

Test cases and results are recorded in `phase1-tickets.md` and `phase2-tickets.md`.

### Role permissions

| Action | Care Manager | Registered Nurse | Caregiver |
|---|---|---|---|
| View residents, documents, candidates | Yes | Yes | Yes |
| Create resident | Yes | Yes | No |
| Upload file | Yes | Yes | No |
| Run fact extraction | Yes | Yes | No |
| Approve or reject a fact | Yes | Yes | No |
| Approve an ontology change (Ticket 9) | Yes | No | No |

The backend enforces these rules. The UI only hides buttons.

### Fact statuses

| Status | Meaning | Next step |
|---|---|---|
| `unverified` | Valid under the ontology, waiting for review | Nurse approves or rejects |
| `approved` | Confirmed by a nurse | Ticket 8 writes it to Neo4j |
| `rejected` | Rejected by a nurse, or invalid values on a known type | None |
| `needs_amendment` | Type or field not in the ontology | Care manager (Ticket 9) |
| `written` | Stored in Neo4j | None |

Only `unverified` facts can be approved or rejected. Any other status returns HTTP 409.

---

## 2. File structure

```
elder-care-poc/
├── README.md                          (this file)
├── phase1-tickets.md                  (Phase 1 tickets, tests, results)
├── phase2-tickets.md                  (Phase 2 tickets, tests, results)
├── temporal-graph-exploration.md      (Ticket 5 design note)
│
├── backend/
│   ├── .env                           (secrets, NOT committed)
│   ├── requirements.txt
│   ├── seed.py                        (creates 3 test users)
│   ├── test_neo4j.py                  (checks Neo4j connection)
│   ├── care.db                        (SQLite database, created at first run, NOT committed)
│   ├── uploads/                       (uploaded files, created at first run, NOT committed)
│   ├── ontology/
│   │   └── elder_care_ontology_v1.0.0.json   (starter ontology, version 1.0.0)
│   ├── tests/
│   │   ├── test_ontology.py           (T4.1 to T4.8, 9 tests)
│   │   └── test_extraction.py         (T6.1 to T6.6, 8 tests, fake model, no API calls)
│   └── app/
│       ├── __init__.py
│       ├── main.py                    (FastAPI app, CORS, startup checks, router registration)
│       ├── auth/
│       │   ├── models.py              (DB engine, session, Base, users table)
│       │   ├── security.py            (password hashing, JWT)
│       │   ├── permissions.py         (single permission map: role → actions)
│       │   ├── deps.py                (get_db, get_current_user, require_permission)
│       │   └── routes.py              (/auth/login, /auth/me, /auth/permissions)
│       ├── residents/
│       │   ├── models.py              (residents table)
│       │   ├── schemas.py             (input validation, output format)
│       │   └── routes.py              (/residents GET and POST)
│       ├── documents/
│       │   ├── models.py              (documents table)
│       │   ├── schemas.py             (output format, no server path)
│       │   ├── extract.py             (text extraction: pypdf, python-docx, txt, Claude)
│       │   └── routes.py              (/residents/{id}/documents GET and POST)
│       ├── ontology/
│       │   ├── registry.py            (load, validate entities and relationships)
│       │   ├── models.py              (ontology_versions table)
│       │   ├── startup.py             (records active version at startup)
│       │   └── routes.py              (/ontology/active)
│       ├── graph/                     (Neo4j client and queries, to be written into app code in Ticket 5/8)
│       ├── extraction/
│       │   ├── models.py              (extraction_runs, fact_candidates)
│       │   ├── prompt.py              (prompt built from the ontology)
│       │   ├── claude_extractor.py    (calls Claude)
│       │   ├── pipeline.py            (parse, classify, save, record run)
│       │   └── routes.py              (extract, runs, candidates)
│       └── review/
│           ├── models.py              (review_log table)
│           └── routes.py              (approve, reject)
│
└── frontend/
    └── my-project/
        ├── index.html
        ├── package.json
        ├── vite.config.js             (React and Tailwind plugins)
        └── src/
            ├── main.jsx               (entry point)
            ├── index.css              (@import "tailwindcss";)
            ├── api.js                 (fetch helper: token, readable errors)
            ├── App.jsx                (login state, permissions, ontology version, page routing)
            ├── pages/
            │   ├── LoginPage.jsx
            │   ├── Dashboard.jsx      (summary and resident list)
            │   └── Resident360.jsx    (two columns: documents left, fact review right)
            └── components/
                ├── Sidebar.jsx        (menu, ontology version, user, logout)
                ├── AddResidentForm.jsx
                ├── ResidentList.jsx
                ├── UploadDocument.jsx
                ├── DocumentList.jsx   (file list, Extract facts, View text)
                └── FactReview.jsx     (Approve, Reject, filters, source quotes)
```

Delete if present (Vite template leftovers): `src/App.css`, `src/assets/`.

---

## 3. Database tables (SQLite, `backend/care.db`)

| Table | Phase | Purpose |
|---|---|---|
| `users` | 1 | Accounts and roles |
| `residents` | 1 | Resident records |
| `documents` | 1 | Uploaded files (storage path, metadata, extracted text) |
| `ontology_versions` | 2 | Active ontology version and when it was recorded |
| `extraction_runs` | 2 | One row per extraction attempt: status, model, ontology version, counts, error |
| `fact_candidates` | 2 | Each proposed fact: type, values, quote, page, confidence, status, reason |
| `review_log` | 2 | One row per approve or reject: old status, new status, who, when |

Neo4j holds only the sample data from Ticket 5 (resident `res-001`, two dose facts). No Phase 2 data is written to Neo4j yet.

---

## 4. Endpoints

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/auth/login` | all | Sign in, returns token |
| GET | `/auth/me` | signed in | Current user |
| GET | `/auth/permissions` | signed in | What the current user may do |
| GET | `/residents` | all roles | List residents |
| POST | `/residents` | manager, nurse | Create resident |
| GET | `/residents/{id}/documents` | all roles | List documents with extracted text |
| POST | `/residents/{id}/documents` | manager, nurse | Upload .pdf, .docx or .txt |
| GET | `/ontology/active` | signed in | Active ontology version and entity types |
| POST | `/documents/{id}/extract` | manager, nurse | Run fact extraction |
| GET | `/documents/{id}/extraction-runs` | all roles | Extraction history |
| GET | `/documents/{id}/candidates` | all roles | Candidate facts for a document |
| POST | `/candidates/{id}/approve` | manager, nurse | Approve an unverified fact |
| POST | `/candidates/{id}/reject` | manager, nurse | Reject an unverified fact |

Interactive docs: `http://localhost:8001/docs`

---

## 5. Prerequisites

- Windows 10 or 11 (commands use Windows CMD)
- Python 3.12 (tested with 3.12.10)
- Node.js LTS (18 or newer) and npm
- Neo4j Desktop with a local instance (for Ticket 5 tests)
- An Anthropic API key (for scanned PDFs and fact extraction)

Check versions:

```
python --version
node --version
npm --version
```

---

## 6. Setup from scratch

### Step 1: Backend

From the project root:

```
cd elder-care-poc\backend
python -m venv venv
venv\Scripts\activate
```

Create `backend/requirements.txt`:

```
fastapi
uvicorn
sqlalchemy
passlib[bcrypt]
bcrypt==4.0.1
python-jose
python-multipart
pypdf
python-docx
anthropic
python-dotenv
neo4j
pytest
```

Install:

```
pip install -r requirements.txt
```

`bcrypt==4.0.1` is pinned because newer bcrypt versions do not work with passlib.

Create `backend/.env` (never commit this file):

```
ANTHROPIC_API_KEY=your-key-here
CLAUDE_MODEL=claude-haiku-5-5
ONTOLOGY_VERSION=1.0.0
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-neo4j-password
```

If you do not have an API key, leave `ANTHROPIC_API_KEY` empty. Text-based PDFs, .docx and .txt still work. Scanned PDFs and fact extraction will fail with a clear message.

Create the test users (run once):

```
python seed.py
```

Expected: `Seeded users`. Running it again does not create duplicates.

### Step 2: Neo4j

1. Open Neo4j Desktop.
2. Create a local instance named `curagraph-poc` (or use an existing one) and set the `neo4j` password. Put it in `.env`.
3. Click **Start** and wait for **RUNNING**.
4. Check the connection from `backend`:

```
python test_neo4j.py
```

Expected: `Neo4j is running`.

Ticket 5 sample data and queries are in `temporal-graph-exploration.md`, section 5.

### Step 3: Start the backend

```
cd elder-care-poc\backend
venv\Scripts\activate
uvicorn app.main:app --reload --port 8001
```

Expected: `Application startup complete`. The database tables and the `uploads/` folder are created automatically.

If startup fails with `Ontology file not found`, check that `backend/ontology/elder_care_ontology_v1.0.0.json` exists.

Keep this terminal open.

### Step 4: Frontend

Open a second terminal:

```
cd elder-care-poc\frontend\my-project
npm install
npm run dev
```

Open `http://localhost:5173`.

The frontend must run on port 5173 because the backend allows only that origin (CORS). The frontend calls the backend at `http://localhost:8001`, so the backend must also run on port 8001.

### Step 5: Sign in

| Role | Email | Password |
|---|---|---|
| Care Manager | manager@test.com | manager123 |
| Registered Nurse | nurse@test.com | nurse123 |
| Caregiver | caregiver@test.com | care123 |

---

## 7. First use (walkthrough)

1. Sign in as the nurse.
2. Open **Resident 360° & Care**, click **+ Add resident**, enter name and date of birth, and save.
3. In **Document Ingestion**, upload a .txt, .docx or text-based .pdf. Click **View text** to check the extracted text.
4. Click **Extract facts** on the document. The status line shows how many facts were found.
5. In the **Fact review** panel on the right, check each fact against its quote. Click **Approve** or **Reject** on unverified facts.
6. Use the status filter to see approved, rejected and needs-amendment facts.

Approved facts are not in the graph yet. Ticket 8 adds that step.

---

## 8. Tests

### Automated (pytest)

No API calls, no Neo4j needed. Uses an in-memory database for extraction tests.

```
cd backend
venv\Scripts\activate
python -m pytest tests -v
```

Expected: **17 passed** (9 ontology, 8 extraction). Deprecation warnings about `utcnow()` are expected and harmless for now.

### Manual test records

| ID | Test | Status |
|---|---|---|
| T1.1 to T1.5 | Login, wrong password, 401, 403, caregiver UI | Pass |
| T2.x | Create and list residents | To record |
| T3.x | Upload and text extraction | To record |
| T4.1 to T4.8 | Ontology (pytest) | Pass |
| T4.7 | Startup with missing ontology file | Pass |
| T4.9 | Sidebar shows ontology version | Pass |
| T5.1 to T5.8 | Neo4j connection, temporal queries, constraints, restart | Pass |
| 15 Dec check | Point-in-time query for 15 Dec | Pass |
| T6.1 to T6.6 | Extraction (pytest) | Pass |
| T6.7 | Extraction from a text PDF | Pass |
| T6.7 | Extraction from a scanned PDF | Not tested |
| T6.8 | Caregiver calling extract API gets 403 | Pending |
| T6.9 | Neo4j node count unchanged after extraction | Pending |
| T7 (approve, reject, filter) | Review panel behaviour | Pass (screenshots) |
| T7 repeat decision | Second decision returns 409 | Pending (Swagger) |
| T7.7 | Caregiver sees facts but no buttons | Pending |
| T7.9 | Neo4j unchanged after approval | Pending |
| Edit | Edit a candidate with re-validation | Not built |

---

## 9. Troubleshooting

| Problem | Fix |
|---|---|
| `can't open file 'seed.py'` | Run from the `backend` folder. |
| Login says wrong password | Run `python seed.py`. Check the password exactly. |
| Login does nothing, CORS error in console | Backend not running on 8001, or frontend not on 5173. |
| Page has no styles | Check `vite.config.js` has the Tailwind plugin and `index.css` has `@import "tailwindcss";`. Restart `npm run dev`. |
| Vite error "Expected a semicolon" | Syntax error in the file named in the error. Check the first lines of that file. |
| `Ontology file not found` at startup | Restore `backend/ontology/elder_care_ontology_v1.0.0.json`. |
| `ServiceUnavailable` in `test_neo4j.py` | Neo4j is stopped. Start the instance in Neo4j Desktop. |
| `AuthError` in `test_neo4j.py` | Password in `.env` does not match the Neo4j instance. |
| Scanned PDF returns no text | `ANTHROPIC_API_KEY` missing or wrong. Restart uvicorn after editing `.env`. |
| Extraction shows "Extraction failed" | Read the message shown. Usually the API key, model name, or internet access. |
| Facts merged into one item, or invented type names | The prompt rules need updating. See section 10. |
| `Module not found: app` | Run uvicorn from `backend`. Check `app/__init__.py` exists. |
| Clean start | Stop uvicorn, delete `backend/care.db` and `backend/uploads/`, run `python seed.py` and uvicorn. All data is lost. Neo4j data needs a separate clear. |

---

## 10. Known gaps and risks

1. **Prompt update not confirmed.** The recommended change to `prompt.py` (one fact per item, `Other` for unmatched content) must be applied and tested. Without it, the model merges items and invents type names such as `FoodPreference` and `Occupation`.
2. **Confidence is self-reported.** It is Claude's own estimate, shown for information only. No rule uses it.
3. **Age conflict not detected.** The document says 68, the date of birth gives 80. This belongs to Ticket 8b.
4. **Neo4j constraints are manual.** They were created by hand. They must be created in app startup code.
5. **Neo4j not used by the app yet.** `app/graph/` is empty until Ticket 5 code and Ticket 8 are written.
6. **Edit not built.** Ticket 7 requires editing candidates with re-validation. Design to be agreed first.
7. **Scanned PDFs untested in extraction.** Only a text PDF has run the full extraction path.
8. **Model output is validated, not checked for truth.** The excerpt check only confirms the quote exists in the document. A nurse must still check the fact.
9. **Deprecation warnings.** `datetime.utcnow()` is used in several files. Replace with timezone-aware datetimes before a Python upgrade.
10. **Port consistency.** Use port 8001 for the backend. Earlier runs used 8001; the frontend expects 8001.
11. **Secret key.** `SECRET_KEY` in `app/auth/security.py` is a placeholder. Move it to `.env`.
12. **Privacy.** Document text is sent to Claude. Use only test documents until the data protection approval is given. Resident medical data must follow UK GDPR and Arva Tech's data policy.
13. **Git.** Confirm the repository exists and `.gitignore` contains the lines below.

```
backend/.env
backend/care.db
backend/uploads/
backend/venv/
frontend/my-project/node_modules/
```

---

## 11. Next steps

1. Confirm the prompt update is applied, and re-run extraction on the Lakshmi Devi test document.
2. Finish Ticket 6: T6.8 (caregiver gets 403 from the API) and T6.9 (Neo4j count unchanged).
3. Finish Ticket 7: repeat-decision check, T7.7 (caregiver view), T7.9 (Neo4j unchanged). Agree the Edit design, then build it.
4. Record Phase 1 results T2.x and T3.x in `phase1-tickets.md`.
5. Move the Neo4j constraints into app startup code.
6. Start Ticket 8: write approved facts to Neo4j with supersession. This is the first change to the graph, so it needs the most testing.
7. Run the Semantica spike during Ticket 8, for matching only.
8. Ticket 8b (conflicts) and Ticket 9 (amendments) after Ticket 8.