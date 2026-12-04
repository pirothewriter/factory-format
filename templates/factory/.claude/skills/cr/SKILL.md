---
name: cr
description: "팩토리가 만든 draft PR을 merge 전에 사람이 리뷰할 때 사용. 의도(intake·spec·PR 본문·이슈·MCP)와 증거(05-evidence·판정 기록)를 모아 변경의 의도·동작·구조·설계를 설명하고, 확인을 거친 지적만 위치·근거·심각도·영향과 함께 doc/specs/<slug>/06-cr.md 에 남긴다. 사람이 고른 지적은 05-feedback.md로 넘기고, 사람의 선택을 기록해 '지적하지 않을 것' 규칙을 제안한다. GitHub에는 아무것도 쓰지 않는다. \"코드 리뷰\", \"cr\", \"PR 봐줘\", \"merge해도 돼?\" 에 트리거."
argument-hint: "<slug | PR URL | PR 번호>"
allowed-tools: Read, Write, Edit, Grep, Glob, AskUserQuestion, Task, Agent, Bash(ls:*), Bash(date:*), Bash(git diff:*), Bash(git log:*), Bash(git show:*), Bash(git status:*), Bash(gh pr view:*), Bash(gh pr diff:*), Bash(gh auth status:*), Bash(bin/wt:*), Bash(bin/evidence:*), Bash(bin/console:*), Bash(bin/run-log:*), mcp__*
---

# cr — merge 전 사람 리뷰 보조

**입력:** $ARGUMENTS

V4 출하 판단을 돕는다. 에이전트는 사람이 diff를 읽으며 추론하던 것(의도·동작·구조·설계, 그리고 확인된 문제)을 정리해 주고, **무엇이 중요한지는 사람이 판단한다.** 자동 리뷰(L2/L3)를 다시 돌리는 것이 아니라, 그 결과와 증거를 포함해 사람이 merge를 결정할 그림을 만든다.

**핵심 제약:**
- **읽기 전용.** 대상 레포·worktree의 코드를 고치지 않는다. 쓰는 파일은 `doc/specs/<slug>/06-cr.md`(+ HTML), `05-feedback.md`, 사람이 승인한 경우의 `doc/rubrics/cr-not-to-flag.md` 뿐이다
- **GitHub에 쓰지 않는다.** `gh pr review|comment|edit|ready|merge` 는 🚧 gate다(`.claude/rules/git-workflow.md`). 보고서는 로컬에만 남긴다
- **정확도가 양보다 중요하다.** 오탐·과장된 지적은 사람의 시간을 뺏는다. 확인하지 못한 지적은 보고하지 않거나 "추측"을 붙여 P1 이하로 둔다(`doc/rubrics/review.md`)
- 심각도·판정 용어의 단일 출처는 `doc/rubrics/review.md`(P0~P2, `mergeable`·`fix-then-merge`·`rework`)다

## 0. 대상 확인

1. `$ARGUMENTS` 를 해석한다
   - slug(`doc/specs/<slug>/` 가 있음) → `bin/wt list` 로 unit·브랜치를 찾고, `04-implementation.md` 에 기록된 PR URL을 읽는다
   - PR URL·번호 → `gh pr view <PR> --json number,title,body,headRefName,baseRefName,url,isDraft,commits,closingIssuesReferences` 로 읽는다. `headRefName` 이 `factory/<slug>` 가 아니면 **멈춘다**: "이 skill은 팩토리가 만든 PR만 리뷰합니다"
   - 비었으면 `bin/wt list` 에서 PR이 기록된 slug 목록을 보여주고 고르게 한다
2. `bin/run-log loop_start '{"loop":"cr","slug":"<slug>"}'`
3. 같은 slug의 `06-cr.md` 가 이미 있으면 이전 리뷰의 HEAD와 지금 HEAD를 비교해, 그 뒤 바뀐 커밋만 볼지 전체를 다시 볼지 사용자에게 묻는다

## 1. 의도 모으기

변경이 **무엇을 하려는지**를 코드보다 먼저 정한다. 읽는 순서:

1. `doc/specs/<slug>/00-intake.md`, `02-specification.md`(목표·Acceptance Criteria·범위 밖), `01-decisions.*`(사람이 고른 결정)
2. PR 본문·커밋 메시지·연결된 이슈(`gh pr view` 결과, `gh issue view` 는 읽기만)
3. MCP로 연결된 도구(Jira·Notion·Slack 등)가 있으면, spec·PR·이슈에서 찾은 티켓 키·문서 링크로 **조회만** 한다. 없으면 건너뛰고 보고서에 "외부 맥락 없음"이라고 적는다

출처끼리 어긋나면(예: PR 본문과 spec이 다름) 어느 쪽이 다른 문서들과 맞는지를 적는다. **PR의 목표 자체를 되돌리는 수정은 제안하지 않는다.**

## 2. 증거와 자동 리뷰 결과 읽기

1. `doc/specs/<slug>/05-evidence.md` 와 `bin/evidence render <slug> --pr-body` — task별 check·강도·red-check·판정 단계, gate, flaky
2. `logs/runs/*.jsonl` 에서 이 slug의 `verify`·`judge`·`escalation` 기록 — L2/L3가 이미 지적하고 고친 것, 보류한 P1
3. `doc/quarantine.md` 의 이 unit 항목, `03-tasks.md` 의 `**Verify Failures:**`

이미 L2/L3가 지적해 고쳐진 내용은 다시 지적하지 않는다. 보류된 P1은 "남은 지적"으로 이어받아 사람이 판단하게 한다.

## 3. 변경 분석

worktree마다 `cd "$(bin/wt path <unit> <slug>)" && git diff <base>...HEAD` 로 diff를 본다(worktree가 없으면 `gh pr diff <PR>`). 다음을 본다:

- **의도와의 차이** — spec에 없는 변경, spec에 있는데 빠진 것, 범위 밖 파일
- **동작 방식** — 요청이 어떤 흐름으로 처리되는지
- **구조** — 새 테이블·제약·모듈, unit 간 계약 변경(소비처를 grep해 영향 범위 확인)
- **설계와 기존 코드와의 맞음** — `doc/standards/code.md`, `doc/architecture.md`
- **테스트가 중요한 것을 검사하는가** — 증거의 강도·red-check와 대조
- **숨은 회귀** — 바뀐 공용 코드의 다른 사용처, 경쟁 상태, 트랜잭션 경계
- 보안·성능·사용자 경험, 그리고 버그 — 항목은 `doc/rubrics/review.md` 를 따른다

`doc/rubrics/review.md` 의 "지적 원칙"을 따른다(L2/L3 리뷰어와 같은 원칙). `doc/rubrics/cr-not-to-flag.md` 에 있는 항목은 P0이 아니면 **지적하지 않는다.**

## 4. 지적 확인

후보 지적마다 보고하기 전에 확인한다.

- diff 밖까지 본다: worktree의 실제 코드(`파일:라인`), 호출처·사용처 grep, 관련 테스트
- 후보가 많거나 여러 unit에 걸치면 roster의 `explorer` 에게 확인을 맡긴다. 프롬프트는 `doc/dispatch-contract.md` §조사를 넘길 때를 따르고, 지적 내용이 아니라 **확인할 질문**을 준다(예: "`X` 를 호출하는 곳 중 null을 넘기는 곳이 있는가"). 기록: `bin/run-log dispatch '{"loop":"cr","slug":"<slug>","role":"explorer"}'`
- 확인되지 않은 후보는 버리거나 "추측"을 붙인다(P1 이하)
- 사람의 주의를 쓸 가치가 없는 것은 뺀다(P2는 꼭 남길 것만)

심각도는 **예상 영향**으로 정한다: 🔴 P0(merge를 막음) · 🟡 P1(판단 필요) · ⚪ P2(크게 중요하지 않을 수 있음).

## 5. 보고서 작성

`doc/specs/<slug>/06-cr.md` 를 쓴다(있으면 맨 위에 새 회차를 추가). 형식:

```markdown
# CR: {PR 제목}

**PR:** {URL} · **HEAD:** {sha 앞 7자리} · **리뷰:** {YYYY-MM-DD HH:MM} · **회차:** {N}

## 의도
{무엇을 하려는 변경인지. 출처(spec·PR·이슈·외부 문서)와 출처 간 차이}

## 동작 방식
{흐름을 산문으로}

## 구조
{새 테이블·제약·모듈·unit 간 계약 변경. 없으면 "없음"}

## 설계
{핵심 모델·클래스 변경을 짧은 스케치와 주석으로}

**설계 판단:** {한 줄}

## 증거 요약
{05-evidence 기준 강도·gate·flaky, L2/L3에서 고친 것, 이어받은 P1}

## 지적

### 1. 🔴 P0 — {한 줄 문제}
- **위치:** `{unit}:{파일}:{라인}`
- **근거:** {확인한 내용. 필요하면 주석 단 코드 조각}
- **두면 생기는 일:** {영향}
- **확인 방법:** {실제로 확인한 것 — grep·테스트·코드 경로}

### 2. 🟡 P1 — {…} *(판단 필요)*
…

## 출하 판단(제안)
{`mergeable` · `fix-then-merge` · `rework` 중 하나와 이유. 결정은 사람이 한다}

## 사람의 선택
{6단계에서 채운다}
```

HTML을 만든다: `bin/console --mode doc --body doc/specs/<slug>/06-cr.md --out doc/specs/<slug>/06-cr.html --title "CR: <slug>"`

사용자에게 요약(의도 한 줄, 설계 판단, 지적 개수·심각도별, 출하 판단 제안)과 보고서 경로를 보여준다.

## 6. 사람의 선택

사용자가 지적마다 고르게 한다. 지적이 4개 이하면 AskUserQuestion(지적마다 질문 1개)으로, 더 많으면 채팅으로 `1 채택, 2 기각: <사유>, 3 보류` 형식으로 받는다. 선택지:

- **채택** — 고친다 → 7단계에서 `05-feedback.md` 로 넘긴다
- **기각** — 중요하지 않거나 틀렸다. **사유를 받는다**(예: "팀 관례", "운영 데이터상 문제없음", "관계없음")
- **보류** — 타당하지만 이번 PR에서 다루지 않는다

그리고 **"에이전트가 놓친 지적이 있나요?"** 를 묻는다. 사람이 추가한 지적도 같은 형식으로 보고서에 남긴다.

후속 질문이 오면 답하고, 필요하면 해당 코드를 더 탐색한다. 결과를 보고서 "사람의 선택" 절에 표로 기록한다:

```markdown
| # | 심각도 | 분류 | 선택 | 사유 |
|---|---|---|---|---|
| 1 | P0 | 데이터/트랜잭션 경계 | 채택 | |
| 2 | P1 | 관례/마이그레이션 분리 | 기각 | 팀 관례 — 같은 PR에 둠 |
| + | P1 | 계약/응답 필드 누락 | 사람 추가 | |
```

**분류**는 `<루브릭 절>/<짧은 패턴>` 으로 쓴다(`doc/rubrics/review.md` 의 절 이름 사용). 8단계가 이 열로 반복을 센다. 같은 패턴은 이전 보고서와 같은 문구를 쓴다.

선택을 기록한다: `bin/run-log note '{"loop":"cr","slug":"<slug>","adopted":<n>,"dismissed":<n>,"deferred":<n>,"added":<n>}'`

## 7. 채택한 지적 넘기기

채택(사람 추가 포함)한 지적마다 `doc/specs/<slug>/05-feedback.md` 의 "## Pending" 끝에 FB 항목을 추가한다. 파일이 없으면 `/feedback` skill의 Step 3 구조로 만든다. ID는 Pending·Resolved 전체의 가장 큰 번호 + 1이다.

```markdown
### FB-{N}: {지적 한 줄}
**Added:** {YYYY-MM-DD HH:MM}
**Status:** 즉시 수정
**Source:** /cr {회차} #{지적 번호}

{위치·근거·두면 생기는 일 — 보고서 내용 그대로}
```

요구사항이 바뀌는 지적(spec에 없던 요구)이면 `**Status:** spec 반영` 으로 쓴다. 판단이 서지 않으면 사용자에게 묻는다. `bin/console --mode doc` 으로 `05-feedback.html` 을 다시 만든다.

다음 단계로 `/feedback-resolve` 를 안내한다. 고친 뒤 PR은 같은 브랜치에 커밋이 쌓이므로, 다시 `/cr <slug>` 를 돌리면 바뀐 커밋만 볼 수 있다.

## 8. 규칙 제안(자기 개선)

`doc/specs/*/06-cr.md` 의 "사람의 선택" 표를 모두 읽어 **분류**별로 센다.

- **같은 분류가 3회 이상 기각**되었고 `doc/rubrics/cr-not-to-flag.md` 에 없으면 → 그 목록에 추가하자고 제안한다
- **같은 분류를 사람이 3회 이상 추가**했으면 → `doc/rubrics/review.md` 의 프로젝트 고유 절에 항목을 추가하자고 제안한다(이 경우 L2/L3도 같이 본다)
- **같은 분류가 3회 이상 채택**되었고 매번 같은 원인이면 → `feedback-resolve` 의 교훈 고정(테스트 > rule > hook)을 제안한다

제안마다 AskUserQuestion으로 승인·거절을 받는다. **승인한 것만** 해당 파일에 추가하고, `cr-not-to-flag.md` 에는 근거 보고서(slug·회차)를 함께 적는다. 거절한 제안은 `cr-not-to-flag.md` 의 "거절한 제안" 표에 남겨 다시 제안하지 않는다. 제안할 것이 없으면 이 단계는 조용히 넘어간다.

마무리: `bin/run-log loop_end '{"loop":"cr","slug":"<slug>","verdict":"<제안한 출하 판단>"}'`

## 하지 않는 것

- 코드 수정, 커밋, push — 수정은 `/feedback-resolve` 가 한다
- GitHub에 리뷰·코멘트 제출, ready 전환, merge — 🚧 gate, 사람이 직접 한다
- 확인하지 않은 지적을 P0으로 보고하기
- 사람의 승인 없이 `cr-not-to-flag.md`·`review.md` 바꾸기
