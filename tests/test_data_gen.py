from datetime import datetime

from matcher.data_gen import (
    N_CANDIDATES,
    N_JOBS,
    N_OUTCOMES,
    generate_dataset,
    to_jsonl,
    write_dataset,
)


def test_same_seed_is_identical():
    run1 = generate_dataset(seed=42)
    run2 = generate_dataset(seed=42)
    assert run1 == run2


def test_same_seed_writes_byte_identical_files(tmp_path):
    a = write_dataset(generate_dataset(42), tmp_path / "a")
    b = write_dataset(generate_dataset(42), tmp_path / "b")
    for name in a:
        assert a[name].read_bytes() == b[name].read_bytes()


def test_different_seed_differs():
    assert generate_dataset(42) != generate_dataset(7)


def test_row_counts():
    d = generate_dataset(42)
    assert len(d["candidates"]) == N_CANDIDATES == 300
    assert len(d["jobs"]) == N_JOBS == 60
    assert len(d["outcomes"]) == N_OUTCOMES == 1200


def test_schemas():
    d = generate_dataset(42)
    assert set(d["candidates"][0]) == {"candidate_id", "city", "years_exp", "raw_skills", "resume_text"}
    assert set(d["jobs"][0]) == {"job_id", "title", "required_skills", "preferred_skills", "created_at"}
    assert set(d["outcomes"][0]) == {"candidate_id", "job_id", "applied_at", "shortlisted"}
    assert {o["shortlisted"] for o in d["outcomes"]} == {0, 1}


def test_ids_are_unique_and_referential():
    d = generate_dataset(42)
    cids = {c["candidate_id"] for c in d["candidates"]}
    jids = {j["job_id"] for j in d["jobs"]}
    assert len(cids) == 300 and len(jids) == 60
    pairs = {(o["candidate_id"], o["job_id"]) for o in d["outcomes"]}
    assert len(pairs) == 1200  # no duplicate applications
    assert all(c in cids and j in jids for c, j in pairs)


def test_outcomes_span_six_months_and_follow_job_posting():
    d = generate_dataset(42)
    parse = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    months = {parse(o["applied_at"]).month for o in d["outcomes"]}
    assert months == {1, 2, 3, 4, 5, 6}
    created = {j["job_id"]: parse(j["created_at"]) for j in d["jobs"]}
    assert all(parse(o["applied_at"]) >= created[o["job_id"]] for o in d["outcomes"])


def test_data_is_realistically_messy():
    d = generate_dataset(42)
    skills = [s for c in d["candidates"] for s in c["raw_skills"]]
    assert any(s != s.strip() for s in skills), "expected trailing-space variants"
    lowered = {s.strip().lower() for s in skills}
    assert {"node.js", "nodejs"} & lowered, "expected Node.js aliases"
    assert any(c["years_exp"] == 0 and len(c["raw_skills"]) <= 3 for c in d["candidates"]), "expected sparse fresh grads"
    assert len({c["years_exp"] for c in d["candidates"]}) >= 5


def test_jsonl_is_stable():
    rows = generate_dataset(42)["jobs"]
    assert to_jsonl(rows) == to_jsonl(rows)
    assert to_jsonl(rows).count("\n") == 60
