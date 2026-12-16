# CuraGraph AI – Elder Care POC (Phase 1)

A proof of concept for an elder care platform by Arva Tech. Phase 1 covers sign-in with three roles, resident records, and document upload with text extraction.

The Temporal Knowledge Graph, AI skills, and predictive intelligence are planned for later phases and are not built yet.

---

## 1. Progress

| Task | Scope | Status |
|---|---|---|
| Task 1: Login for 3 roles | Sign-in, JWT token, role permissions (backend and UI) | Done. Tests T1.1 to T1.5 passed. |
| Task 2: Create and list residents | `residents` table, `POST /residents`, `GET /residents`, Add resident form | Built. Tests T2.1 to T2.7 to be recorded. |
| Task 3: Upload files and extract text | `documents` table, file save to `backend/uploads/`, text extraction (pypdf, python-docx, plain read, Claude for scanned PDFs) | Built. Tests T3.1 to T3.10 to be recorded. |
| Resident 360° & Care | Resident page with Document Ingestion tab. Daily Care tab is a placeholder. | Document Ingestion built. Daily Care later. |
| Dashboard | Summary and resident list | Basic version built. Predictive widgets later. |

Test cases and results are in `phase1-tickets.md`.

### Role permissions (Phase 1)

| Action | Care Manager | Registered Nurse | Caregiver |
|---|---|---|---|
| View residents and documents | Yes | Yes | Yes |
| Create resident | Yes | Yes | No |
| Upload file | Yes | Yes | No |

The backend enforces these rules. The UI only hides the buttons.

---

## 2. File structure

```
elder-care-poc/
├── README.md
├── phase1-tickets.md              (tickets, sub-tasks, tests, results)
│
├── backend/
│   ├── .env                       (secrets, NOT committed)
│   ├── requirements.txt
│   ├── seed.py                    (creates 3 test users)
│   ├── care.db                    (SQLite database, created at first run)
│   ├── uploads/                   (uploaded files, created at first run, NOT committed)
│   └── app/
│       ├── __init__.py
│       ├── main.py                (FastAPI app, CORS, router registration)
│       ├── auth/
│       │   ├── __init__.py
│       │   ├── models.py          (DB engine, session, Base, users table)
│       │   ├── security.py        (password hashing, JWT creation)
│       │   ├── permissions.py     (single permission map: role → actions)
│       │   ├── deps.py            (get_db, get_current_user, require_permission)
│       │   └── routes.py          (/auth/login, /auth/me, /auth/permissions)
│       ├── residents/
│       │   ├── __init__.py
│       │   ├── models.py          (residents table)
│       │   ├── schemas.py         (input validation, output format)
│       │   └── routes.py          (/residents GET and POST)
│       └── documents/
│           ├── __init__.py
│           ├── models.py          (documents table)
│           ├── schemas.py         (output format, no server path)
│           ├── extract.py         (text extraction: pypdf, python-docx, txt, Claude)
│           └── routes.py          (/residents/{id}/documents GET and POST)
│
└── frontend/
    └── my-project/
        ├── index.html
        ├── package.json
        ├── vite.config.js         (React and Tailwind plugins)
        ├── public/
        └── src/
            ├── main.jsx           (entry point)
            ├── index.css          (@import "tailwindcss";)
            ├── App.jsx            (login state, permissions, page routing)
            ├── api.js             (fetch helper with token and readable errors)
            ├── pages/
            │   ├── LoginPage.jsx
            │   ├── Dashboard.jsx
            │   └── Resident360.jsx    (Document Ingestion tab, Daily Care placeholder)
            └── components/
                ├── Sidebar.jsx
                ├── AddResidentForm.jsx
                ├── ResidentList.jsx
                ├── UploadDocument.jsx
                └── DocumentList.jsx   (file list and extracted text panel)
```

Files to delete if present (Vite template leftovers): `src/App.css`, `src/assets/`.

---

## 3. Prerequisites

- Windows 10/11 (commands below use Windows CMD)
- Python 3.12
- Node.js LTS (18 or newer) and npm
- An Anthropic API key (only needed for scanned PDFs)

Check the versions:

```
python --version
node --version
npm --version
```

---

## 4. Run the application from scratch

### Step 1: Backend setup

Open a terminal in the `backend` folder:

```
cd elder-care-poc\backend
```

Create and activate a virtual environment:

```
python -m venv venv
venv\Scripts\activate
```

Create `backend/requirements.txt` with this content:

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
```

Install the packages:

```
pip install -r requirements.txt
```

`bcrypt==4.0.1` is pinned because newer bcrypt versions do not work with passlib.

Create `backend/.env` (do not commit this file):

```
ANTHROPIC_API_KEY=your-key-here
CLAUDE_MODEL=claude-haiku-5-5
```

If you do not have a key yet, leave `ANTHROPIC_API_KEY` empty or remove it. Text-based PDFs, .docx and .txt files still work. Scanned PDFs will return little or no text.

Create the test users (run once):

```
python seed.py
```

Expected output: `Seeded users`. Running it again does not create duplicates.

Start the backend:

```
uvicorn app.main:app --reload --port 8001
```

Expected: `Application startup complete`. The `care.db` file and the `uploads/` folder are created automatically.

Check the backend: open `http://localhost:8000/docs` in a browser. The Swagger page should load.

Keep this terminal open.

### Step 2: Frontend setup

Open a second terminal:

```
cd elder-care-poc\frontend\my-project
npm install
```

If `node_modules` already exists and the app works, you can skip `npm install`.

Start the frontend:

```
npm run dev
```

Open `http://localhost:5173` in a browser.

The frontend must run on port 5173. The backend allows only that address (CORS). If Vite picks another port, stop it and start it on 5173.

### Step 3: Sign in

| Role | Email | Password |
|---|---|---|
| Care Manager | manager@test.com | manager123 |
| Registered Nurse | nurse@test.com | nurse123 |
| Caregiver | caregiver@test.com | care123 |

After signing in, the sidebar shows the user's name and role. Only the Dashboard and Resident 360° pages are active. The other menu items are placeholders for later phases.

### Step 4: First use

1. Sign in as the nurse.
2. Open **Resident 360° & Care** and click **+ Add resident**. Fill in the name and date of birth, then save.
3. In the **Document Ingestion** tab, upload a .txt, .docx or .pdf file.
4. Click **View text** to check the extracted text.

---

## 5. Common problems

| Problem | Cause and fix |
|---|---|
| `can't open file 'seed.py'` | You are in the wrong folder. Run `cd backend` first. |
| Login says "Wrong email or password" | Run `python seed.py` again. Check the password (nurse123, not nurse-123). |
| Login button does nothing, console shows CORS error | Backend is not running, or the frontend is not on port 5173. |
| Page is plain, no styles | Check `vite.config.js` has the Tailwind plugin and `index.css` has `@import "tailwindcss";`. Restart `npm run dev`. |
| Vite error "Expected a semicolon" | A syntax error in the file named in the error. Check the first lines of that file. |
| Scanned PDF returns no text | `ANTHROPIC_API_KEY` is missing or wrong in `.env`. Restart uvicorn after editing `.env`. |
| Scanned PDF returns 422 "Could not read text" | The Claude call failed. Check the key, the model name in `CLAUDE_MODEL`, and internet access. |
| `Module not found: app` | Run uvicorn from the `backend` folder, not from `app`. Check `app/__init__.py` exists. |
| Want a clean database | Stop uvicorn, delete `backend/care.db` and `backend/uploads/`, then run `python seed.py` and uvicorn again. All data is lost. |

---

## 6. Testing

Each ticket in `phase1-tickets.md` lists its tests. Record the result (Pass or Fail) and a note for each.

Summary of what to test:
- **Login:** each role signs in, wrong password is rejected, no token gives 401.
- **Permissions:** caregiver gets 403 on create and upload, both in Swagger and in the UI (buttons hidden).
- **Residents:** create with all fields, missing name is rejected, future date of birth is rejected, list stays after refresh.
- **Documents:** .pdf, .docx and .txt upload with text; .exe is rejected; scanned PDF gives text (with a key) or little text (without a key); files are in `backend/uploads/`; the link is stored in `care.db`.

---

## 7. Security notes for this POC

- `SECRET_KEY` in `app/auth/security.py` is a placeholder. Move it to `.env` before any shared use.
- Test passwords are for local testing only. Do not use them on a shared server.
- Resident medical data must not be sent to external AI services without approval under UK GDPR and Arva Tech's data policy. The Claude extraction for scanned PDFs needs that approval before real records are used.
- Never commit `.env`, `care.db`, or `uploads/` to Git. Add them to `.gitignore`:

```
backend/.env
backend/care.db
backend/uploads/
backend/venv/
frontend/my-project/node_modules/
```

- If an API key is ever shared in chat or a file by mistake, delete it in the Anthropic console and create a new one.

---

## 8. Known limitations (Phase 1)

- SQLite is used for the POC. PostgreSQL is planned for production.
- Files are stored on local disk. S3 is planned.
- Scanned PDFs need the Claude API key. Without it, the text is empty or partial.
- No edit or delete for residents or documents.
- No password reset, user management UI, or token refresh.
- Daily Care & Voice Capture tab is a placeholder.
- Knowledge Graph, AI skills, predictive intelligence and compliance pages are placeholders.
- Extracted text should be checked by a person before use (the ticket's human review rule).