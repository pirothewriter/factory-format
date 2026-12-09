# 성과 피드백 · 자기 개선 하네스 계획

> **상태:** 대체됨 (2026-12-09) — [`20261209-실사용-데이터-기반-팩토리-개편`](../20261209-실사용-데이터-기반-팩토리-개편/00-plan.md)으로 대체되었습니다. Phase 0~1은 그 계획의 Phase 0(사후 집계 도구)으로 축소해 흡수했고, Phase 2~3은 보류했습니다(그 계획 7절) · **대상:** factory-format 시드(`templates/factory/`, `lib/factory_bootstrap/`)
> **출발점:** swyx, [*AI Systems Engineering*](https://latent.space/p/aisys) (Latent Space, 2026-12-06)

## 1. 요약

기사는 Donella Meadows의 "시스템 개입 지점" 순위로 에이전트 시스템을 봅니다. 추론 강도·skill·하네스 미세 조정은 **파라미터(12위)** 라서 ROI가 낮습니다. 레버리지가 큰 지점은 **피드백 루프(7·8위)**, **정보 흐름(6위: 누가 무엇을 보는가)**, **스스로 구조를 바꾸는 힘(4위)**, **목표(3위)** 입니다. 비유로 든 사례는 하나입니다. 전기 계량기를 지하실에서 현관으로 옮기기만 했는데 사용량이 30% 줄었습니다.

현재 팩토리와 비교합니다.

- **이미 있는 것:** 측정은 충분합니다. `bin/evidence health` 가 fast 시간, red-check 실패율, 재dispatch, 런 결과(success·flawed·blocked·manual), 사람 개입 간격을 집계합니다. `feedback-resolve` 는 교훈을 테스트 > rule > hook 순서로 고정합니다
- **빈칸 1 — 계량기가 지하실에 있습니다:** 지표는 사람이 `health` 를 실행하거나 nightly가 돌 때만 보입니다. **일하는 에이전트는 자기 성과를 보지 못합니다**
- **빈칸 2 — 토큰이 보이지 않습니다:** 지난 계획(20261201) 구현 기록에 "토큰 단위 예산은 측정 수단이 없어 fast 시도 횟수로 대신했습니다"라고 남아 있습니다. `SubagentStop` 로그는 남지만 토큰을 합산하지 않습니다
- **빈칸 3 — 목표가 없습니다:** 경고 임계값(`HEALTH_THRESHOLDS`)은 코드 상수입니다. 팩토리가 무엇을 최적화하는지 적힌 곳이 없습니다
- **빈칸 4 — 하네스는 사람만 고칩니다:** 교훈 고정은 개별 실패 단위로 작동합니다. "어떤 구조가 병목인가 → 하네스를 바꿔 본다 → 효과를 잰다 → 유지하거나 되돌린다" 같은 실험 루프는 없습니다

## 2. 목표 / 비목표

**목표**

- G1. 에이전트와 사람이 **결정하는 시점에** 자기 성과와 토큰 효율을 봅니다(계량기를 현관으로)
- G2. 토큰을 dispatch·역할·런 단위로 **측정**합니다
- G3. 팩토리의 **목표를 데이터로** 선언하고, 매번 **묶인 제약(binding constraint) 하나**를 지목합니다
- G4. 에이전트가 하네스 변경을 **실험으로** 제안하고, 효과를 재서 유지·되돌림을 판단합니다. merge는 사람이 합니다

**비목표**

- 추론 강도·모델의 자동 튜닝 — 기사가 ROI가 낮다고 본 바로 그 영역입니다. 실험 대상에서 파라미터는 후순위로 둡니다(4.3)
- 하네스 변경의 자동 merge, 목표의 자동 변경 — 항상 lit입니다
- 외부 대시보드·텔레메트리 전송 — 로그는 로컬 `logs/` 에만 둡니다
- 이미 생성된 팩토리로 전파 — 시드 정책상 전파하지 않습니다

## 3. 설계 원칙

1. **결정 지점에 둡니다.** 지표는 별도 화면이 아니라 세션 시작·dispatch brief·런 요약처럼 에이전트가 이미 읽는 곳에 들어갑니다
2. **짧게 둡니다.** 주입하는 스코어카드는 10줄 이하입니다. 컨텍스트를 지표로 채우면 그 자체가 비용입니다
3. **지표는 짝을 지어 봅니다(Goodhart 방지).** 효율 지표(토큰·시도)는 품질 지표(flawed율·사람 개입)와 함께 봅니다. 품질이 나빠지면 효율 개선은 무효입니다
4. **검증 장치는 실험 대상이 아닙니다.** 지표를 좋게 만들려고 검증을 약화하는 경로는 기계적으로 막습니다(4.3 보호 경로)

## 4. 단계별 계획

### Phase 0 — 측정 수단 확인 (약 1시간)

| Task | 변경 | 완료 조건 |
|---|---|---|
| 0.1 | `SubagentStop`·`SessionEnd` hook 입력에 transcript 경로(`agent_transcript_path`·`transcript_path`)가 오는지, 그 jsonl의 assistant 메시지에 `message.usage`·`model` 이 있는지 현재 Claude Code에서 실측합니다 | 실측 결과를 이 문서 9절에 기록합니다. 없으면 Phase 1.1을 "headless `--output-format json` 의 usage만"으로 축소합니다 |
| 0.2 | `SessionStart` hook의 stdout이 컨텍스트에 들어가는지, 길이 제한이 있는지 확인합니다 | 9절에 기록합니다 |

### Phase 1 — 계량기를 현관으로 (Meadows 6·8위)

#### 1.1 토큰 측정

- **무엇:** `bin/run-log subagent_stop -` 가 hook 입력의 transcript를 읽어 `usage` 를 합산해 기록합니다. 기록 필드는 `agent_type`, `model`, `input`·`output`·`cache_read`·`cache_write` 토큰, `turns` 입니다. 리드 세션은 `SessionEnd` 로 같은 형식(`event: session_end`)을 남깁니다
- **연결:** dispatch 이벤트와는 `slug`·`task` 가 아니라 시간 창과 `agent_type`(=role)으로 잇습니다. hook은 slug를 모르기 때문입니다. 잇지 못한 토큰은 `unattributed` 로 집계합니다
- **어디:** `templates/factory/bin/run-log`(`EVENTS` 에 `session_end`), `settings.json.j2`(`SessionEnd` hook, `logging.hooks` 가 켜졌을 때만)
- **완료 조건:** 픽스처 transcript로 합산 단위 테스트. hook이 실패해도 종료 코드 0(로그 실패가 세션을 막지 않음)

#### 1.2 효율 지표

- **무엇:** `health` 에 다음을 추가합니다
  - 성공 변경당 토큰(`tokens_per_success`), flawed·blocked 런에 쓴 토큰 비율(`wasted_token_ratio`)
  - 역할별 토큰·dispatch당 토큰(role × model)
  - 최근 창과 이전 창 비교(추세 화살표 ↑↓)
- **어디:** `lib/factory_bootstrap/evidence.py`(`run_metrics`·`health_md`)
- **완료 조건:** 픽스처 런 로그로 단위 테스트. 토큰 데이터가 없으면 `-` 로 표시하고 경고하지 않습니다

#### 1.3 스코어카드와 주입

- **무엇:** `bin/evidence scorecard [--role R] [--unit U]` — 10줄 이하 요약입니다. 목표 대비 현재값, 추세, 묶인 제약 1개, 최근 교훈 1개를 담습니다
- **주입 지점 3곳:**
  1. **세션 시작:** `SessionStart` hook이 팩토리 전체 스코어카드를 출력합니다 → 리드가 계획을 세울 때 봅니다
  2. **dispatch brief:** `doc/dispatch-contract.md` 에 "`bin/evidence scorecard --role <role> --unit <unit>` 결과를 brief 끝에 붙인다"를 추가합니다 → engineer가 "이 unit에서 내 성공 변경당 fast 시도 3.1회, red-check 실패율 30%"를 보고 시작합니다
  3. **결과 보고:** engineer 결과 보고 형식에 "이번 task: fast 시도 N회 · 막힌 지점 한 줄"을 넣습니다(자기 기록 → 다음 스코어카드의 재료)
- **사람 쪽:** 런 요약(`loops.md` 런 요약 절)에 토큰과 스코어카드를 포함합니다
- **어디:** `lib/factory_bootstrap/evidence.py`, `templates/factory/bin/evidence`, `settings.json.j2`, `doc/dispatch-contract.md`, `_macros/agent.j2`(보고 형식), `rules/loops.md.j2`, `skills/status/SKILL.md`
- **완료 조건:** 스코어카드 출력 10줄 이하 단위 테스트. `loop_sim.sh` 에서 dispatch brief에 스코어카드가 들어가는지 확인합니다

### Phase 2 — 목표와 묶인 제약 (Meadows 3위, Theory of Constraints)

#### 2.1 목표 선언

- **무엇:** `factory.yaml` 에 `goals:` 를 추가합니다. 각 항목은 지표, 방향(`max`·`min`), 목표값, 짝 지표입니다

  ```yaml
  goals:
    - metric: success_ratio        # 런 결과 중 success
      target: ">= 0.8"
    - metric: tokens_per_success
      target: "<= 2000000"
      guard: flawed_ratio          # 짝 지표가 나빠지면 이 목표 달성은 무효
    - metric: human_ratio
      target: "<= 0.2"
  ```

- 기존 `HEALTH_THRESHOLDS` 는 `goals` 가 없을 때의 기본값으로 남깁니다
- **어디:** `schemas/factory.schema.json`, `compose.py`(기본 goals), 결정 콘솔 카드(기본값 표시만, 고르지 않으면 추천안)
- **완료 조건:** 스키마 검증 테스트, 5개 픽스처 렌더 통과

#### 2.2 묶인 제약 지목

- **무엇:** `health` 가 목표를 벗어난 지표 중 **하나**를 골라 기사의 4가지 경계로 분류합니다

  | 경계 | 신호(기존 지표) | 먼저 볼 개입 |
  |---|---|---|
  | context | red-check 실패율·n/a 비율 높음, 같은 실패 반복, 교훈 재발 | 정보 흐름: brief·rule·feature map |
  | efficiency | 성공 변경당 토큰·시도 높음, fast p95 초과 | 구조: 관련 테스트만 돌리기, 분해 크기 |
  | intelligence | L3·사람까지 간 판정 비율 높음, 같은 task 재dispatch 후에도 실패 | 모델 라우팅(파라미터) — 마지막 수단 |
  | throughput | 예산 초과·대기 시간 | 병렬 상한 |

- 고르는 규칙은 결정적입니다: 목표 이탈 폭이 가장 큰 지표, 동률이면 위 표의 순서(context 우선)
- **완료 조건:** 경계별 픽스처 4개로 지목 결과 단위 테스트

### Phase 3 — 하네스를 스스로 고치는 루프 (Meadows 4위)

#### 3.1 `harness-retro` loop

- **언제:** 런 결과가 N개(기본 5) 쌓이거나 사용자가 실행할 때. 기본 **lit**입니다
- **절차:**
  1. `bin/evidence scorecard` 와 묶인 제약을 읽습니다
  2. 런 로그·`05-feedback.md`·`doc/lessons.md` 에서 그 제약의 사례 3개를 찾습니다
  3. 가설 하나와 하네스 변경 하나를 정합니다. **우선순위: 정보 흐름(brief·rule) > 구조(skill 절차·check·hook) > 파라미터(모델·effort·임계값)**. 파라미터 변경은 묶인 제약이 intelligence·throughput일 때만 허용합니다
  4. `bin/evidence experiment start --metric <m> --hypothesis "…" --window <런 수>` 로 기준선을 고정합니다
  5. `harness/<YYYYMMDD>-<요약>` 브랜치에서 변경하고 draft PR을 엽니다. merge는 사람이 합니다
- **어디:** 새 `templates/factory/.claude/skills/harness-retro/SKILL.md.j2`, `factory.yaml` `loops.harness-retro`(기본 비활성 → 결정 콘솔에서 선택)

#### 3.2 실험 기록과 판정

- **무엇:** `doc/harness/experiments.md` (+ `logs/harness/experiments.json`)에 id, 가설, 변경 커밋, 지표, 기준선, 창, 상태를 기록합니다
- `bin/evidence experiment review <id>` — 창이 차면 전후를 비교해 `keep`·`revert`·`inconclusive` 를 **제안**합니다
  - 짝 지표(guard)가 나빠졌으면 무조건 `revert` 제안
  - 런 수가 창보다 적으면 `inconclusive`(소표본에서 결론 내지 않음)
- `revert` 는 되돌림 PR을 제안만 합니다. 실험 결과는 `doc/lessons.md` 와 같은 형식으로 남겨 같은 실험을 반복하지 않게 합니다
- **완료 조건:** keep·revert·inconclusive·guard 악화 4가지 픽스처 단위 테스트

#### 3.3 목표 수정 제안

- 목표가 3개 창 연속으로 달성되었거나, 3개 창 연속으로 달성하지 못했으면 `harness-retro` 가 목표 수정을 제안합니다
- `factory.yaml goals` 변경은 PR로만 하고 PR 본문에 근거 지표를 붙입니다

#### 3.4 보호 경로 (Goodhart 방지)

- `harness/*` 브랜치에서 아래를 바꾸는 diff는 `bin/gate-guard` 가 막습니다. 바꾸려면 사람이 직접 별도 PR로 합니다
  - `bin/verify`·`bin/evidence`·`bin/gate-guard`·`bin/judge`·`bin/judge-eval`, `evals/judge/`, `prompts/judge/`
  - `.claude/rules/verification.md`, `settings.json` 의 `deny`·`hooks`
  - `factory.yaml` 의 `verification`·`judge`·`gates`·`zones`·`goals`
- **완료 조건:** `loop_sim.sh` 부정 시나리오 — 실험 브랜치에서 `verification.md` 를 수정하려 하면 거부됩니다

## 5. 순서와 의존

```
0.1·0.2 ─▶ 1.1 ─▶ 1.2 ─▶ 1.3 ─┐
                  └──▶ 2.1 ─▶ 2.2 ─▶ 3.1 ─▶ 3.2 ─▶ 3.3
                                    3.4 (3.1과 함께)
```

Phase 1만으로도 G1·G2가 성립합니다. Phase 3은 Phase 1 지표가 몇 주 쌓인 뒤 착수하는 것이 맞습니다. 기준선이 없으면 실험을 판정할 수 없기 때문입니다.

## 6. 위험과 대응

| 위험 | 대응 |
|---|---|
| hook transcript 형식이 Claude Code 버전마다 바뀜 | Phase 0 실측, 파싱 실패 시 조용히 건너뛰고 `unattributed` 로 집계 |
| 스코어카드가 컨텍스트를 잡아먹음 | 10줄 상한을 테스트로 고정 |
| 에이전트가 지표를 맞추려 검증을 약화 | 짝 지표 guard, 보호 경로 hook, 기존 test-integrity 가드 |
| 소표본으로 잘못된 keep | 창 미달은 `inconclusive`, 결정은 사람 merge |
| 실험이 쌓여 하네스가 복잡해짐 | `revert` 기본 제안 조건을 넓게(개선 없음도 revert), 실험당 변경 하나 |
| 자기 성과를 본 에이전트가 위축되어 escalate만 늘림 | `human_ratio` 를 목표 지표로 함께 봄 |

## 7. 검증 전략

- 테스트는 WSL에서 실행합니다(Windows 실행은 실제 레포에 커밋을 남김)
- 단위: 토큰 합산, 효율 지표, 스코어카드 길이, 묶인 제약 지목, 실험 판정
- 통합: 5개 픽스처 렌더 + `factory-check`
- E2E: `loop_sim.sh` 에 brief 주입 확인, 보호 경로 거부 시나리오 추가
- 기준선: 착수 전 전체 테스트 통과 수를 기록하고 실패 0을 유지합니다

## 8. 출처

- swyx, *AI Systems Engineering* — https://latent.space/p/aisys (Four Bounds, Theory of Constraints, Meadows 개입 지점)
- Donella Meadows, *Leverage Points: Places to Intervene in a System* (1999)
- Eliyahu Goldratt, *The Goal* (1984) — 5단계 집중
- 기사에서 언급한 자기 수정 하네스(Metaharness, Autoresearch 등)의 구체 메커니즘은 이 계획에서 조사하지 않았습니다

## 9. 구현 기록

(착수 전)
