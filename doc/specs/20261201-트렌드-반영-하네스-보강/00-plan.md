# 트렌드 반영 하네스 보강 계획

> **상태:** Phase 0~2 구현 완료 (2026-12-01 승인, 같은 날 구현) · Phase 3은 관찰 · **대상:** factory-format 시드(`templates/factory/`, `lib/factory_bootstrap/`)와 시드 개발 설정(`.claude/`)
> **구현 기록:** 문서 끝 "9. 구현 기록" · 브랜치 `feat/harness-hardening-phase0-2`

## 1. 요약

최근 6개월(2026-06~12) Latent Space · Addy Osmani · The Pragmatic Engineer(및 Pragmatic Bookshelf)를 조사해 현재 팩토리와 비교했습니다.

- **이미 정렬된 것:** 검증 루프의 뼈대(check-first, red-check, oracle 강도, 판정 cascade, dark/lit, differential, 짧은 fast tier, 목차형 CLAUDE.md)는 조사한 사례들과 같은 방향이거나 더 구체적입니다
- **보강할 것 (두 축):**
  1. **지시문 → 장치:** 🚧 gate와 "테스트 약화 금지"가 지시문으로만 존재합니다. 기계적으로 막습니다
  2. **루프를 잰다:** 예산·중단 조건·성과 지표가 없고, 판정자 모델 교체를 eval로 막지 않습니다
- **바로 고칠 결함:** 시드 개발 설정의 deny 규칙 형식 오류, 로드되지 않는 skill 2개

## 2. 목표 / 비목표

**목표**

- G1. 사람 승인 gate와 테스트 무결성을 **결정적 장치**로 강제한다
- G2. 판정자(judge·reviewer) 모델·프롬프트 교체를 **회귀 eval 통과**에 묶는다
- G3. 루프마다 **비용·결과·개입**을 기록해 dark 운영의 근거를 만든다
- G4. 사람이 출하를 판단하는 증거 화면에 **읽지 않은 부분과 위험 표면**을 드러낸다

**비목표**

- 팀 규모 전제의 승인 인원 분류(Anthropic식 "PR당 승인자 수")
- 형식 검증(Lean·SMT) 도입 — 관찰 대상(Phase 3)으로만 둔다
- 기존에 생성된 팩토리로의 전파(시드 정책상 전파하지 않음)

## 3. 현재 상태 진단

| # | 항목 | 현재 | 근거 위치 |
|---|---|---|---|
| D1 | 시드 개발 deny 규칙 | `".env"`, `"**/*.key"` 처럼 도구 접두 없음 → 의도대로 동작하지 않을 가능성 | `.claude/settings.json` |
| D2 | 시드 개발 skill | `skills/spec-create.md`, `spec-validate.md` 단일 파일 → 로드 안 됨. `/brainstorm:spec`·`/spec:refine` 이 호출 | `.claude/skills/` |
| D3 | 시드 개발 README | 없는 `settings.json.example`·`/spec:create`·`/spec:migrate`·npm 설치 안내 | `.claude/README.md` |
| D4 | 생성 팩토리 gate 강제 | deny·PreToolUse hook 없음. 지시문뿐("기계적으로 막아 주는 장치는 많지 않습니다") | `templates/factory/.claude/settings.json.j2`, `rules/work-discipline.md` |
| D5 | 테스트 약화 감지 | engineer 정의의 "금지" 문구뿐. red-check는 새 테스트의 구별력만 확인 | `_macros/agent.j2`, `lib/factory_bootstrap/red_check.py` |
| D6 | 판정자 회귀 | `tests/judge/run_regression.py` 존재(시드 CI 수동 실행). 팩토리 안에서 모델 교체와 연결 안 됨 | `templates/factory/bin/factory-sync` |
| D7 | 예산·병렬 상한 | 없음(`execution.parallel_max: null`, README "예산 상한이 없습니다") | `compose.py:405`, `README.md` 7절 |
| D8 | 반복 실패 처리 | 같은 실패 2회 L3, 3회 사람. worktree 재시작·원인 기록 단계 없음 | `rules/verification.md.j2` |

## 4. 단계별 계획

### Phase 0 — 시드 개발 설정 정리 (즉시, 약 30분)

| Task | 변경 | 완료 조건 |
|---|---|---|
| 0.1 | deny 규칙을 `Read(./.env)`, `Read(./.env.*)`, `Read(./**/*.key)`, `Read(./**/*.pem)`, `Read(./secrets/**)`, `Read(./credentials/**)` 형식으로 변경. `.git/**` 는 `Edit(./.git/**)` 로 | Claude Code에서 `.env` 읽기 시 거부됨 |
| 0.2 | `skills/spec-create.md` → `skills/spec-create/SKILL.md`, `spec-validate` 동일 | 세션 skill 목록에 두 skill 노출, `/brainstorm:spec` 이 skill 호출 성공 |
| 0.3 | `.claude/README.md` 에서 존재하지 않는 항목 제거, 실제 구성(명령 9개·skill 2개)으로 갱신 | README의 모든 명령·파일이 실제 존재 |
| 0.4 | Windows 경로 대응: `Bash(.venv/Scripts/*:*)`, `Bash(python:*)` 추가 | Windows에서 pytest 실행 시 권한 확인 없음 |

### Phase 1 — 지시문을 장치로 (P1)

#### 1.1 테스트 약화 가드 (L0')

- **무엇:** `bin/evidence check` 에 결정적 검사 추가. worktree diff에서 아래를 감지하면 dark 통과 불가(L2로 올림)
  - 테스트 파일 삭제 / 테스트 함수 수 감소
  - assertion 수 감소(언어별 패턴: `assert`, `expect(`, `assertThat`, `assertEquals` …)
  - `skip`·`xfail`·`@Disabled`·`.only`·`it.skip` 추가
  - snapshot 파일 대량 갱신
- **어디:** `lib/factory_bootstrap/evidence.py`(새 `test_integrity()`), `decide()` 에 사유 코드 추가, `schemas/evidence.schema.json`
- **예외:** task가 `**Check:** refactor` 이고 사유가 있으면 경고만(리뷰어 질문 3에서 확인)
- **완료 조건:** 단위 테스트(언어 3종 × 패턴) + `tests/e2e/loop_sim.sh` 에 "assertion 약화" 부정 시나리오 추가 후 차단 확인
- **근거:** Osmani *Agentic Code Review*(테스트 대량 수정은 적신호), PE·Nadella("목표 달성을 위해 실패 테스트를 지운다")

#### 1.2 🚧 gate의 기계적 강제

- **무엇:** 생성 `settings.json` 에 deny 규칙 + PreToolUse hook(`bin/gate-guard`)
  - deny: `Bash(git push:*)`, `Bash(gh pr merge:*)`, `Bash(gh pr ready:*)`, `Bash(gh issue create:*)`, `Bash(gh pr comment:*)`, `Read(./**/.env*)`, `Read(./**/*.pem)`, `Read(./**/*.key)`
  - hook: Bash 명령에서 `--force`·`-f` push, 원본 대상 레포 경로에 대한 Edit/Write(worktree 밖 수정), 도메인 gate의 트리거 패턴을 차단하고 사유를 반환
  - `bin/wt push` 는 허용 유지(고정 refspec)
- **어디:** `templates/factory/.claude/settings.json.j2`, 새 `templates/factory/bin/gate-guard`, `rules/git-workflow.md.j2`(단일 출처 문구에 "hook이 강제" 추가), `factory-check` 에 hook 존재 검사
- **완료 조건:** 생성 팩토리에서 `git push origin main` · 원본 레포 파일 Edit 시도가 거부됨을 E2E로 확인. `bin/wt push` 는 통과
- **근거:** Latent Space *harness-eng*("리뷰 지적 → 기계적 규칙"), 이 저장소의 교훈 고정 원칙(hook)

#### 1.3 판정자 eval을 모델 교체 조건으로

- **무엇:**
  - 팩토리에 `evals/judge/` 세트를 생성(시드 `tests/judge/cases` 일부 + 빈 슬롯)
  - `feedback-resolve` 에서 "사람에게 넘어간 실패·리뷰를 빠져나간 결함"을 eval 케이스로 추가하는 단계
  - `bin/factory-sync` 가 `models.wrappers.judge` 또는 reviewer 모델 변경을 감지하면 eval을 돌리고 기준선(일치율, 확신 오판 0) 미달이면 반영을 거부(`--force` 로만 우회, 런 로그 기록)
- **어디:** `templates/factory/bin/factory-sync`, 새 `templates/factory/bin/judge-eval`, `skills/feedback-resolve/SKILL.md.j2`
- **완료 조건:** fixture 팩토리에서 judge 모델을 바꾸면 eval이 실행되고, 기준 미달 fixture에서 sync가 1로 종료
- **근거:** Osmani·Anthropic(escaped incidents = 리뷰어 eval), PE·Nadella(private evals로 모델 업그레이드 결정), Latent Space(모델 교체 시 skill 재검증)

### Phase 2 — 루프를 잰다 (P2)

#### 2.1 예산·중단 조건·성과 지표

- task 계약(`03-tasks.md`)에 `**Budget:**`(토큰 또는 dispatch 횟수)와 `**Stop:**`(진전 없음 판정 — 같은 명령·같은 결과 2회) 필드
- `factory.yaml` 에 `execution.budget_per_slug`(선택), `parallel_max` 기본값 제안(결정 콘솔에서 고르게)
- 런 종료 시 결과 분류: `success · flawed · blocked · manual`
- `bin/evidence health` 에 지표 추가: **성공 변경당 토큰**, **개입 간 평균 시간**, **변경당 사람 리뷰 시간**, 결과 분류 분포
- **근거:** Osmani *Agentic Autonomy Levels*·*Human Judgment Doesn't Leave*, PE CodeRabbit 편(병렬 시 CI 용량 병목)

#### 2.2 증거 HTML 보강 (`05-evidence`, PR 본문)

- **읽지 않은 부분** 섹션: 사람·리뷰어가 보지 않은 파일·영역을 명시
- **schema·migration·공개 API diff** 를 상단 별도 섹션으로
- **trajectory 요약:** 실행 명령·실패·재시도 횟수 타임라인, UI 변경은 `app-drive` 스크린샷
- (선택) 사람이 결과를 보기 전 "여전히 실패할 수 있는 것" 예측 칸
- **근거:** Osmani *The Code Nobody Reads*·*Agentic Skill Decay*, PE 코드리뷰 편(schema 리뷰), Latent Space harness-eng(trajectory·영상 증거)

#### 2.3 리뷰 심각도와 rework 상태

- reviewer·senior-reviewer·xreview 출력에 지적별 `P0|P1|P2` — **P0만 차단**, 확신 낮은 지적은 증거 HTML에서 접음
- 리뷰 라운드 상한(`verification.max_review_rounds`, 기본 3). 초과 시 **rework**: worktree 폐기·재생성, "무엇이 없어서 실패했나(맥락·능력·구조)"를 `05-feedback.md` 에 기록 후 재시작
- **근거:** Latent Space harness-eng(Symphony rework·P0~P2), Anthropic REVIEW.md(라운드 3회 상한)

#### 2.4 walking skeleton 우선 분해

- `plan-decompose` 의 첫 task를 **end-to-end 최소 경로(tracer bullet)** 로 만들도록 지시·검증(spec-validate 항목)
- **근거:** PE Matt Pocock 편, Pragmatic Bookshelf *Process Over Magic*

#### 2.5 zone 지도 (risk_paths 일반화)

- `units[].zones`: `green`(dark 가능) · `yellow`(characterization 테스트 선행) · `red`(단계별 사람 확인, 요구 강도 S3)
- 기존 `risk_paths` 는 `red` 로 자동 이관(하위 호환)
- 분석 프롬프트가 zone 초안 제안 → 결정 콘솔에서 확정
- **근거:** Osmani *Brownfield Agentic Engineering*

### Phase 3 — 관찰 (착수하지 않음)

| 항목 | 착수 조건 | 근거 |
|---|---|---|
| 설정 감사 loop(skill·rule 가지치기, skill 없이 돌려보기) | 생성 팩토리를 1개 이상 1개월 운영 | Osmani *Audit Your Agent Files*, Latent Space "skills hell" |
| 결정 기록(ADR) spec 세트 편입 | 01~02로 대체 안 되는 사례 누적 | Osmani *Intent Debt* |
| S5 oracle(증명·SMT), 결정적 시뮬레이션 | 동시성·결제 핵심 모듈이 있는 대상 레포 | Latent Space *formal-verification*, PE Antithesis 편 |
| strike 기반 자율성 회수, PR 묶음(릴리스) 리뷰 | Phase 2.1 지표 3개월 축적 | PE CodeRabbit 편 |

## 5. 순서와 의존

```
Phase 0 ──▶ (spec 워크플로 복구)
             │
             ├─▶ 1.1 테스트 약화 가드 ─┐
             ├─▶ 1.2 gate 강제 ────────┼─▶ Phase 2 (2.1 → 2.2 → 2.3, 2.4·2.5 독립)
             └─▶ 1.3 판정자 eval ──────┘
```

- Phase 0은 Phase 1 spec 작성의 전제(D2 때문에 `/brainstorm:spec` 이 깨져 있음)
- 1.1·1.2·1.3은 서로 독립 → spec 하나에 묶되 task는 병렬 가능
- 2.2는 2.1의 지표·결과 분류를 화면에 쓰므로 뒤에
- 2.3의 rework는 1.1의 차단 사유 코드를 재사용

## 6. 위험과 대응

| 위험 | 대응 |
|---|---|
| 1.1 오탐(정당한 테스트 정리까지 차단) | 차단이 아니라 **dark 불가 → L2 리뷰**로 올림. refactor 사유 시 경고만 |
| 1.2 hook이 정상 작업을 막아 마찰 증가 | deny는 gate 목록과 1:1로만. hook 거부 메시지에 대안 명령(`bin/wt push`) 명시 |
| 1.3 eval 세트가 작아 기준선 신뢰도 낮음 | 시드 회귀 케이스로 시작, 확신 오판 0을 1차 기준으로 |
| Windows/macOS/Linux hook 스크립트 차이 | `bin/*` 와 같은 Python 진입점으로 작성, CI matrix(ubuntu·macOS)에서 검증 |
| 생성물 복잡도 증가 → CLAUDE.md 비대 | 새 규칙은 rule 파일·트리거로만 연결. CLAUDE.md 줄 수 증가 0~2줄 목표 |

## 7. 검증 전략

- 기존: `pytest -q`, `tests/e2e/bootstrap_e2e.sh`, `tests/e2e/loop_sim.sh`
- 추가: loop-sim 부정 시나리오 — (a) assertion 약화 (b) 테스트 삭제 (c) 원본 레포 직접 수정 (d) `git push` 직접 실행 (e) judge 모델 교체 + eval 미달
- 모든 Phase의 완료 조건은 위 시나리오가 **차단 또는 escalate를 기록**하는 것으로 판정

## 8. 조사 출처

조사는 2026-12-01에 서브에이전트가 수행. PE는 유료 본문 미열람(무료분·팟캐스트 노트), AINews 일부 항목은 미검증 커뮤니티 주장.

**Addy Osmani**
- [Solving code review at Anthropic](https://claude.dev/blog/solving-code-review-at-anthropic/) (공저, 2026-10-15)
- [The Code Nobody Reads](https://addyo.substack.com/p/the-code-nobody-reads) (09-28)
- [Brownfield Agentic Engineering](https://addyosmani.com/blog/brownfield-agentic-engineering/) (09-14)
- [Audit Your Agent Files](https://addyosmani.com/blog/audit-your-agent-files/) (08-27)
- [Human Judgment Doesn't Leave the Software](https://addyosmani.com/blog/human-judgment-doesnt-leave-the-software/) (08-21)
- [Practical Loop Engineering](https://addyosmani.com/blog/practical-loop-engineering/) (08-14)
- [Agentic Autonomy Levels](https://addyosmani.com/blog/agentic-autonomy-levels/) (07-02)
- [Agentic Code Review](https://addyosmani.com/blog/agentic-code-review/) (06-15)
- [Intent Debt](https://addyosmani.com/blog/intent-debt/) (06-05)

**The Pragmatic Engineer / Pragmatic Bookshelf**
- [How Anthropic builds software](https://newsletter.pragmaticengineer.com/p/how-anthropic-builds-software-in) (11-25)
- [Software factories and code reviews (Harjot Gill)](https://newsletter.pragmaticengineer.com/p/software-factories-and-code-reviews) (11-18)
- [Software engineering after code becomes… (Satya Nadella)](https://newsletter.pragmaticengineer.com/p/software-engineering-after-code-becomes) (11-16)
- [Software correctness (Antithesis)](https://newsletter.pragmaticengineer.com/p/software-correctness) (11-10)
- [AI Skills with Matt Pocock](https://newsletter.pragmaticengineer.com/p/ai-skills-with-matt-pocock) (09-17)
- [What is happening with code reviews?](https://newsletter.pragmaticengineer.com/p/what-is-happening-with-code-reviews) (09-08)
- [Slow down to speed up](https://newsletter.pragmaticengineer.com/p/slow-down-to-speed-up) (06-23)
- [Process Over Magic: Beyond Vibe Coding](https://pragprog.com/titles/ubaidev/process-over-magic-beyond-vibe-coding/) (Pragmatic Bookshelf, 2026-06)

**Latent Space**
- [Harness Engineering](https://latent.space/p/harness-eng/) (2026-04, 기초)
- [AI Engineer World's Fair 2026 trends](https://latent.space/p/aiewf26trends/) (07-14)
- [Formal verification](https://latent.space/p/formal-verification/) (11-20)
- [AINews: Building AIE Code](https://latent.space/p/ainews-building-aie-code-the-top-coding-agent-conference/) (10-30)
- [AINews: Is harness engineering real?](https://latent.space/p/ainews-is-harness-engineering-real/) (03-04)

## 9. 구현 기록 (2026-12-01)

브랜치 `feat/harness-hardening-phase0-2`. 테스트는 WSL Ubuntu(Linux)에서 전체 실행 — 기준선 434 passed → **519 passed, 실패 0** (E2E bootstrap·loop-sim 포함). Windows 네이티브에서는 변경 전부터 62건이 실패합니다(인코딩·symlink·fcntl — CI 대상 아님).

| 항목 | 커밋 | 구현 |
|---|---|---|
| Phase 0 | `be1e3ff` | deny 도구 접두, skill 디렉토리화(로드 확인), README 실제 구성, Windows 경로 allow |
| 1.1 | `58b1afd` | `lib/factory_bootstrap/test_integrity.py` — green 시도마다 기록, weakened면 L0' escalate(`L2_REQUIRED: test-integrity`). loop-sim 부정 4 |
| 1.2 | `7a934a7` | `bin/gate-guard`(PreToolUse) + deny, `gates[].block` 정규식, `gate_block` 런 로그, factory-check 경고 |
| 1.3 | `ad6fc8b` | `evals/judge`(시드 회귀와 단일 출처), 지문 baseline, `bin/judge-eval`, 미검증이면 `bin/judge` escalate 강제, `bin/factory-sync` 게이트 |
| 2.1·2.4 | `2dbe882` | `**Budget:**`·`attempt_budget`, `diff_sha` 기반 NO_PROGRESS, `bin/evidence outcome`, health 런 지표, walking skeleton 분해 규칙 |
| 2.2 | `9bf59ec` | 05-evidence: 예측 칸·직접 볼 곳·테스트 약화·읽지 않은 변경·진행 궤적, PR 요약 |
| 2.3 | `3649382` | P0~P2(P0만 차단), `max_review_rounds` → `REWORK_REQUIRED`, `bin/evidence rework` |
| 2.5 | `5386e9b` | `units[].zones`(red=risk_paths), yellow는 characterization 기록 필수, 분석 `yellow_paths` |

**계획과 달라진 점**

- 1.2: "원본 레포 경로 대상 hook"은 Edit/Write 경로 검사로 구현했습니다. Bash로 원본 레포에 쓰는 것(`echo > …`)은 막지 않습니다 — 명령 해석으로는 신뢰할 수 없어 `rm -r` 만 막습니다
- 1.3: 판정자(L1)만 eval로 게이트합니다. **reviewer·senior-reviewer 모델 변경은 경고만** 합니다 — 리뷰어 eval 세트는 아직 없습니다
- 1.3: eval 게이트는 `bin/factory-sync` 실행 시점이 아니라 **`bin/judge` 실행 시점에도** 걸립니다(`bin/judge` 는 factory.yaml을 직접 읽기 때문에 sync를 건너뛰어도 우회되지 않게)
- 2.1: **`parallel_max` 를 결정 콘솔에서 고르는 카드는 구현하지 않았습니다**(콘솔 UI 작업 필요 — 후속). 토큰 단위 예산은 측정 수단이 없어 fast 시도 횟수로 대신했습니다. "변경당 사람 리뷰 시간"은 측정하지 않습니다
- 2.3: rework는 `bin/wt` 가 아니라 `bin/evidence rework` 입니다(증거 보관과 worktree 되돌리기를 한 번에)
- 2.5: 분석이 yellow 초안을 제안하고 분석 리포트에 보이지만, **결정 콘솔에 zone 카드는 없습니다** — `factory.yaml` 에서 고칩니다
- 기존 정책 #15(지시문 위주, hooks·deny 기본 없음)는 1.2로 대체했고 관련 템플릿 테스트를 새 정책으로 바꿨습니다
