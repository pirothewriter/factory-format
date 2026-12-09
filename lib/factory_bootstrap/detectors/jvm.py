"""JVM 감지: Gradle(build/settings.gradle[.kts]) · Maven(pom.xml).

- wrapper(gradlew/mvnw)가 있으면 wrapper를, 없으면 전역 gradle/mvn 을 쓴다.
- multi-project 하위 디렉토리에서 wrapper가 루트에만 있으면 루트로 이동해
  `cd <rel> && ./gradlew :<proj>:test` / `cd <rel> && ./mvnw -q -pl <module> test` 형태로 실행한다.
- lang 은 항상 "jvm", detail 은 kotlin/java.
"""
from __future__ import annotations

import os
import pathlib
import re

from . import candidate
from .runtime import jvm_boundary_tools, jvm_run

GRADLE_BUILD = ("build.gradle.kts", "build.gradle")
GRADLE_SETTINGS = ("settings.gradle.kts", "settings.gradle")
LINT_PLUGINS = (("ktlint", "ktlintCheck"), ("detekt", "detekt"), ("spotless", "spotlessCheck"))
MAX_ANCESTORS = 6
_KOTLIN_PLUGIN = re.compile(r"""kotlin\s*\(\s*["']jvm["']|org\.jetbrains\.kotlin|kotlin-gradle-plugin|id\s*\(?\s*["']kotlin""")


def _read(p: pathlib.Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def _first(path: pathlib.Path, names: tuple[str, ...]) -> pathlib.Path | None:
    for n in names:
        if (path / n).exists():
            return path / n
    return None


def _ancestors(path: pathlib.Path):
    """path 의 상위 디렉토리를 가까운 순으로 (MAX_ANCESTORS 까지, .git 경계에서 멈춤)."""
    if (path / ".git").exists():
        return
    cur = path
    for _ in range(MAX_ANCESTORS):
        parent = cur.parent
        if parent == cur:
            return
        yield parent
        if (parent / ".git").exists():
            return
        cur = parent


def _rel_up(path: pathlib.Path, root: pathlib.Path) -> str:
    return os.path.relpath(root, path)


def _detail(path: pathlib.Path, build_text: str, build_file: pathlib.Path | None) -> str:
    if (path / "src" / "main" / "kotlin").is_dir():
        return "kotlin"
    if build_file is not None and build_file.name.endswith(".kts") and _KOTLIN_PLUGIN.search(build_text):
        return "kotlin"
    return "java"


def _gradle_root(path: pathlib.Path) -> pathlib.Path | None:
    """wrapper가 없는 하위 프로젝트에서, 가장 가까운 settings.gradle 루트가 gradlew 를 가지면 그 루트."""
    for anc in _ancestors(path):
        if _first(anc, GRADLE_SETTINGS):
            return anc if (anc / "gradlew").exists() else None
    return None


PROPERTY_MARKERS = (("jqwik", "jqwik"), ("kotest-property", "kotest-property"))


def _tests_hint(text: str) -> dict:
    out: dict = {"globs": ["src/test/**"]}
    for marker, tool in PROPERTY_MARKERS:
        if marker in text:
            out["property_tool"] = tool
            break
    return out


def _gradle(path: pathlib.Path) -> dict | None:
    build = _first(path, GRADLE_BUILD)
    settings = _first(path, GRADLE_SETTINGS)
    if not (build or settings):
        return None
    texts = [_read(build) if build else ""]
    root = None
    if (path / "gradlew").exists():
        run = lambda task: f"./gradlew {task}"  # noqa: E731
    elif not settings and (root := _gradle_root(path)) is not None:
        rel = _rel_up(path, root)
        proj = ":" + ":".join(path.relative_to(root).parts)
        run = lambda task: f"cd {rel} && ./gradlew {proj}:{task}"  # noqa: E731
        root_build = _first(root, GRADLE_BUILD)
        if root_build:
            texts.append(_read(root_build))  # allprojects/subprojects 에서 lint 플러그인을 거는 경우
    else:
        run = lambda task: f"gradle {task}"  # noqa: E731
    cands = [candidate("build", run("build -x test"), "convention"),
             candidate("test", run("test"), "convention")]
    joined = "\n".join(texts)
    for marker, task in LINT_PLUGINS:
        if marker in joined:
            cands.append(candidate("lint", run(task), "convention"))
            break
    return {
        "lang": "jvm",
        "detail": _detail(path, texts[0], build),
        "pm": "gradle",
        "manifest_file": (build or settings).name,
        "scripts": {},
        "verify_candidates": cands,
        "tests": _tests_hint(joined),
        "run_candidates": jvm_run(path, joined, run, "gradle"),
        "boundary_tools": jvm_boundary_tools(joined),
    }


def _maven_root(path: pathlib.Path) -> pathlib.Path | None:
    """mvnw 가 없는 모듈에서, mvnw+pom.xml 을 가진 가장 가까운 상위 디렉토리."""
    for anc in _ancestors(path):
        if (anc / "pom.xml").exists() and (anc / "mvnw").exists():
            return anc
    return None


def _maven(path: pathlib.Path) -> dict | None:
    pom = path / "pom.xml"
    if not pom.exists():
        return None
    if (path / "mvnw").exists():
        mrun = lambda goal: f"./mvnw {goal}"  # noqa: E731
        build, test = "./mvnw -q -DskipTests package", "./mvnw test"
    elif (root := _maven_root(path)) is not None:
        rel = _rel_up(path, root)
        module = path.relative_to(root).as_posix()
        # -am: 이 모듈이 의존하는 형제 모듈도 함께 빌드한다(없으면 로컬 저장소에 없는 형제 artifact로 실패)
        mrun = lambda goal: f"cd {rel} && ./mvnw -pl {module} {goal}"  # noqa: E731
        build = f"cd {rel} && ./mvnw -q -DskipTests -pl {module} -am package"
        test = f"cd {rel} && ./mvnw -q -pl {module} -am -Dsurefire.failIfNoSpecifiedTests=false test"
    else:
        mrun = lambda goal: f"mvn {goal}"  # noqa: E731
        build, test = "mvn -q -DskipTests package", "mvn test"
    return {
        "lang": "jvm",
        "detail": _detail(path, "", None),
        "pm": "maven",
        "manifest_file": "pom.xml",
        "scripts": {},
        "verify_candidates": [candidate("build", build, "convention"), candidate("test", test, "convention")],
        "tests": _tests_hint(_read(pom)),
        "run_candidates": jvm_run(path, _read(pom), mrun, "maven"),
        "boundary_tools": jvm_boundary_tools(_read(pom)),
    }


def detect(path: pathlib.Path) -> dict | None:
    return _gradle(path) or _maven(path)


# ---- multi-project / multi-module (monorepo.py 에서 사용) ----

_INCLUDE_PAREN = re.compile(r"\binclude\s*\(([^)]*)\)", re.S)
_INCLUDE_BARE = re.compile(r"\binclude[ \t]+(?!\()((?:[^\n]*,[ \t]*\n)*[^\n]*)")
_QUOTED = re.compile(r"""["']([^"']+)["']""")
_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
_MODULE = re.compile(r"<module>\s*([^<\s]+)\s*</module>")
_MODULES_BLOCK = re.compile(r"<modules>(.*?)</modules>", re.S)


def gradle_includes(settings_text: str) -> list[str]:
    """settings.gradle(.kts) 의 include 대상 프로젝트 경로(':' 구분, 선행 ':' 제거)."""
    text = _COMMENT.sub("", settings_text)
    out: list[str] = []
    for pat in (_INCLUDE_PAREN, _INCLUDE_BARE):
        for m in pat.finditer(text):
            for name in _QUOTED.findall(m.group(1)):
                name = name.strip().lstrip(":")
                if name and name not in out:
                    out.append(name)
    return out


def maven_modules(pom_text: str) -> list[str]:
    text = re.sub(r"<!--.*?-->", "", pom_text, flags=re.S)
    out: list[str] = []
    for block in _MODULES_BLOCK.findall(text):
        for mod in _MODULE.findall(block):
            if mod not in out:
                out.append(mod)
    return out


def subprojects(root: pathlib.Path) -> tuple[str, list[tuple[str, pathlib.Path]]] | None:
    """(tool, [(name, dir)]) — 실제 존재하는 디렉토리만."""
    settings = _first(root, GRADLE_SETTINGS)
    if settings:
        found = [(n, root / n.replace(":", "/")) for n in gradle_includes(_read(settings))]
        found = [(n, p) for n, p in found if p.is_dir()]
        if found:
            return "gradle-multi", found
    pom = root / "pom.xml"
    if pom.exists():
        found = [(m, root / m) for m in maven_modules(_read(pom))]
        found = [(m, p) for m, p in found if p.is_dir()]
        if found:
            return "maven-modules", found
    return None
