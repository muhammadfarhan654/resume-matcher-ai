# Resume Matcher AI

An explainable resume-to-job matching assistant. It ranks jobs for a candidate, explains **why** with matched and missing skills, and runs fully offline on a laptop CPU with **no paid API keys**.

> Built during the Placement.pk Virtual Internship (AI/ML Engineering track).

## Quick start (3 steps)

Requires Python 3.10–3.12.

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. Install pinned dependencies and the package
pip install -r requirements.txt
pip install -e .

# 3. Generate the dataset and run the tests
python -m matcher.data_gen --seed 42 --out data/synthetic
pytest -q
```

Expected output of step 3:

```
seed=42
  candidates    300 rows -> data/synthetic/candidates.jsonl
  jobs           60 rows -> data/synthetic/jobs.jsonl
  outcomes     1200 rows -> data/synthetic/outcomes.jsonl
  shortlist rate: 29.4%

9 passed
```

## Reproducibility

- All randomness comes from a local `random.Random(seed)`. The global RNG and `datetime.now()` are never used.
- Timestamps come from a fixed window (Jan–Jun 2026, UTC).
- JSONL is written with `sort_keys=True` and `\n` line endings, so files are **byte-identical** on Windows, macOS and Linux.
- `tests/test_data_gen.py` calls `generate_dataset(seed=42)` twice and asserts `run1 == run2`, and also compares the written files byte for byte.

## Synthetic data

| File | Rows | Fields |
|---|---|---|
| `candidates.jsonl` | 300 | `candidate_id, city, years_exp, raw_skills, resume_text` |
| `jobs.jsonl` | 60 | `job_id, title, required_skills, preferred_skills, created_at` |
| `outcomes.jsonl` | 1,200 | `candidate_id, job_id, applied_at, shortlisted` (0/1) |

The data is messy on purpose, like real resumes:
- Mixed casing and whitespace: `"Python"`, `"python "`, `"PYTHON"`
- Aliases: `"Node.js"` / `"NodeJS"`, `"Postgres"` / `"PostgreSQL"`, `"sklearn"` / `"scikit-learn"`, `"k8s"` / `"Kubernetes"`
- About 20% sparse fresh-grad profiles (0 years, 1–3 skills)
- Applications always happen after the job was posted, across 6 months, so a chronological train/val/test split is possible.

## Project layout

```
resume-matcher-ai/
├── src/matcher/
│   ├── data_gen.py     # Week 1: seeded synthetic data
│   ├── taxonomy/       # Week 2: skill normalizer
│   ├── ranking/        # Week 3: hybrid matcher
│   ├── safety/         # Week 4: fairness & guardrails
│   └── api/            # Week 3: FastAPI routes
├── tests/
├── data/synthetic/
├── docs/RFC-001-matching-pipeline.md
├── requirements.txt
└── .env.example
```

## Roadmap

- [x] Week 1: Repo bootstrap, deterministic data generator, design RFC
- [ ] Week 2: Canonical skill taxonomy and normalizer
- [ ] Week 3: Two-stage hybrid ranker and explainable FastAPI endpoint
- [ ] Week 4: Fairness audit and safety guardrails
