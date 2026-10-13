# Implementation Summary: Software Factory Bootstrapper

**Spec:** doc/specs/software-factory-bootstrapper/02-specification.md
**Tasks:** doc/specs/software-factory-bootstrapper/03-tasks.md
**Created:** 2026-10-13
**Last Updated:** 2026-10-13
**Branch:** preflight/software-factory-bootstrapper

## Progress

| Status | Count |
|--------|-------|
| Completed | 17 (MVP 전부) |
| In Progress | 0 |
| Pending | 11 (P2 8 · P3 3) |

| 마일스톤 | 진행 |
|---|---|
| MVP (사양서 Phase 1) | ✅ 17 / 17 |
| P2 (전체 결정 범위) | ⏳ 0 / 8 |
| P3 (품질 보증) | ⏳ 0 / 3 |

## Session Log

### Session 1 — 2026-10-13

**완료한 Tasks (커밋 16개, 테스트 157개 통과)**

| Task | 내용 | 검증 |
|---|---|---|
| 1.1 | 시드 골격, 하위 명령 디스패처, 공통 유틸 | 단위 |
| 1.2 | 단계 간 계약 JSON Schema 6종 | 단위 19 |
| 1.3 | `bootstrap.sh` + preflight (Claude CLI 기능 감지) | 단위·셸 통합 |
| 1.4 | intake (경로 정규화·존재 시 거부·포함 관계 거부) | 단위 8 |
| 2.1 | 결정론적 스캔 (TS/JS·Python·모노레포·CI) | 단위 18 + 실제 레포 3개 |
| 2.2 | `claude -p` 헤드리스 분석 + 제안 보정 | 단위 11 + **실제 LLM 1회** |
| 2.3 | 오프라인 결정 콘솔/문서 HTML 빌더 | 단위 13 + headless Chrome |
| 2.4 | 부트스트랩 결정 생성·회수 (붙여넣기/다운로드 감시) | 단위 11 + **사용자 직접 사용** |
| 2.5 | `factory.yaml` 생성·의미 검증 | 단위 10 |
| 2.6 | Jinja2 렌더 엔진 + 팩토리 런타임 설치 | 단위 7 |
| 2.7 | Claude 하네스 템플릿 (CLAUDE.md·settings·agents·rules·docs) | 렌더 검증 11 |
| 2.8 | 핵심 loop skill (claudeflow 8개 이식 + plan/execute/verify/status) | 렌더 검증 |
| 2.9 | `bin/judge` L1 판정 래퍼 | 단위 19 + **실제 호출** |
| 2.10 | `bin/wt` · `bin/run-log` · `bin/console` | 통합 7 |
| 2.11 | DoD 검사 (`check.py`, `bin/factory-check`) | 단위 11 |
| 4.1 | fixture 2종 E2E (`tests/e2e/bootstrap_e2e.sh`) | **E2E 전체 통과** |
| 5.1 | 시드 README | E2E와 같은 경로 |

**실측 검증 (mock이 아닌 실제 실행)**

- **헤드리스 분석** (haiku, 임시 mini-api 레포): 2회 호출, 약 1분, \$0.02 상당
  - 위험 등급 high를 추론했고, `src/payments/**` 를 위험 경로로 감지했으며, 도메인 rule 2개와 gate 3개 초안을 만들었다
  - `.env` 값은 읽지 않았다
- **결정 콘솔**: 사용자가 직접 결정 21개를 골라 제출했고, 이를 그대로 factory.yaml → 팩토리 렌더까지 이었다
- **`bin/judge`** (키 없는 환경): Jev 호출이 실패한 뒤 Haiku로 폴백했다. 통과 사례는 `pass`(p=0.85, exit 0), 실패 사례는 `fail`(p=0.97, exit 1)로 판정했고 근거가 구체적이었다
- **bootstrap.sh 전체** (mini-api + 사용자 결정): 0~8단계를 완주했다(45개 파일, 런타임 venv, 첫 커밋). 실제 `pnpm` verify가 실패해 STATUS=incomplete가 되었고, 리포트에 원인이 정확히 기록되었다
- **E2E** (fixture 2종): 종료 코드 0, STATUS=ready, factory-check 통과, LLM 호출 0회, 재실행 거부를 모두 확인했다

**실측으로 찾아 고친 문제**

| 문제 | 발견 경로 | 조치 |
|---|---|---|
| `claude --bare` 는 구독(OAuth) 로그인을 쓰지 않아 "Not logged in" | 실제 호출 | `--setting-sources ""` 로 격리 |
| `--json-schema` 가 `$schema`(2020-12 URI)를 거부 | 실제 분석 | LLM용 스키마에서 메타 키 제거 + 회귀 테스트 |
| 구조화 출력에 턴이 하나 더 필요 | 실제 호출 | `--max-turns` ≥ 2 |
| macOS에 `timeout` 명령이 없음 | 셸 실행 | Python subprocess 타임아웃 사용 |
| 목록 안에 들여쓴 표·코드 블록이 목록 문단에 흡수됨 | headless Chrome 렌더 | 내장 md 렌더러 수정 |
| 본문의 `<script>` 글자를 문법 검사가 실행 스크립트로 오인 | 실제 03-tasks.md | 데이터 블록 제외 후 검사 |
| 생성된 팩토리에 venv가 없어 `bin/*` 이 PyYAML 없이 실패 | 실제 judge 실행 | `.factory/venv` 생성 + 자동 재실행 |
| macOS에 `python` 이 없는데 pip 프로젝트의 verify 후보가 `python -m pytest` | E2E | `python3 -m pytest` |
| 부트스트랩 콘솔의 [프롬프트로 복사]가 터미널 회수 흐름과 혼동됨 | **사용자 테스트** | 콘솔 `actions` 필드로 숨김 |
| Jev를 골랐는데 키가 없어도 경고가 없음 | 사용자 결정 검토 | compose 단계에서 경고 |

**사양 대비 변경 (각 task Completion Summary에 기록)**

- `bin/_factory_lib.py` 대신 시드 모듈(common·compose·console·models·check)을 `<factory>/.factory/lib` 에 복사해 재사용한다(코드 중복 제거)
- factory.yaml에 `roster`·`rules`·`skills`·`dependency_patterns` 최상위 필드를 추가했다(render에 필요)
- `worktree_root` 토큰은 `{{factory}}` 대신 `{factory}` 를 쓴다(placeholder 검사와 충돌 방지)
- OQ6: "추천"(high면 claude 제한)과 "미응답 기본값"(Jev 유지)을 분리했다
- 활성 loop의 skill 누락은 P2 skill(intake·pr·feedback)에 한해 Task 3.3 전까지 경고로 처리한다

**병렬화**

- 2.9·2.10(bin 도구)과 2.8의 claudeflow 이식은 서브에이전트가 병렬로 구현했다. lead가 검토·실측·커밋을 맡았다
- 03-tasks.md 상태 갱신과 커밋은 lead만 했다(충돌 방지)

## Known Issues

- **Jev 요청/응답 형식 미확정 (사양 Open Question 1)**: `_jev_request` / `_jev_parse` 에 TODO가 있다. 이 머신에 `OPENROUTER_API_KEY` 가 없어 실제 Jev는 호출해 보지 못했다(폴백 경로만 실측)
- **gh·codex 미설치 환경**이라 draft PR 자동화와 Codex 교차 리뷰는 검증하지 못했다(둘 다 P2)
- DoD의 verify는 원본 레포에서 실행된다(실행 전 확인). 빌드 산출물이나 `node_modules` 가 생길 수 있다
- 모노레포에서 한 unit으로 `bin/wt remove` 를 하면 같은 worktree를 쓰는 다른 unit 공간도 지워진다(merge 확인 후라 안전하고 stderr로 안내한다)
- 생성된 팩토리 안에서 실제 `claude` 세션으로 loop(plan → execute → verify)를 끝까지 돌려 보는 검증은 아직 하지 않았다

## Next Steps

- [ ] 독립 코드 리뷰 결과 반영 (진행 중)
- [ ] P2: 3.1 JVM 감지 → 3.2 Codex 듀얼 하네스 → 3.3 나머지 loop skill(intake·pr·feedback) → 3.4 xreview/어댑터 → 3.5 factory-sync → 3.6 리포트 HTML → 3.7 옵션 렌더 → 5.2 사양서 동기화
- [ ] P3: 4.2 fixture 4종 E2E, 4.3 promptfoo judge 회귀, 4.4 CI
- [ ] 생성된 팩토리에서 실제 `claude` 로 작은 기능 하나를 plan → verify까지 돌려 보는 수동 검증
