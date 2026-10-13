"""하위 명령 디스패처(__main__) 테스트."""
from factory_bootstrap.__main__ import STEPS, main


def test_help_lists_all_steps(capsys):
    # 목적: --help가 모든 단계를 노출해 사용자가 진입점을 찾을 수 있는지 보장
    assert main(["--help"]) == 0
    out = capsys.readouterr().out
    for step in STEPS:
        assert step in out


def test_unknown_step_exits_2(capsys):
    # 목적: 오타 난 단계명은 조용히 무시되지 않고 사용법과 함께 종료 코드 2
    assert main(["nope"]) == 2
    assert "알 수 없는 단계" in capsys.readouterr().err
