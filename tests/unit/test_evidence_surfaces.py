"""하네스 보강 2.2: 증거 문서 — 사람이 직접 볼 곳(스키마·마이그레이션 등), 읽지 않은 변경, 진행 궤적, 예측 칸."""
from factory_bootstrap import evidence


def green(files, status="pass", rc=None, ti=None):
    a = {"at": "x", "tier": "fast", "expect": "green", "changed_files": files,
         "commands": [{"name": "test", "cmd": "t", "status": status}]}
    if rc:
        a["red_check"] = {"result": rc}
    if ti:
        a["test_integrity"] = ti
    return a


def task(key, attempts, judgments=()):
    return {"slug": "s", "task": key, "unit": "api", "title": f"t{key}",
            "check": {"kind": "unit", "ref": "t", "reason": None}, "criteria": [],
            "attempts": list(attempts), "judgments": [{"level": lv, "answer": "pass", "at": "x"} for lv in judgments]}


RED = {"at": "x", "tier": "fast", "expect": "red", "red": "ok", "commands": []}


def test_surfaces_classify_contract_files():
    t = task("1.1", [green(["db/migrate/20261201_add.rb", "src/a.ts", "prisma/schema.prisma", "api/openapi.yaml",
                            "package.json", ".github/workflows/ci.yml", "src/payments/V3__fee.sql"])])
    kinds = {f: k for _, f, k in evidence.surfaces([t])}
    assert kinds == {"db/migrate/20261201_add.rb": "migration", "prisma/schema.prisma": "schema",
                     "api/openapi.yaml": "public-api", "package.json": "dependency",
                     ".github/workflows/ci.yml": "ci-config", "src/payments/V3__fee.sql": "migration"}


def test_unreviewed_only_tasks_below_l2_with_changes():
    ts = [task("1.1", [green(["a"])], ["L0'", "L1"]), task("1.2", [green(["b"])], ["L0'", "L2"]),
          task("1.3", [green([])], ["L1"]), task("1.4", [green(["c"])])]
    assert evidence.unreviewed(ts) == [("1.1", "L1", ["a"]), ("1.4", None, ["c"])]


def test_trajectory_from_attempts_only():
    t = task("1.1", [RED, green(["a"], "fail"), green(["a"], "fail"), green(["a"], rc="ok")], ["L0'", "L1"])
    assert evidence.trajectory(t) == "red ✓ → fast ✗✗✓ → red-check ok → 판정 L1"
    weak = {"result": "weakened", "findings": [{"kind": "tests-removed", "file": "t.py", "before": 3, "after": 1}]}
    t2 = task("1.2", [RED, green(["a"], rc="ok", ti=weak)])
    assert evidence.trajectory(t2) == "red ✓ → fast ✓ → red-check ok → ⚠ 테스트 약화"


def test_render_md_and_pr_body_sections(tmp_path):
    weak = {"result": "weakened", "findings": [{"kind": "test-file-deleted", "file": "tests/old.py", "before": 2, "after": 0}]}
    for t in (task("1.1", [RED, green(["src/a.ts", "db/migrations/001.sql"], rc="ok", ti=weak)], ["L0'", "L1"]),
              task("1.2", [RED, green(["src/b.ts"], rc="ok")], ["L0'", "L2"])):
        evidence.save(evidence.evidence_path(tmp_path, "s", t["task"]), t)
    md = evidence.render_md(tmp_path, "s")
    head = md.split("## task별 요약")[0]
    assert "## 출하 판단 전에 적기" in head and "예상 실패 지점" in head
    assert "| DB 마이그레이션 | `db/migrations/001.sql` | 1.1 |" in head
    assert "1.1: 테스트 파일 삭제: tests/old.py" in head
    assert "| 1.1 | L1 | src/a.ts, db/migrations/001.sql |" in head and "| 1.2 |" not in head
    assert "## 진행 궤적" in md and "| 1.1 | red ✓ → fast ✓ → red-check ok → ⚠ 테스트 약화 → 판정 L1 |" in md
    pr = evidence.pr_body(tmp_path, "s")
    assert "**직접 볼 곳(스키마·마이그레이션·API·의존성·CI):** `db/migrations/001.sql`" in pr
    assert "**사람·리뷰어가 읽지 않은 변경:** task 1.1 — 결정적 검사와 L1 분류만 거침" in pr


def test_render_md_empty_states(tmp_path):
    t = task("1.1", [RED, green(["src/a.ts"], rc="ok")], ["L0'", "L2"])
    evidence.save(evidence.evidence_path(tmp_path, "s", "1.1"), t)
    md = evidence.render_md(tmp_path, "s")
    assert "스키마·마이그레이션·공개 API·의존성·CI 변경: 없음" in md
    assert "없음 — 모든 변경 task가 L2 리뷰 이상을 거쳤습니다" in md
