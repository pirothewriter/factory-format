"""Task 2.1: bin/verify — tier 실행·실패 요약·고정 환경·flaky·red 기대·예산·증거 기록."""
import json
import subprocess
import sys

import pytest
import yaml

from conftest import ROOT, SAMPLES
from factory_bootstrap import render, verify_runtime as vr

FLAKY = 'n=$(cat .cnt 2>/dev/null || echo 0); echo $((n+1)) > .cnt; [ "$n" -ge 1 ] || { echo "FAIL  tests/a.test.ts > sometimes"; exit 1; }'


def git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def factory(tmp_path):
    """bin/verify·evidence·run-log와 런타임을 갖춘 팩토리 + base 커밋이 있는 대상 레포."""
    root = tmp_path / "factory"
    render.install_runtime(root)
    (root / "bin").mkdir()
    for name in ("verify", "evidence", "run-log"):
        (root / "bin" / name).write_bytes((ROOT / "templates/factory/bin" / name).read_bytes())
        (root / "bin" / name).chmod(0o755)
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src/cart.ts").write_text("export const x = 1\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qam", "init", "--allow-empty")
    git(repo, "add", ".")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "base")
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    cfg = yaml.safe_load((SAMPLES / "factory.yaml").read_text(encoding="utf-8"))
    u = cfg["units"][0]
    u["path"] = u["repo"] = str(repo)
    u["verify"] = {"fast": {"lint": "true", "test": "echo related $CHANGED_FILES", "test_all": "echo all-tests"},
                   "gate": {"build": "true"}}
    cfg["units"] = [u]
    cfg["roster"] = [r for r in cfg["roster"] if r["role"] != "web-engineer"]
    for r in cfg["roster"]:
        r["units"] = ["api"]
    cfg["models"]["roles"].pop("web-engineer")
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")
    return root, repo, base, cfg


def set_fast(root, cfg, fast, **verification):
    cfg["units"][0]["verify"]["fast"] = fast
    cfg["verification"].update(verification)
    (root / "factory.yaml").write_text(yaml.safe_dump(cfg, allow_unicode=True), encoding="utf-8")


def run(root, repo, base, *args):
    return subprocess.run([sys.executable, str(root / "bin/verify"), "api", "cart", "--workdir", str(repo),
                           "--base", base, *args], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root), "HOME": str(root)})


def attempts(root, key="1.1"):
    return json.loads((root / f"logs/evidence/cart/{key}.json").read_text())["attempts"]


def test_pass_records_attempt_and_uses_fallback_without_changes(factory):
    # 목적: 통과 시 종료 0, 증거에 시도가 쌓이고, 변경 파일이 없으면 $CHANGED_FILES 명령 대신 test_all을 실행
    root, repo, base, _ = factory
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1")
    assert r.returncode == 0, r.stdout + r.stderr
    a = attempts(root)[-1]
    assert [c["cmd"] for c in a["commands"]] == ["true", "echo all-tests"] and a["tier"] == "fast"
    (repo / "src/cart.ts").write_text("export const x = 2\n")
    run(root, repo, base, "--tier", "fast", "--task", "1.1")
    a = attempts(root)[-1]
    assert a["commands"][1]["cmd"] == "echo related $CHANGED_FILES" and a["changed_files"] == ["src/cart.ts"]
    assert len(attempts(root)) == 2


def test_fixed_env_injected(factory):
    # 목적: 고정 실행 환경과 변경 파일 변수가 하위 프로세스에 전달됨(결정성)
    root, repo, base, cfg = factory
    (repo / "tests").mkdir()
    (repo / "tests/a.test.ts").write_text("x")
    set_fast(root, cfg, {"test": 'echo "$CI|$TZ|$PYTHONHASHSEED|$NO_COLOR|$CHANGED_TESTS|${FACTORY_SEED:+seed}" > env.out'})
    assert run(root, repo, base, "--tier", "fast", "--task", "1.1").returncode == 0
    assert (repo / "env.out").read_text().strip() == "1|UTC|0|1|tests/a.test.ts|seed"


def test_failure_summary_and_secret_mask(factory):
    # 목적: 실패는 종료 1, 실패 테스트 이름을 뽑고 출력은 요약·마스킹(통과한 명령 본문은 남기지 않음)
    root, repo, base, cfg = factory
    noisy = "; ".join(f"echo pass-line-{i}" for i in range(80))
    set_fast(root, cfg, {"lint": "echo lint-noise", "test": f"{noisy}; echo \"Error: request failed API_KEY=sk-secret-123\"; "
                         "echo 'FAILED tests/test_cart.py::test_total - assert 3 == 4'; exit 1"},
             flaky={"reruns": 0, "action": "quarantine"})
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1")
    assert r.returncode == 1
    a = attempts(root)[-1]
    lint, test = a["commands"]
    assert lint["status"] == "pass" and "excerpt" not in lint
    assert test["status"] == "fail" and test["failures"] == [{"test": "tests/test_cart.py::test_total"}]
    assert "sk-secret-123" not in test["excerpt"] and "API_KEY=***" in test["excerpt"]
    assert "pass-line-3" not in test["excerpt"]  # 실패 신호 없는 줄은 버림
    assert "tests/test_cart.py::test_total" in r.stdout


def test_flaky_detected_and_not_pass(factory):
    # 목적: 재실행으로 통과하면 flaky(종료 5) — 통과로 치지 않음. reruns=0이면 같은 명령이 fail(판별이 실제로 작동)
    root, repo, base, cfg = factory
    set_fast(root, cfg, {"test": FLAKY})
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1")
    assert r.returncode == 5 and "flaky" in r.stdout
    a = attempts(root)[-1]
    assert a["commands"][0]["status"] == "flaky" and a["flaky"] == ["tests/a.test.ts > sometimes"]
    (repo / ".cnt").unlink()
    set_fast(root, cfg, {"test": FLAKY}, flaky={"reruns": 0, "action": "quarantine"})
    assert run(root, repo, base, "--tier", "fast", "--task", "1.1").returncode == 1


def test_expect_red(factory):
    # 목적: --expect red는 fast.test만 실행해 실패하면 red: ok(0), 통과하면 unexpected-pass(1)
    root, repo, base, cfg = factory
    set_fast(root, cfg, {"lint": "exit 1", "test": "echo 'FAIL x'; exit 1"})
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1", "--expect", "red")
    assert r.returncode == 0
    a = attempts(root)[-1]
    assert a["red"] == "ok" and [c["name"] for c in a["commands"]] == ["test"] and "reruns" not in a["commands"][0]
    set_fast(root, cfg, {"test": "true"})
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1", "--expect", "red")
    assert r.returncode == 1 and attempts(root)[-1]["red"] == "unexpected-pass"


def test_timeout_is_not_red_and_exits_6(factory, monkeypatch):
    # 목적: red 기대 실행의 시간 초과는 red: ok가 아니다(check-first 근거가 아님, lol 실측 5건) — 종료 코드 6(판정 불가)
    root, repo, base, cfg = factory
    monkeypatch.setattr(vr, "TIMEOUTS", {"fast": 1, "gate": 1})
    unit = dict(cfg["units"][0], verify={"fast": {"test": "sleep 5"}, "gate": {}})
    a = vr.verify_tier(root, cfg, unit, "cart", "fast", task="1.1", expect="red", workdir=repo, base_sha=base)
    assert a["red"] == "timeout" and vr.exit_code(a) == vr.EXIT_TIMEOUT
    assert "시간 초과는 red가 아닙니다" in vr.render_table("api", a)
    # green: 시간 초과만 있으면 6, 실패가 함께 있으면 실패(1)
    unit["verify"]["fast"] = {"lint": "true", "test": "sleep 5"}
    a = vr.verify_tier(root, cfg, unit, "cart", "fast", task="1.1", workdir=repo, base_sha=base)
    assert vr.exit_code(a) == vr.EXIT_TIMEOUT and "판정 불가" in vr.render_table("api", a)
    unit["verify"]["fast"] = {"lint": "exit 1", "test": "sleep 5"}
    a = vr.verify_tier(root, cfg, unit, "cart", "fast", task="1.1", workdir=repo, base_sha=base)
    assert vr.exit_code(a) == 1


def test_budget_consecutive_alert_and_reset(factory):
    # 목적: fast 예산 초과가 2회 연속이면 런 로그에만 기록(사람 escalation 아님, 개편 3.2), 예산 안으로 들어오면 카운터 0
    root, repo, base, cfg = factory
    set_fast(root, cfg, {"test": "sleep 1.1"}, fast_budget_sec=1)
    r1 = run(root, repo, base, "--tier", "fast", "--task", "1.1")
    r2 = run(root, repo, base, "--tier", "fast", "--task", "1.1")
    assert r1.returncode == r2.returncode == 0
    assert "BUDGET_ALERT" not in r1.stdout + r2.stdout and "연속 예산" not in r2.stdout  # 5회 전에는 lead에게도 조용
    assert attempts(root)[-1]["budget_exceeded"] is True
    set_fast(root, cfg, {"test": "true"}, fast_budget_sec=60)
    run(root, repo, base, "--tier", "fast", "--task", "1.1")
    assert json.loads((root / "logs/evidence/_budget.json").read_text())["api"] == 0
    events = [json.loads(l) for f in (root / "logs/runs").glob("*.jsonl") for l in f.read_text().splitlines()]
    assert any(e["event"] == "note" and e.get("kind") == "fast_budget" and e["consecutive"] == 2 for e in events)
    assert not any(e["event"] == "escalation" and e.get("reason") == "fast_budget" for e in events)


def test_gate_tier_key_without_task(factory):
    # 목적: --task 없이 gate를 돌리면 unit-tier 키(api-gate)로 기록
    root, repo, base, _ = factory
    assert run(root, repo, base, "--tier", "gate").returncode == 0
    assert attempts(root, "api-gate")[-1]["tier"] == "gate"


def test_bad_slug_rejected_before_running(factory):
    # 목적: 잘못된 slug/task는 명령 실행 전에 종료 2
    root, repo, base, cfg = factory
    set_fast(root, cfg, {"test": "touch ran"})
    r = subprocess.run([sys.executable, str(root / "bin/verify"), "api", "../x", "--tier", "fast", "--workdir", str(repo)],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root)})
    assert r.returncode == 2 and not (repo / "ran").exists()


# ---------------------------------------------------------------- 함수 단위

def test_junit_preferred(tmp_path):
    # 목적: JUnit XML이 있으면 그 실패 이름·메시지를 쓴다
    x = tmp_path / "junit.xml"
    x.write_text('<testsuite><testcase classname="CartTest" name="total"><failure message="expected 3 but was 4"/></testcase>'
                 '<testcase classname="CartTest" name="ok"/></testsuite>')
    assert vr.parse_junit(x) == [{"test": "CartTest.total", "msg": "expected 3 but was 4"}]


def test_summarize_caps_bytes():
    # 목적: 명령당 바이트 상한을 지킨다
    out = "\n".join(f"Error: boom {i} " + "x" * 200 for i in range(100))
    s = vr.summarize(out, max_lines=40, max_bytes=1024)
    assert len(s.encode()) <= 1024 + 20 and s.endswith("(잘림)")


@pytest.mark.parametrize("path,globs,ok", [
    ("tests/a.test.ts", ["**/*.test.*"], True),
    ("a.test.ts", ["**/*.test.*"], True),
    ("src/a.ts", ["**/*.test.*", "**/__tests__/**"], False),
    ("src/__tests__/x.ts", ["**/__tests__/**"], True),
    ("tests/sub/test_x.py", ["tests/**"], True),
    ("pkg/tests/test_x.py", ["tests/**"], False),
    ("pkg/test_x.py", ["**/test_*.py"], True),
    ("src/test/java/A.java", ["src/test/**"], True),
])
def test_glob_matching(path, globs, ok):
    # 목적: 테스트 파일 판별 glob(**/ 0개 이상 디렉토리)이 테스트/구현을 정확히 가름 — red-check의 전제
    assert vr.match_any(path, globs) is ok


def test_timeout_kills_and_marks(tmp_path, monkeypatch):
    # 목적: 타임아웃은 재실행 없이 timeout 상태로 기록하고, 끊기기 전까지 끝난 항목의 소요 시간을 남긴다
    cmd = "echo ' ✓ tests/fast.test.ts (2 tests) 120ms'; echo ' ✓ tests/slow.test.ts (9 tests) 4500ms'; sleep 5"
    r = vr.run_command("test", cmd, tmp_path, vr.build_env("s", [], []), timeout=1, reruns=1,
                       out_cfg={}, junit=None, quarantined=set())
    assert r["status"] == "timeout" and "reruns" not in r
    assert [s["item"] for s in r["slowest"]] == ["tests/slow.test.ts (9 tests)", "tests/fast.test.ts (2 tests)"]
    assert r["slowest"][0]["seconds"] == 4.5


def test_by_recorded(factory):
    # 목적: 시도 작성자(--by > $FACTORY_ROLE > unknown)가 증거에 남음 — check 작성자 분리 판정의 근거
    root, repo, base, cfg = factory
    set_fast(root, cfg, {"test": "echo 'FAIL x'; exit 1"})
    run(root, repo, base, "--tier", "fast", "--task", "1.1", "--expect", "red", "--by", "qa-engineer")
    assert attempts(root)[-1]["by"] == "qa-engineer"
    r = subprocess.run([sys.executable, str(root / "bin/verify"), "api", "cart", "--workdir", str(repo), "--base", base,
                        "--tier", "fast", "--task", "1.1", "--expect", "red"], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin", "FACTORY_ROOT": str(root), "FACTORY_ROLE": "api-engineer"})
    assert attempts(root)[-1]["by"] == "api-engineer", r.stderr
    run(root, repo, base, "--tier", "fast", "--task", "1.1", "--expect", "red")
    assert attempts(root)[-1]["by"] == "unknown"


def test_reuse_skips_rerun_on_same_code(factory, tmp_path):
    # 목적: --reuse는 같은 코드(head·diff 지문)·같은 명령으로 통과한 마지막 green이 있으면 다시 실행하지 않고
    # 시도도 쌓지 않는다(예산 미소모). 코드가 바뀌거나 red-check 결과가 없으면 정상 실행한다 (L0 재실행 생략)
    root, repo, base, cfg = factory
    counter = tmp_path / "runs.log"
    set_fast(root, cfg, {"test": f"echo x >> {counter}"})
    (repo / "src/cart.ts").write_text("export const x = 2\n")
    assert run(root, repo, base, "--tier", "fast", "--task", "1.1").returncode == 0
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1", "--reuse")
    assert r.returncode == 0 and "재사용" in r.stdout, r.stdout + r.stderr
    assert len(attempts(root)) == 1 and counter.read_text().count("x") == 1
    # red-check가 요구되는데 마지막 green에 red-check 결과가 없으면 다시 실행
    run(root, repo, base, "--tier", "fast", "--task", "1.1", "--reuse", "--red-check")
    assert len(attempts(root)) == 2 and "red_check" in attempts(root)[-1]
    # 코드가 바뀌면 다시 실행
    (repo / "src/cart.ts").write_text("export const x = 3\n")
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1", "--reuse")
    assert "재사용" not in r.stdout and len(attempts(root)) == 3
    # verify 명령이 바뀌어도 다시 실행
    set_fast(root, cfg, {"test": f"echo y >> {counter}"})
    run(root, repo, base, "--tier", "fast", "--task", "1.1", "--reuse")
    assert len(attempts(root)) == 4


def test_reuse_never_reuses_failure(factory):
    # 목적: 마지막 green이 실패면 재사용하지 않는다(실패를 고정하지 않음)
    root, repo, base, cfg = factory
    set_fast(root, cfg, {"test": "echo 'FAIL x'; exit 1"}, flaky={"reruns": 0, "action": "quarantine"})
    run(root, repo, base, "--tier", "fast", "--task", "1.1")
    r = run(root, repo, base, "--tier", "fast", "--task", "1.1", "--reuse")
    assert r.returncode == 1 and "재사용" not in r.stdout and len(attempts(root)) == 2


def test_reuse_requires_fast_green_task(factory):
    # 목적: --reuse는 task의 fast green 시도에만 쓸 수 있다(사용 오류 2)
    root, repo, base, _ = factory
    assert run(root, repo, base, "--tier", "gate", "--reuse").returncode == 2
    assert run(root, repo, base, "--tier", "fast", "--task", "1.1", "--expect", "red", "--reuse").returncode == 2
