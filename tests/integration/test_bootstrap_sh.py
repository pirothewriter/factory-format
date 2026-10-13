"""bootstrap.sh 셸 진입점의 방어 동작."""
import os
import shutil
import subprocess

from conftest import ROOT

SCRIPT = ROOT / "bootstrap.sh"


def run(args, cwd=None, script=SCRIPT, env=None, inp=None):
    return subprocess.run(["sh", str(script), *args], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, **(env or {})}, input=inp, timeout=120)


def test_sh_reexecs_with_bash_and_shows_help():
    # 목적: `sh bootstrap.sh`로 실행해도 bash로 다시 실행되어 정상 동작하는지
    r = run(["--help"])
    assert r.returncode == 0
    assert "--analysis-fixture" in r.stdout


def test_unknown_option_exits_2():
    # 목적: 오타 난 옵션이 무시되지 않고 사용법과 함께 종료 코드 2
    r = run(["--bogus"])
    assert r.returncode == 2


def test_refuses_outside_seed(tmp_path):
    # 목적: 생성된 팩토리나 복사본(시드 sentinel 없음)에서 실행을 거부하는지
    copy = tmp_path / "bootstrap.sh"
    shutil.copy(SCRIPT, copy)
    r = run(["--help"], script=copy)
    assert r.returncode == 1
    assert "시드 저장소에서만" in r.stderr


def test_interrupt_keeps_work_dir_and_removes_staging(tmp_path):
    # 목적: 중단 시 staging은 지우고 .work/<runId>는 원인 확인용으로 남기는지
    #       (intake에서 입력이 끊기면 실패 → EXIT trap 동작)
    env = {"FACTORY_RUN_ID": "t-int", "FACTORY_WORK_ROOT": str(tmp_path), "FACTORY_SKIP_CLAUDE_CHECK": "1"}
    (tmp_path / "t-int" / "staging").mkdir(parents=True)
    r = run([], env=env, inp="")
    assert r.returncode != 0
    assert (tmp_path / "t-int").is_dir()
    assert not (tmp_path / "t-int" / "staging").exists()
    assert "중단되었습니다" in r.stderr
