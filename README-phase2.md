# CuraGraph AI – Phase 2 (Knowledge Extraction and Review)

Phase 2 turns uploaded care documents into candidate facts, checks them against the ontology, and lets a nurse approve, reject or edit each one. Approved facts will be written to the Temporal Knowledge Graph in Ticket 8.

**Current state:** Tickets 4, 5, 6, 7 and 7b are closed. Ticket 8 (write approved facts to Neo4j) is next. Tickets 8b and 9 are not started.

Phase 1 (login, residents, document upload and text extraction) is described in `README.md`.

---

## 1. Status

| Ticket | Scope | Status |
|---|---|---|
| **4. Ontology registry** | Load and validate the ontology JSON, show the version in the sidebar | **Closed.** T4.1 to T4.9 pass. |
| **5. Temporal graph (Neo4j)** | Fact nodes with valid and recorded times, current, point-in-time and history queries, uniqueness constraints | **Closed.** T5.1 to T5.8 and the 15 Dec check pass. Constraints must move into app startup code. |
| **6. Fact extraction** | Claude proposes facts, each is validated and saved as a candidate. Nothing reaches Neo4j. | **Closed.** T6.1 to T6.6, T6.8, T6.9 and T6.10 pass. T6.7 passed for a text PDF only; scanned PDF deferred. |
| **7. Human review** | Approve and reject, status filter, source quote, decision log | **Closed.** Approve and reject work, a repeat decision returns 409, caregiver sees facts without buttons (T7.7), graph unchanged after approval (T7.9). |
| **7b. Edit candidate** | Nurse corrects values of an unverified fact, re-validated against the ontology, logged | **Closed.** T7b.1 to T7b.10 pass (pytest and UI). |
| **8. Write approved facts to Neo4j** | Fact nodes, supersession on dose change, medicine name matching, retry on failure | **Next.** Not started. |
| **8b. Conflict detection** | Flag disagreeing facts, for example document age 68 vs date of birth 1946 | Not started |
| **9. Ontology amendments** | Care manager approves new types and fields, creating a new ontology version | Not started |

---

## 2. What works today

**Backend**
- Login with three roles (manager, nurse, caregiver), enforced on the server.
- Residents: create and list.
- Documents: upload `.pdf`, `.docx`, `.txt`; text extraction; scanned PDFs via Claude.
- Ontology: starter file `elder_care_ontology_v1.0.0.json`, loaded and validated at startup, version recorded in `ontology_versions`.
- Neo4j: connection tested; fact model and temporal queries tested on sample data.
- Extraction: Claude proposes facts. Each is validated and stored as `unverified`, `rejected` or `needs_amendment`. Unmatched facts are stored as `Other` with a `suggested_type` label. Duplicates are skipped. A failed run stores nothing.
- Review: approve and reject change status only, write a `review_log` row, and refuse a second decision (409).
- Edit: `PATCH /candidates/{id}` changes values of an `unverified` fact. The new values are re-validated against the ontology. The excerpt is never changed. Each edit is logged with old and new values. Duplicate values are refused (409).
- SQLite waits up to 30 seconds on a short database lock (`timeout` in `app/auth/models.py`).

**Frontend**
- Sidebar shows the ontology version.
- Resident 360: left column has upload and document list with **Extract facts**; right column has the **Fact review** panel.
- Fact review: document and status filters, values, source quote, page, confidence, Approve, Reject and Edit buttons.
- `Other` cards show "Other · suggested: <type>" and no buttons, with a note that a care manager must decide.
- Caregivers see facts with no action buttons.

---

## 3. File structure (Phase 2 additions)

```
backend/
├── ontology/
│   └── elder_care_ontology_v1.0.0.json     starter ontology (Ticket 4)
├── app/
│   ├── auth/
│   │   ├── models.py                       engine with 30 second SQLite timeout
│   │   └── permissions.py                  adds extract_facts, review_facts
│   ├── ontology/
│   │   ├── registry.py                     load, validate, relationship lookup (Ticket 4)
│   │   ├── models.py                       ontology_versions table (Ticket 4)
│   │   ├── startup.py                      records active version at startup (Ticket 4)
│   │   └── routes.py                       GET /ontology/active (Ticket 4)
│   ├── graph/                              Neo4j client and queries (to be written into app code in Ticket 8)
│   ├── extraction/
│   │   ├── models.py                       extraction_runs, fact_candidates (Ticket 6)
│   │   ├── prompt.py                       prompt built from the ontology, Other and suggested_type rules
│   │   ├── claude_extractor.py             calls Claude (Ticket 6)
│   │   ├── pipeline.py                     parse, classify, save, record run (Ticket 6)
│   │   └── routes.py                       extract, runs, candidates (Ticket 6)
│   └── review/
│       ├── models.py                       review_log, with old_values and new_values (Ticket 7b)
│       ├── service.py                      edit_candidate with validation and duplicate check (Ticket 7b)
│       └── routes.py                       approve, reject, PATCH edit (Tickets 7 and 7b)
├── tests/
│   ├── test_ontology.py                    T4.1 to T4.8 (9 tests)
│   ├── test_extraction.py                  T6.1 to T6.6, T6.5b, T6.5d, T6.10 (9 tests)
│   └── test_review.py                      T7b.1 to T7b.9 (9 tests)
└── test_neo4j.py                           Neo4j connection check (Ticket 5)

frontend/my-project/src/
├── components/
│   ├── FactReview.jsx                      review panel: approve, reject, edit (Tickets 7 and 7b)
│   └── DocumentList.jsx                    Extract facts and View text buttons (Ticket 6)
└── pages/Resident360.jsx                   two columns: documents left, review right

outputs (documentation)
├── README.md                               project README (Phase 1 and Phase 2 overview)
├── README-phase2.md                        this file
├── phase1-tickets.md                       Phase 1 tickets, tests and results
├── phase2-tickets.md                       Phase 2 tickets, tests and results
└── temporal-graph-exploration.md           temporal model note (Ticket 5)
```

---

## 4. Database tables (SQLite, `backend/care.db`)

| Table | Created in | Purpose |
|---|---|---|
| `users`, `residents`, `documents` | Phase 1 | Accounts, residents, uploaded files and extracted text |
| `ontology_versions` | Ticket 4 | Active ontology version and when it was recorded |
| `extraction_runs` | Ticket 6 | One row per extraction attempt: status, model, version, counts, error |
| `fact_candidates` | Ticket 6 | Each proposed fact: type, values, suggested_type, quote, page, confidence, status, reason |
| `review_log` | Ticket 7 | One row per decision: old status, new status, who, when |
| `review_log` columns | Ticket 7b | `old_values` and `new_values` (JSON) added for edits |

Neo4j holds only the Ticket 5 sample data (resident `res-001`, two dose facts) plus nothing from Phase 2. The graph count is 0 at the moment, because the sample was removed. Phase 2 writes to Neo4j only from Ticket 8.

---

## 5. Fact statuses

| Status | Meaning | Who sets it | Next step |
|---|---|---|---|
| `unverified` | Valid under the ontology, waiting for review | Pipeline | Nurse approves, rejects or edits |
| `approved` | Confirmed by a nurse | Nurse or manager | Ticket 8 writes to Neo4j |
| `rejected` | Rejected by a nurse, or invalid values on a known type | Nurse, or pipeline for invalid values | None |
| `needs_amendment` | Type or field not in the ontology (stored as `Other`) | Pipeline | Care manager, Ticket 9 |
| `written` | Stored in Neo4j | Ticket 8 | None |

Only `unverified` facts can be approved, rejected or edited. Any other status returns HTTP 409.

---

## 6. Endpoints (Phase 2)

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/ontology/active` | all roles | Active ontology version and entity types |
| POST | `/documents/{id}/extract` | manager, nurse | Run extraction on a document |
| GET | `/documents/{id}/extraction-runs` | all roles | Extraction history for a document |
| GET | `/documents/{id}/candidates` | all roles | Candidate facts for a document |
| POST | `/candidates/{id}/approve` | manager, nurse | Approve an `unverified` fact |
| POST | `/candidates/{id}/reject` | manager, nurse | Reject an `unverified` fact |
| PATCH | `/candidates/{id}` | manager, nurse | Edit values of an `unverified` fact (body: `{"values": {...}}`) |

Swagger: `http://127.0.0.1:8001/docs`

---

## 7. How to run

Backend (from `backend`, venv active):

```
uvicorn app.main:app --reload --port 8001
```

Frontend (from `frontend/my-project`):

```
npm run dev
```

Neo4j: start the `curagraph-poc` instance in Neo4j Desktop. Check with `python test_neo4j.py`.

Environment (`backend/.env`):

```
ANTHROPIC_API_KEY=...
CLAUDE_MODEL=claude-haiku-5-5
ONTOLOGY_VERSION=1.0.0
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=...
```

Before running the app with an existing database, close DB Browser for SQLite. It holds a lock on `care.db` and blocks the backend from writing.

---

## 8. Tests

**Automated (pytest, no API calls, no Neo4j needed):**

```
cd backend
python -m pytest tests -v
```

Expected: **27 passed** (9 ontology, 9 extraction, 9 review).

**Manual test records:**

| Ticket | Test | Status |
|---|---|---|
| 4 | T4.7 startup with missing ontology file | Pass |
| 4 | T4.9 sidebar shows ontology version | Pass |
| 5 | T5.1 to T5.8 Neo4j connection, temporal queries, constraints, restart | Pass |
| 5 | 15 Dec point-in-time check | Pass |
| 6 | T6.7 extraction from a text PDF | Pass (text PDF only) |
| 6 | T6.7 extraction from a scanned PDF | Deferred. Must be tested before real records are used. |
| 6 | T6.8 caregiver gets 403 from the extract API | Pass |
| 6 | T6.9 Neo4j node count unchanged after extraction (0 before and after) | Pass |
| 6 | T6.10 suggested type stored, status unchanged | Pass (pytest) |
| 7 | Approve, reject, status filter, refresh | Pass |
| 7 | Repeat decision returns 409 | Pass |
| 7 | T7.7 caregiver sees facts without buttons | Pass |
| 7 | T7.9 Neo4j unchanged after approval (0 before and after) | Pass |
| 7b | T7b.1 to T7b.9 edit rules, logging and duplicates | Pass (pytest) |
| 7b | T7b.10 caregiver PATCH gets 403 | Pass |
| 7b | UI edit: 5 mg to 10 mg, saved, restored to 5 mg | Pass |
| 7b | Caregiver view has no Edit, Approve or Reject buttons | Pass |

---

## 9. Known gaps and risks

1. **Neo4j constraints are manual.** They were created by hand and must be created in app startup code before Ticket 8.
2. **Neo4j is not used by the app yet.** `app/graph/` is empty until Ticket 8.
3. **Scanned PDF extraction untested.** Only a text PDF has run the full extraction path. Test a scanned PDF before real records are used.
4. **Confidence is self-reported.** It is Claude's own estimate, shown for information only. No rule uses it.
5. **Age conflict not detected.** The document says age 68; the date of birth gives 80 in December 2026. This is for Ticket 8b. The extraction already stores the age as `Other` with `suggested_type: Age`, so the check can use it.
6. **Only one dose in the test document.** The Lakshmi Devi PDF cannot test supersession. Ticket 8 needs a second synthetic document that states a dose change.
7. **Deprecation warnings.** `datetime.utcnow()` is used in several files. It works now but should be replaced with timezone-aware datetimes.
8. **Model output is validated, not checked for truth.** The excerpt check only confirms the quoted text exists in the document. A nurse must still check each fact.
9. **Privacy.** Document text is sent to Claude. Use only synthetic test documents until the data protection approval is given. Resident medical data must follow UK GDPR and Arva Tech's data policy.
10. **Remote access.** The Vercel site reached the backend through ngrok. Free ngrok URLs change on restart, and the URL is open to anyone who has it. Use synthetic data only while it's running, and stop ngrok when finished.
11. **Test data changes are permanent.** Approvals and edits are stored in SQLite. Restoring a value is a new `review_log` row, not a rollback.
12. **Secret key.** `SECRET_KEY` in `app/auth/security.py` is still a placeholder. Move it to `.env`.
13. **Git.** Confirm the repository exists and `.gitignore` covers `backend/.env`, `backend/care.db`, `backend/uploads/`, `backend/venv/` and `frontend/my-project/node_modules/`.

---

## 10. Next steps

1. **Housekeeping (short):** Git commit, move the Neo4j constraints into startup code, and replace `utcnow()`.
2. **Ticket 8 design note and test list:** agree the rules before writing code. Key points: one Fact node per approved candidate, linked to the resident, the medicine or condition, and the document; the Neo4j `Document` id is the SQLite `documents.id`; exact match on normalised medicine names; supersession on dose change with `valid_to` set and nothing deleted; no duplicate writes; a candidate stays `approved` and can be retried if Neo4j is down; `written` status on success.
3. **Ticket 8 code and tests:** test first with Lakshmi Devi (5 mg), then with a second synthetic document that states a dose change.
4. **Semantica spike:** during Ticket 8, for medicine name matching only, behind one function.
5. **Ticket 8b:** conflict detection, starting with the age 68 against date of birth 1946 check.
6. **Ticket 9:** ontology amendments. The `suggested_type` values (Hobby, FoodPreference, Occupation, Age) become the first proposals. The TTL already has `Hobby` and `Preference`, so those map to existing terms.