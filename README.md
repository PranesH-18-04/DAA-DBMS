# PlaceWise — Campus Placement Analytics, Skill-Gap & Interview RAG Portal

PlaceWise is an end-to-end campus placement analytics, preparation, and moderation web application powered by **Next.js (App Router, TypeScript, Tailwind CSS, Recharts, lucide-react)**, **FastAPI**, **SQLAlchemy 2.0 + psycopg + Alembic**, **PostgreSQL with `pgvector`**, **scikit-learn**, and **fastembed** (`BAAI/bge-small-en-v1.5`). It enforces strict public privacy via a read-only SQL view (`public_placements`), combines `O(1)` inverted-index lookups and `O(n log k)` min-heap ranking with calibrated selection probability estimation, runs a Min-Cost Max-Flow (MCMF) seat allocation simulator for placement coordinators, and delivers a grounded RAG interview assistant over PII-scrubbed, faculty-moderated experiences.

> [!NOTE]
> **Sample Data & Preserved Legacy Code:** All pre-seeded companies, roles, placement outcomes, student profiles, and interview experiences in this repository are synthetic **SAMPLE data** generated deterministically (`seed.py`) for demonstration and evaluation. The previous **AllocIQ** project has been preserved intact on the [`legacy-allociq`](https://github.com/PranesH-18-04/DAA-DBMS/tree/legacy-allociq) branch.

---

## Key Features

### Public Placement Records (`/`)
- Reads **strictly** through the PostgreSQL `public_placements` view (`selected = true` only; never exposes unselected attempts, student CGPA, backlogs, emails, or phone numbers).
- Displays a clear **SAMPLE DATA** badge on seeded records, branch-wise and year-wise Recharts visualizations, and light/dark theme toggle.
- Graduate display names and roll labels remain masked unless a faculty member explicitly turns `show_student_names_public` **ON** (audit-logged) **and** the individual record has `consent_given = true`.

### Student Portal (`/login/student`, `/student/*`)
- **Profile & Skills (`/student/profile`)**: Manage CGPA, active backlogs, branch, skill ratings (1–5), course grades mapped to normalized `skills`, and project tech tags validated against `skills.name`.
- **Skill Gap Analyzer (`/student/gaps`)**: Picks target company roles, evaluates hard eligibility cutoffs (`min_cgpa`, `max_backlogs`, `allowed_branches`), computes missing/partial skills, weak related courses, starter project templates, weighted `related_roles`, and **most frequent topics from approved interview experiences** at that company.
- **Ranked Selection Chances (`/student/chances`)**: Uses an `O(n log k)` min-heap (`ranking_heap.py`) to rank eligible roles first by calibrated probability (`LogisticRegression` trained globally with leave-one-out `role_difficulty`) followed by ineligible roles at `0%` with explicit reasons. Includes a pure **What-If simulator** ("gain skill X -> chance A% to B%") and an **"Estimate, not a guarantee"** badge.
- **Interview Experiences (`/student/experiences`)**: Hybrid search combining PostgreSQL `tsvector` full-text search and `pgvector` cosine similarity via Reciprocal Rank Fusion (RRF), filtered by company, role, technology, round type, and topic. Free-text submissions run through a PII scrubber (`sanitized_content` + scrubbed fields), retain `raw_submission` **only while `pending`**, and are hidden until faculty-approved.
- **AI Prep Assistant (`/student/assistant`)**: Rate-limited grounded RAG endpoint wrapping retrieved approved snippets in `<untrusted_experience_data>` delimiters, enforcing `[EXP-id]` citations with hallucinated-citation stripping, refusing when nothing relevant is retrieved, and falling back deterministically to extractive cited snippets when `LLM_PROVIDER=none`.

### Faculty Console (`/login/faculty`, `/faculty/*`)
- **Feedback Collection Dashboard (`/faculty`)**: Counts of `pending`, `approved`, and `rejected` experiences by company and department, privacy toggle (`audit_logs`), single-use `faculty_invites`, and immutable `audit_logs`.
- **Moderation Queue (`/faculty/moderation`)**: Side-by-side comparison of `raw_submission` vs scrubbed text for pending items; approving or rejecting permanently deletes `raw_submission` and indexes approved vectors with `embedding_model`.
- **Model Quality & MCMF Seat Allocator (`/faculty/simulator`)**: Reports 5-fold cross-validated ROC-AUC and Brier score on historical records plus an interactive Min-Cost Max-Flow simulation (`mcmf_allocator.py`) honoring eligibility and customizable `open_seats`.
- **Catalog Management (`/faculty/manage`)**: Full CRUD for `skills`, `companies`, `roles` (required skills, eligibility cutoffs, related-role edges), and `placement_records` with audit logging.
- **Reports & Consented Import (`/faculty/reports`)**: Company-wise and role-wise analytics, formula-injection-safe CSV export (prefixing `= + - @` with `'`), and validated CSV/JSON import requiring `consent_confirmed=true` (max 2 MB, 1,000 rows, no silent overwrites).

---

## Screenshots (SAMPLE Data Only — Zero Personal Data)

| Public Placement Records (`/`) | Skill Gap Analyzer (`/student/gaps`) |
|---|---|
| ![Public Placement Records](docs/screenshots/public-records.png) | ![Skill Gap Analyzer](docs/screenshots/student-gaps.png) |

| Ranked Selection Chances & What-If (`/student/chances`) | Interview Prep AI Assistant (`/student/assistant`) |
|---|---|
| ![Ranked Selection Chances](docs/screenshots/student-chances.png) | ![Interview Prep AI Assistant](docs/screenshots/student-assistant.png) |

| Faculty & Placement Cell Dashboard (`/faculty`) |
|---|
| ![Faculty Dashboard](docs/screenshots/faculty-dashboard.png) |

---

## Windows Quick-Start (`venv` + Supabase, Recommended)

### Prerequisites
- Python 3.11–3.13 (`python --version`)
- Node.js 20+ & npm (`node --version`, `npm --version`)
- A PostgreSQL database with `pgvector` (hosted **Supabase** project or optional Docker `local-db`)

### 1. Configure Environment Variables
```powershell
git clone https://github.com/PranesH-18-04/DAA-DBMS.git placewise
cd placewise
Copy-Item .env.example .env
```
Edit `.env` with your **Supabase** `DATABASE_URL` (Transaction/Session pooler, port `6543`/`5432`) and `DIRECT_URL` (direct port `5432` or session pooler for Alembic), plus random secrets generated with:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 2. Supabase Free-Tier Wake-Up Note
Hosted Supabase free-tier projects pause after **7 days of inactivity**. Before running migrations, tests, or a live demo:
1. Open the [Supabase Dashboard](https://supabase.com/dashboard) and select the `placewise` project.
2. If paused, click **Restore / Resume project** and wait ~1–2 minutes until status shows **Active**.
3. Confirm connectivity via `GET /api/health` (`database_connected: true`, `pgvector_enabled: true`).

### 3. Backend Setup, Migration, Seed & Re-Embedding
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.lock

# Apply Alembic migrations (pgvector + 16 RLS tables + public_placements view + embedding_model)
.\.venv\Scripts\alembic.exe upgrade head

# Seed deterministic SAMPLE data (12 companies, 25 roles, 180 placements, 50 experiences, 30 students)
.\.venv\Scripts\python.exe -m app.db.seed

# Download BAAI/bge-small-en-v1.5 (~67 MB on first run) and ensure approved rows have real embeddings
.\.venv\Scripts\python.exe -m app.db.reembed

# Start FastAPI API server
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### 4. Frontend Setup & Production Build
In a second terminal:
```powershell
cd frontend
npm ci
npm run build

# Start Next.js standalone server (or `npm run dev` during active development)
if (Test-Path .next\static) { Copy-Item -Recurse -Force .next\static .next\standalone\.next\static }
if (Test-Path public) { Copy-Item -Recurse -Force public .next\standalone\public }
$env:PORT="3000"
$env:HOSTNAME="127.0.0.1"
$env:BACKEND_INTERNAL_URL="http://127.0.0.1:8000"
node .next\standalone\server.js
```
Open `http://127.0.0.1:3000`.

### 5. Optional Docker Compose Setup (with Offline `local-db` Profile)
```powershell
# Full stack using .env database (e.g., Supabase):
docker compose up --build

# Offline stack using local pgvector container on port 5433 (uncomment local-db URLs in .env first):
docker compose --profile local-db up -d
```

---

## Demo Accounts (`DEMO_MODE=true` Local Only — Sample-Only Credentials)
The following seeded accounts and passwords are **sample-only** and authenticate strictly when `DEMO_MODE=true` for local testing. **Set `DEMO_MODE=false` on any public deployment** (these sample logins are disabled automatically when `DEMO_MODE=false`):
- **Faculty (Sample)**: `faculty@placewise.edu` / `FacultyDemo123!` (also `tpo@placewise.edu`)
- **Students (Sample)**: `student01@placewise.edu` through `student30@placewise.edu` / `StudentDemo123!`

---

## Architecture & Entity-Relationship Diagram

See the complete schema and column constraints in [`docs/ER_DIAGRAM.md`](docs/ER_DIAGRAM.md).

All 16 PostgreSQL tables have **Row-Level Security (RLS) enabled** with zero public policies and **`REVOKE ALL`** from `anon` and `authenticated` roles; the backend connects exclusively over server-side credentials, and Next.js rewrites `/api/*` through `BACKEND_INTERNAL_URL` so `HttpOnly` JWT & double-submit CSRF cookies remain same-origin.

---

## Environment Variables Reference

| Variable | Description | Default / Example |
|---|---|---|
| `DATABASE_URL` | App runtime PostgreSQL connection URL | `postgresql+psycopg://...` |
| `DIRECT_URL` | Direct PostgreSQL connection for Alembic | `postgresql+psycopg://...` |
| `DEMO_MODE` | Allows seeded demo logins; **MUST be `false` in production** | `true` |
| `JWT_SECRET` | HMAC secret for JWT signing | *required secret* |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `JWT_EXPIRE_MINUTES` | Auth cookie & token TTL | `720` |
| `CSRF_SECRET` | Double-submit CSRF cookie signing secret | *required secret* |
| `COOKIE_SECURE` | Send cookies over HTTPS only (`true` in prod) | `false` |
| `LOGIN_RATE_LIMIT_ATTEMPTS` | Max failed logins per window before lockout | `5` |
| `LOGIN_RATE_LIMIT_WINDOW_SECONDS` | Lockout sliding window (seconds) | `60` |
| `ALLOWED_STUDENT_EMAIL_DOMAINS` | Comma-separated allowed signup domains (empty blocks signup) | `placewise.edu,student.placewise.edu` |
| `LLM_PROVIDER` | Assistant LLM backend (`none`, `gemini`, `openai`) | `none` |
| `LLM_API_KEY` | Provider API key (optional; extractive fallback if empty) | *(empty)* |
| `LLM_MODEL` | Optional provider model override | *(provider default)* |
| `EMBEDDING_MODEL` | FastEmbed ONNX model ID | `BAAI/bge-small-en-v1.5` |
| `BACKEND_INTERNAL_URL` | Target for Next.js `/api/*` same-origin rewrites | `http://127.0.0.1:8000` |
| `CORS_ORIGINS` | Allowed browser origins | `http://localhost:3000,http://127.0.0.1:3000` |

---

## Deployment & Security Checklist
Before deploying publicly (e.g., Next.js on Vercel + FastAPI on Render/Railway + Supabase):
1. Set `DEMO_MODE=false` so demo accounts and shared sample passwords are disabled.
2. Rotate `JWT_SECRET`, `CSRF_SECRET`, `LLM_API_KEY`, and the Supabase database password from local dev values.
3. Set `COOKIE_SECURE=true` over HTTPS.
4. Keep Next.js `/api/*` rewrites pointing `BACKEND_INTERNAL_URL` to your FastAPI service URL so auth cookies stay same-origin (important for `SameSite=Lax` and CSRF).
5. **Rate limiter note**: `app/core/rate_limit.py` uses an in-memory per-process store (`LOGIN_RATE_LIMIT_*`, `/api/assistant/ask`). Single-worker local/Render deployments honor limits accurately; multi-worker or horizontally scaled deployments require swapping the backend to Redis/Upstash.

---

## Running Tests

```powershell
# Backend unit & API suite (SQLite isolated) + live Postgres integration tests
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\pytest.exe -v

# Unit tests only (no DB required)
.\.venv\Scripts\pytest.exe -m "not integration" -v

# Frontend Playwright E2E tests (requires backend on :8000 and frontend on :3000)
cd frontend
npx playwright test
```

---

## API Endpoints Reference

| Group | Method & Path | Access | Purpose |
|---|---|---|---|
| Health | `GET /api/health` | Public | DB, pgvector, and `embedding_model` consistency check |
| Public | `GET /api/public/placements/summary` | Public | Aggregated KPIs, branch & year charts via `public_placements` |
| Public | `GET /api/public/placements/records` | Public | Selected records (`consent_given` privacy enforced) |
| Public | `GET /api/public/companies` | Public | Company & role directory |
| Auth | `GET /api/auth/csrf`, `GET /api/auth/config`, `GET /api/auth/session`, `GET /api/auth/me` | Mixed | CSRF bootstrap, domain config, session check |
| Auth | `POST /api/auth/student/register`, `POST /api/auth/student/login`, `POST /api/auth/faculty/login`, `POST /api/auth/faculty/accept-invite`, `POST /api/auth/logout` | Public / Auth | Role-isolated auth & CSRF |
| Student | `GET /api/student/skills-catalog`, `GET/PUT /api/student/profile` | Student | Normalized catalog & profile editor |
| Student | `GET /api/student/targets`, `POST/DELETE /api/student/targets/{role_id}` | Student | Target company roles |
| Student | `GET /api/student/skill-gaps` | Student | Eligibility, missing skills, weak courses, projects, related roles, company topics |
| Student | `GET /api/student/chances`, `POST /api/student/chances/what-if` | Student | Heap-ranked probabilities + pure What-If simulator |
| Student | `GET/POST /api/student/experiences`, `GET /api/student/experiences/mine` | Student | Hybrid RRF search + PII-scrubbed submission |
| Assistant | `POST /api/assistant/ask` | Student | Rate-limited grounded RAG with citation filtering |
| Faculty | `GET /api/faculty/dashboard` | Faculty | Feedback stats by company & department |
| Faculty | `GET/PATCH /api/faculty/moderation`, `PATCH /api/faculty/moderation/{exp_id}` | Faculty | Pending raw vs scrubbed queue; approve/reject deletes raw |
| Faculty | `GET /api/faculty/model/metrics`, `POST /api/faculty/simulator/allocate` | Faculty | 5-fold CV AUC/Brier + MCMF allocation simulator |
| Faculty | `GET/POST/PUT/DELETE /api/faculty/{skills,companies,roles,placements}` & `PUT /api/faculty/roles/{id}/related` | Faculty | Audited CRUD for catalog, eligibility, related roles, placements |
| Faculty | `POST /api/faculty/placements/import` | Faculty | Consented CSV/JSON import with validation & rejected-row report |
| Faculty | `GET /api/faculty/reports/summary`, `GET /api/faculty/reports/export` | Faculty | Company/role summaries & formula-safe CSV export |
| Faculty | `GET/PUT /api/faculty/settings/privacy`, `GET /api/faculty/audit-logs`, `POST /api/faculty/invite` | Faculty | Public identity toggle, audit trail, faculty invites |

---

## Known Limitations
1. **Sample Dataset**: Pre-seeded placement outcomes, feature snapshots, and experiences are synthetic **SAMPLE DATA** generated deterministically; predicted probabilities on sample data are illustrative only.
2. **Extractive RAG without LLM Key**: When `LLM_PROVIDER=none` or `LLM_API_KEY` is omitted, the assistant answers deterministically using extractive cited snippets rather than generative synthesis.
3. **Single-College Scope**: Data model assumes a single institution's curriculum, branches, and placement cell (multi-tenancy is out of scope).
4. **In-Memory Rate Limiter**: Works per process; scale-out deployments need a shared Redis store.
5. **Cold Embedding Download**: First non-test run with `fastembed` downloads ~67 MB from Hugging Face (`BAAI/bge-small-en-v1.5`), falling back automatically with a warning to deterministic hash vectors when offline.

---

## Algorithm Design & Complexity (DAA / DBMS / ML Viva Reference)

| Module | Algorithm / Data Structure | Time Complexity | Space Complexity |
|---|---|---|---|
| `backend/app/algorithms/inverted_index.py` (`SkillInvertedIndex`) | Hash map `skill_id -> list[SkillPosting]` inverted index | Build: `O(E)`; Lookup: `O(1)`; Multi-skill scoring: `O(sum_{s in S} |postings(s)|)` | `O(V + E)` |
| `backend/app/algorithms/ranking_heap.py` (`top_k_ranked`) | Fixed-size binary min-heap (`heapq`) with inverted tie-breaker | `O(n log k)` (vs `O(n log n)` full sort) | `O(k)` auxiliary |
| `backend/app/algorithms/mcmf_allocator.py` (`solve_mcmf_allocation`) | Min-Cost Max-Flow via Successive Shortest Paths + Dijkstra with Johnson potentials | `O(F * E log V)` where `F <= min(S, sum(open_seats))`, `V = S + R + 2` | `O(V + E)` |
| `backend/app/services/experiences_service.py` | Hybrid Full-Text (`GIN tsvector`) + Semantic (`pgvector HNSW`) + Reciprocal Rank Fusion (`1 / (60 + rank)`) | `O(log N + m)` approx HNSW + GIN index + `O(m)` RRF merge | Sublinear index |
| `backend/app/services/chances_service.py` | Global L2 `LogisticRegression` on 4 shared features (`skill_fit_score`, `skill_coverage`, `cgpa_norm`, LOO `role_difficulty`) with `N >= 100` & 2-class fallback guard | Fit: `O(N * d)` small tabular; Predict: `O(R * d)` | `O(d)` weights |

### Viva Q&A

**Q1 (DBMS): How do you guarantee public users can never leak unselected candidates or private student PII via SQL or API?**
Every public endpoint queries exclusively through the `public_placements` PostgreSQL view (`WHERE pr.selected IS TRUE`), which projects only aggregate/non-sensitive columns (excluding `feature_snapshot`, CGPA, backlogs, email, and `selected = false` rows). Additionally, all 16 tables enable RLS with zero public policies and have `REVOKE ALL` for `anon` and `authenticated`.

**Q2 (DBMS/Security): How does experience anonymization protect authors while preserving moderation review?**
`author_student_id` is stored internally only for ownership tracking (`GET /experiences/mine`) and never returned in public, student, or moderation DTOs. On submission, our PII scrubber sanitizes *every* free-text field (emails, phones, roll/USN patterns, LinkedIn/GitHub URLs, self-identifying names). The raw text lives in `raw_submission` **only while `status = 'pending'`** (enforced by database `CHECK (status = 'pending' OR raw_submission IS NULL)`); approving or rejecting sets `raw_submission = NULL` permanently. Both `search_tsv` and pgvector embeddings are built solely from scrubbed text.

**Q3 (DAA): Why use an inverted index + min-heap instead of SQL nested loops or `ORDER BY`?**
Pre-indexing `role_required_skills` in `SkillInvertedIndex` avoids `N+1` database queries and evaluates only roles touching skills a student actually holds (`O(sum |postings(s)|)`). Selecting top-`k` recommendations using a size-`k` min-heap achieves `O(n log k)` comparisons and `O(k)` memory with deterministic tie-breaking.

**Q4 (DAA): How does Min-Cost Max-Flow maximize placement utility while honoring seat caps and eligibility?**
We build a bipartite flow graph `S -> Student (cap 1, cost 0) -> Role (only if eligible, cap 1, cost = SCALE - round(p * SCALE)) -> T (cap open_seats, cost 0)`. Successive Shortest Paths with Johnson potentials eliminates negative cycles via Dijkstra and routes maximum flow at minimum cost, strictly maximizing the sum of selection probabilities across eligible assignments without double-placing students or exceeding role capacities.

**Q5 (ML): How do you prevent target leakage and training-serving skew in selection probability?**
`compute_role_fit_features()` is the single code path used by `seed.py` snapshots, live `/chances`, and `/chances/what-if`, preventing training/serving drift. Furthermore, `role_difficulty` (smoothed past selection rate) is computed **leave-one-out** during training (`(selected_for_role - row.selected + 1) / (total_for_role - 1 + 2)`), so a record's own label never leaks into its feature vector. When fewer than 100 labeled records exist or only one outcome class is present, predictions cleanly fall back to calibrated `skill_fit_score`.
