"""Seeded synthetic data generator for the Resume-to-Job Matcher.

Produces three deterministic datasets:
  * candidates  (300)  - candidate_id, city, years_exp, raw_skills, resume_text
  * jobs        (60)   - job_id, title, required_skills, preferred_skills, created_at
  * outcomes    (1200) - candidate_id, job_id, applied_at, shortlisted (0/1)

Everything is driven by a local ``random.Random(seed)`` instance (never the
global RNG) and fixed base timestamps (never ``datetime.now()``), so two runs
with the same seed are byte-identical on any machine.

Usage:
    python -m matcher.data_gen --seed 42 --out data/synthetic
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

N_CANDIDATES = 300
N_JOBS = 60
N_OUTCOMES = 1200

# Fixed window: 6 months of activity (Jan 1 - Jun 30, 2026, UTC).
WINDOW_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 6, 30, 23, 59, 59, tzinfo=timezone.utc)
# Job postings are created up to 30 days before the window opens.
JOB_POST_START = WINDOW_START - timedelta(days=30)

CITIES = [
    "Lahore", "Karachi", "Islamabad", "Rawalpindi", "Faisalabad",
    "Multan", "Peshawar", "Quetta", "Sialkot", "Hyderabad",
]

# canonical skill -> messy real-world spellings seen in resumes / job posts.
# The first variant is the "clean" one; the rest simulate real messiness.
SKILL_VARIANTS: dict[str, list[str]] = {
    "python": ["Python", "python ", "PYTHON", "Python3", "py"],
    "javascript": ["JavaScript", "javascript", "JS", "Java Script"],
    "typescript": ["TypeScript", "typescript", "TS"],
    "nodejs": ["Node.js", "NodeJS", "node", "Node JS"],
    "react": ["React", "React.js", "ReactJS", "react "],
    "vue": ["Vue.js", "Vue3", "vuejs"],
    "sql": ["SQL", "sql", "Sql "],
    "postgresql": ["PostgreSQL", "Postgres", "postgres", "PSQL"],
    "mongodb": ["MongoDB", "Mongo", "mongo db"],
    "scikit-learn": ["scikit-learn", "sklearn", "Scikit Learn", "SKLearn"],
    "pandas": ["Pandas", "pandas", "pandas "],
    "numpy": ["NumPy", "numpy", "Numpy"],
    "pytorch": ["PyTorch", "pytorch", "Torch"],
    "tensorflow": ["TensorFlow", "tensorflow", "TF"],
    "machine-learning": ["Machine Learning", "ML", "machine learning"],
    "docker": ["Docker", "docker", "Docker "],
    "kubernetes": ["Kubernetes", "k8s", "K8S"],
    "aws": ["AWS", "Amazon Web Services", "aws"],
    "git": ["Git", "git", "GitHub", "Git/GitHub"],
    "fastapi": ["FastAPI", "fastapi", "Fast API"],
    "django": ["Django", "django"],
    "java": ["Java", "java", "JAVA"],
    "cpp": ["C++", "cpp", "c plus plus"],
    "excel": ["Excel", "MS Excel", "excel"],
    "power-bi": ["Power BI", "PowerBI", "powerbi"],
    "figma": ["Figma", "figma"],
    "communication": ["Communication", "communication skills", "Communication "],
}

# Job archetypes: title -> (required canonical skills pool, preferred pool)
JOB_ARCHETYPES: dict[str, tuple[list[str], list[str]]] = {
    "Junior Python Developer": (["python", "git", "sql"], ["fastapi", "django", "docker", "postgresql"]),
    "Data Analyst": (["sql", "excel", "python"], ["pandas", "power-bi", "communication"]),
    "Machine Learning Intern": (["python", "machine-learning", "pandas"], ["scikit-learn", "pytorch", "numpy", "git"]),
    "Frontend Developer": (["javascript", "react", "git"], ["typescript", "vue", "figma"]),
    "Backend Engineer (Node)": (["nodejs", "javascript", "sql"], ["mongodb", "docker", "typescript", "aws"]),
    "DevOps Associate": (["docker", "git", "aws"], ["kubernetes", "python"]),
    "Full Stack Developer": (["javascript", "react", "nodejs"], ["postgresql", "mongodb", "docker", "typescript"]),
    "Data Scientist": (["python", "machine-learning", "sql"], ["tensorflow", "pytorch", "scikit-learn", "pandas"]),
    "Software Engineer (Java)": (["java", "sql", "git"], ["docker", "aws", "cpp"]),
    "BI Developer": (["sql", "power-bi", "excel"], ["python", "communication"]),
}

LEVELS = ["Intern", "Junior", "Associate", "Mid-level", "Senior"]

UNIVERSITIES_GENERIC = ["a public university", "a private university", "an engineering university"]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _rand_ts(rng: random.Random, start: datetime, end: datetime) -> datetime:
    span = int((end - start).total_seconds())
    return start + timedelta(seconds=rng.randint(0, span))


def _messy(rng: random.Random, canonical: str) -> str:
    """Return a messy surface form for a canonical skill."""
    return rng.choice(SKILL_VARIANTS[canonical])


def _gen_candidates(rng: random.Random) -> list[dict]:
    all_skills = sorted(SKILL_VARIANTS)
    candidates = []
    for i in range(N_CANDIDATES):
        # ~20% fresh grads with sparse profiles (0 yrs, 1-3 skills).
        fresh = rng.random() < 0.20
        years_exp = 0 if fresh else rng.choice([0, 1, 1, 2, 2, 3, 4, 5, 6, 8, 10, 12])
        n_skills = rng.randint(1, 3) if fresh else rng.randint(3, 9)

        # Bias skills toward one archetype so matches are learnable.
        _, (req, pref) = rng.choice(sorted(JOB_ARCHETYPES.items()))
        pool = req + pref
        chosen: list[str] = []
        while len(chosen) < n_skills:
            s = rng.choice(pool) if rng.random() < 0.7 else rng.choice(all_skills)
            if s not in chosen:
                chosen.append(s)

        raw_skills = [_messy(rng, s) for s in chosen]
        # Some candidates write duplicates in different casing.
        if not fresh and rng.random() < 0.15:
            raw_skills.append(_messy(rng, chosen[0]))

        if fresh:
            resume_text = (
                f"Fresh graduate from {rng.choice(UNIVERSITIES_GENERIC)}. "
                f"Familiar with {', '.join(raw_skills)}. Eager to learn."
            )
        else:
            resume_text = (
                (f"{years_exp} year{'s' if years_exp != 1 else ''} of experience. " if years_exp else "Graduate with internship experience. ")
                + "Worked on projects using "
                f"{', '.join(raw_skills[:4])}"
                + (f" and {raw_skills[4]}" if len(raw_skills) > 4 else "")
                + f". {rng.choice(['Strong team player.', 'Shipped production features.', 'Built internal tools.', 'Led a small team.'])}"
            )

        candidates.append({
            "candidate_id": f"C{i + 1:04d}",
            "city": rng.choice(CITIES),
            "years_exp": years_exp,
            "raw_skills": raw_skills,
            "resume_text": resume_text,
        })
    return candidates


def _gen_jobs(rng: random.Random) -> list[dict]:
    titles = sorted(JOB_ARCHETYPES)
    jobs = []
    for i in range(N_JOBS):
        base = titles[i % len(titles)]
        req_pool, pref_pool = JOB_ARCHETYPES[base]
        level = rng.choice(LEVELS)
        title = base if base.startswith(("Junior", "Machine Learning Intern")) else f"{level} {base}"
        required = rng.sample(req_pool, k=rng.randint(2, len(req_pool)))
        preferred = rng.sample(pref_pool, k=rng.randint(1, len(pref_pool)))
        jobs.append({
            "job_id": f"J{i + 1:03d}",
            "title": title,
            "required_skills": [_messy(rng, s) for s in required],
            "preferred_skills": [_messy(rng, s) for s in preferred],
            "created_at": _iso(_rand_ts(rng, JOB_POST_START, WINDOW_START + timedelta(days=90))),
        })
    return jobs


def _canon_lookup() -> dict[str, str]:
    """Tiny internal normalizer used ONLY to simulate realistic shortlist labels.
    (The real taxonomy normalizer is built in Week 2.)"""
    return {v.strip().lower(): k for k, vs in SKILL_VARIANTS.items() for v in vs}


def _gen_outcomes(rng: random.Random, candidates: list[dict], jobs: list[dict]) -> list[dict]:
    lookup = _canon_lookup()
    canon = lambda skills: {lookup[s.strip().lower()] for s in skills}  # noqa: E731
    cand_skills = {c["candidate_id"]: canon(c["raw_skills"]) for c in candidates}
    job_req = {j["job_id"]: canon(j["required_skills"]) for j in jobs}
    job_created = {j["job_id"]: datetime.strptime(j["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) for j in jobs}
    years = {c["candidate_id"]: c["years_exp"] for c in candidates}

    seen: set[tuple[str, str]] = set()
    outcomes = []
    while len(outcomes) < N_OUTCOMES:
        c = rng.choice(candidates)["candidate_id"]
        j = rng.choice(jobs)["job_id"]
        if (c, j) in seen:
            continue
        seen.add((c, j))
        # Application must happen after the job was posted and inside the window.
        start = max(job_created[j], WINDOW_START)
        applied_at = _rand_ts(rng, start, WINDOW_END)

        req = job_req[j]
        coverage = len(cand_skills[c] & req) / len(req) if req else 0.0
        p = 0.05 + 0.6 * coverage + 0.02 * min(years[c], 5)
        shortlisted = 1 if rng.random() < min(p, 0.9) else 0

        outcomes.append({
            "candidate_id": c,
            "job_id": j,
            "applied_at": _iso(applied_at),
            "shortlisted": shortlisted,
        })
    outcomes.sort(key=lambda o: (o["applied_at"], o["candidate_id"], o["job_id"]))
    return outcomes


def generate_dataset(seed: int = 42) -> dict[str, list[dict]]:
    """Generate all three datasets deterministically from ``seed``."""
    rng = random.Random(seed)
    candidates = _gen_candidates(rng)
    jobs = _gen_jobs(rng)
    outcomes = _gen_outcomes(rng, candidates, jobs)
    return {"candidates": candidates, "jobs": jobs, "outcomes": outcomes}


def to_jsonl(rows: list[dict]) -> str:
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows)


def write_dataset(data: dict[str, list[dict]], out_dir: str | Path) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, rows in data.items():
        p = out / f"{name}.jsonl"
        # newline="\n" keeps bytes identical on Windows and Linux.
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(to_jsonl(rows))
        paths[name] = p
    return paths


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Generate seeded synthetic matcher data.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data/synthetic")
    args = ap.parse_args(argv)

    data = generate_dataset(args.seed)
    paths = write_dataset(data, args.out)
    shortlisted = sum(o["shortlisted"] for o in data["outcomes"])
    print(f"seed={args.seed}")
    for name, p in paths.items():
        print(f"  {name:<11} {len(data[name]):>5} rows -> {p.as_posix()}")
    print(f"  shortlist rate: {shortlisted / len(data['outcomes']):.1%}")


if __name__ == "__main__":
    main()
