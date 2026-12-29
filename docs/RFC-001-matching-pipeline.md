# RFC-001: Explainable Two-Stage Resume-to-Job Matching

| | |
|---|---|
| **Status** | Proposed |
| **Author** | Muhammad Farhan Qazi |
| **Scale target** | 50,000 candidates × 5,000 active jobs |
| **Latency SLO** | p95 < 150 ms end to end (Stage 1 < 25 ms, Stage 2 < 125 ms), CPU only |

## Problem

Employers and fresh graduates don't trust a bare "64% Match". Every score we return must say **which required skills matched, which are missing, and how the number was built**. Scoring 5,000 jobs with a heavy model on every request is too slow, so we split the work into a cheap recall stage and an explainable ranking stage.

## 1. Two-stage architecture

```
resume ─► normalize skills ─► Stage 1: Recall (<25 ms) ─► top-100 jobs ─► Stage 2: Re-rank (<125 ms) ─► top-K + explanations
```

**Stage 1: fast recall (target < 25 ms, returns top 100 jobs).**
- An **inverted index** from canonical skill to the set of job_ids that require or prefer it. It's built offline and kept in memory. 5,000 jobs × ~8 skills is about 40k postings, which is tiny.
- Each candidate job gets a cheap score: `2 × |required ∩ candidate| + 1 × |preferred ∩ candidate|`. We keep the top 100 with a heap.
- Optional semantic recall: a small CPU sentence-embedding model encodes job descriptions offline into a FAISS/NumPy matrix. The resume is embedded once per request, and we union the top 50 by cosine similarity with the index hits. This catches jobs whose skills are phrased differently.
- Stage 1 only needs to be good on **recall@100**. Precision is Stage 2's job.

**Stage 2: explainable re-ranker (target < 125 ms for 100 jobs, returns a 0–100 score).**

Every component is in [0, 1] and is returned to the user:

| Component | Weight | Definition |
|---|---|---|
| `required_coverage` | 0.50 | matched required ÷ total required |
| `preferred_coverage` | 0.15 | matched preferred ÷ total preferred |
| `semantic_similarity` | 0.20 | cosine(resume, job description), clipped to [0, 1] |
| `experience_fit` | 0.15 | 1.0 inside the job's band, decays linearly outside it |

`raw = Σ weight × component`, then `score = round(100 × calibrate(raw))`. `calibrate` is an isotonic regression fit on validation-month shortlist outcomes, so a score of 70 means about a 70% historical shortlist rate.

**Hard rule (mandatory-skill cap):** if the candidate is missing **50% or more of the mandatory skills**, the score is **capped at 40**, whatever the resume text similarity. Good prose can never hide missing must-have skills.

## 2. Canonical skill taxonomy

Raw strings are lower-cased and trimmed, punctuation and whitespace are collapsed, and then they go through an alias table to one canonical id. Unknown skills are logged for weekly review instead of being silently dropped.

| Raw variants | Canonical |
|---|---|
| `Vue3`, `Vue.js`, `vuejs` | `vue` |
| `scikit-learn`, `sklearn`, `SKLearn` | `scikit-learn` |
| `Postgres`, `PostgreSQL`, `PSQL` | `postgresql` |
| `Node.js`, `NodeJS`, `Node JS`, `node` | `nodejs` |
| `JS`, `JavaScript`, `Java Script` | `javascript` |
| `k8s`, `K8S`, `Kubernetes` | `kubernetes` |
| `React.js`, `ReactJS`, `react` | `react` |
| `ML`, `Machine Learning` | `machine-learning` |
| `Python3`, `py`, `python ` | `python` |
| `Amazon Web Services`, `aws` | `aws` |
| `C++`, `cpp` | `cpp` |
| `PowerBI`, `Power BI` | `power-bi` |

Guard against false aliases: **`Java` ≠ `JavaScript`**, and `R` matches only as a whole token.

**Mandatory vs. nice-to-have.** Every job keeps two separate lists, `required_skills` and `preferred_skills`. Required skills carry 0.50 of the score weight and trigger the 50% cap. Preferred skills carry 0.15 and can only add points, never block a match. If a posting doesn't separate them, the first 3 listed skills are treated as required, and the job is flagged for the recruiter to confirm.

## 3. Explainable API contract

`POST /v1/match` with `{ "candidate_id": "C0042", "top_k": 5 }`. Each result looks like this:

```json
{
  "candidate_id": "C0042",
  "model_version": "matcher-v0.3.0+taxonomy-2026.01",
  "generated_at": "2026-06-30T12:00:00Z",
  "results": [
    {
      "job_id": "J017",
      "title": "Junior Python Developer",
      "score": 78,
      "matched_required": ["python", "git"],
      "missing_required": ["sql"],
      "matched_preferred": ["fastapi"],
      "score_breakdown": {
        "required_coverage": 0.67,
        "preferred_coverage": 0.25,
        "semantic_similarity": 0.81,
        "experience_fit": 1.0,
        "mandatory_cap_applied": false
      },
      "upskilling_tip": "Adding SQL (a required skill) would raise your match. Try a free SQL course and add a small query project to your GitHub.",
      "fallback_mode": false
    }
  ]
}
```

Every number in `score_breakdown` can be checked by hand, and `model_version` pins both the model and the taxonomy version so any score can be reproduced later.

## 4. Anti-leakage, fairness and fallback

**Chronological split, not random.** Applications span Jan–Jun 2026. We split them as **Jan–Apr train, May validation, Jun test**. A random split leaks the future: the model would learn from June shortlists for a job and then be "tested" on May applications to the same job, inflating offline metrics. In production we always predict on applications that come after the training data, and the split has to mirror that. Features must also be computed as of `applied_at`, so nothing like "final number of applicants" gets used.

**Excluded from scoring (protected attributes and their proxies):**
- Gender, age and date of birth, marital status, religion, photo, name (a proxy for gender and ethnicity)
- **City.** It's kept only as a user-controlled location filter, never as a score feature, to avoid regional stereotyping.
- **University name.** It's a proxy for socioeconomic background. We score demonstrated skills instead.
- Graduation year as a raw value (a proxy for age). Only `years_exp` is used, through the experience band.

We audit **shortlist rate and mean score by city and by fresh-grad vs. experienced** on the test month. If any group's selection rate falls below 0.8× the best group's (the four-fifths rule), the release is blocked.

**Fallback policy.** If the embedding model or ML weights fail to load, or Stage 2 runs past 125 ms:
1. Drop `semantic_similarity` and renormalize the remaining weights (required 0.625, preferred 0.1875, experience 0.1875).
2. Use the deterministic rule-based score with the same taxonomy and the same mandatory-skill cap.
3. Return `"fallback_mode": true` and `model_version` with a `-rules` suffix, and emit a metric/alert.

No LLM or paid API is on the critical path, so a third-party outage can never take matching down.

## Metrics and SLOs

- **Offline:** NDCG@10 and PR-AUC on the June test set, because the top of the shortlist matters most, plus recall@100 for Stage 1.
- **Online:** p95 latency < 150 ms, error rate < 0.1%, fallback-mode rate < 1%.
- **Caching:** the normalized skills and embedding for each candidate are cached by a hash of the resume text. Job embeddings are recomputed only when a posting changes.
