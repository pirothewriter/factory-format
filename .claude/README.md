# .claude/ — 시드 개발용 설정

> 이 디렉토리는 **factory-format 시드 저장소를 개발할 때 쓰는 설정**입니다. `bootstrap.sh` 로 생성되는 팩토리에는 복사되지 않습니다. 생성물 템플릿은 `templates/factory/` 에 있습니다.

명령과 skill은 [claudeflow](https://github.com/kennyjpowers/claude-flow)(MIT)에서 가져와 이 저장소에 맞게 고쳤습니다. npm 패키지를 설치할 필요는 없습니다. 파일이 저장소에 포함되어 있습니다.

## 구성

| 경로 | 내용 |
|---|---|
| `settings.json` | 권한 allow/deny (팀 공유). 개인 설정은 `settings.local.json`(gitignore) |
| `commands/brainstorm/` | `start` · `clarify` · `spec` |
| `commands/spec/` | `decompose` · `execute` · `refine` · `doc-update` |
| `commands/feedback/` | `add` · `resolve` |
| `skills/spec-create/` | spec 문서 작성 (`/brainstorm:spec` 이 사용) |
| `skills/spec-validate/` | spec 완결성 검증 (`/brainstorm:spec`·`/spec:refine` 이 사용) |

## 흐름

산출물은 `doc/specs/<slug>/` 에 쌓입니다(slug = `<YYYYMMDD>-<한글 요약>`).

1. `/brainstorm:start <요청>` → `01-brainstorm.md`
2. `/brainstorm:clarify <01-brainstorm.md>` — 열린 질문을 하나씩 결정
3. `/brainstorm:spec <01-brainstorm.md>` → `02-specification.md` (spec-create로 작성, spec-validate로 검증 반복)
4. `/spec:refine <02-specification.md>` — 검증 지적 해결
5. `/spec:decompose <02-specification.md>` → `03-tasks.md` (증분 모드 지원)
6. `/spec:execute <02-specification.md>` → `04-implementation.md` (중단 후 재개 지원)
7. `/feedback:add` · `/feedback:resolve` → `05-feedback.md`
8. `/spec:doc-update <02-specification.md>` — 문서 갱신 필요 부분 점검

사람용 HTML은 `doc/tools/build_html.py` 로 만듭니다(`all <spec-dir>` 로 디렉토리 전체).

## 권한 메모

- deny는 도구 접두를 붙인 형식(`Read(./.env)`)이어야 동작합니다
- Windows에서는 venv 경로가 `.venv/Scripts/` 이고 `python3` 대신 `python`/`py` 를 씁니다. 둘 다 allow에 있습니다
