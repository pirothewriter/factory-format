"""JVM 감지기: Gradle/Maven 단일·멀티 프로젝트, wrapper 접두, kotlin 판별, manifest 스키마."""
import pytest

from factory_bootstrap import scan
from factory_bootstrap.common import validate
from factory_bootstrap.detectors import detect_stacks, jvm, monorepo


def write(p, rel, content=""):
    f = p / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content)
    return f


def cmds(stack):
    return {c["kind"]: c["cmd"] for c in stack["verify_candidates"]}


@pytest.mark.parametrize("wrapper,prefix", [(True, "./gradlew"), (False, "gradle")])
def test_gradle_single_wrapper_prefix(tmp_path, wrapper, prefix):
    # 목적: gradlew 유무에 따라 명령 접두가 ./gradlew ↔ gradle 로 바뀌는지
    write(tmp_path, "build.gradle", "plugins { id 'java' }\n")
    if wrapper:
        write(tmp_path, "gradlew", "#!/bin/sh\n")
    s = jvm.detect(tmp_path)
    assert s["lang"] == "jvm" and s["pm"] == "gradle" and s["detail"] == "java"
    assert s["manifest_file"] == "build.gradle" and s["scripts"] == {}
    c = cmds(s)
    assert c == {"build": f"{prefix} build -x test", "test": f"{prefix} test"}
    assert all(v["source"] == "convention" and v["priority"] == 1 for v in s["verify_candidates"])


def test_gradle_kotlin_detail_and_ktlint(tmp_path):
    # 목적: src/main/kotlin 이 있으면 detail=kotlin, ktlint 플러그인이 있으면 lint 후보 추가
    write(tmp_path, "build.gradle.kts", 'plugins { id("org.jlleitschuh.gradle.ktlint") version "12.1.0" }\n')
    write(tmp_path, "gradlew")
    (tmp_path / "src/main/kotlin").mkdir(parents=True)
    s = jvm.detect(tmp_path)
    assert s["detail"] == "kotlin" and s["manifest_file"] == "build.gradle.kts"
    assert cmds(s)["lint"] == "./gradlew ktlintCheck"


def test_gradle_kts_kotlin_plugin_and_detekt(tmp_path):
    # 목적: src 디렉토리가 없어도 kts + kotlin 플러그인이면 kotlin, detekt 는 detekt 태스크
    write(tmp_path, "build.gradle.kts", 'plugins { kotlin("jvm") version "2.0.0"\n id("io.gitlab.arturbosch.detekt") }\n')
    s = jvm.detect(tmp_path)
    assert s["detail"] == "kotlin"
    assert cmds(s)["lint"] == "gradle detekt"


def test_gradle_kts_without_kotlin_is_java_and_no_lint(tmp_path):
    # 목적: kts 빌드라도 kotlin 플러그인이 없으면 java, lint 플러그인이 없으면 lint 후보를 만들지 않음
    write(tmp_path, "build.gradle.kts", 'plugins { java }\n')
    s = jvm.detect(tmp_path)
    assert s["detail"] == "java" and "lint" not in cmds(s)


def test_not_jvm(tmp_path):
    # 목적: Gradle/Maven 파일이 없으면 None (다른 감지기에 영향 없음)
    write(tmp_path, "package.json", "{}")
    assert jvm.detect(tmp_path) is None


def test_gradle_settings_include_forms():
    # 목적: settings.gradle(.kts) include 의 여러 표기(괄호·따옴표·멀티라인·주석)를 모두 파싱하는지
    text = """
    rootProject.name = "x"
    include("core", "api")
    include ':web', ':cli'
    include(":libs:util")
    include 'a',
            'b'
    // include 'commented'
    includeBuild("build-logic")
    """
    assert jvm.gradle_includes(text) == ["core", "api", "libs:util", "web", "cli", "a", "b"]


def _gradle_multi(root):
    write(root, "settings.gradle.kts", 'include("core", "api")\ninclude(":libs:util")\ninclude("missing")\n')
    write(root, "build.gradle.kts", 'subprojects { apply(plugin = "com.diffplug.spotless") }\n')
    write(root, "gradlew")
    write(root, "core/build.gradle.kts", "plugins { java }\n")
    write(root, "api/build.gradle.kts", "plugins { java }\n")
    write(root, "libs/util/build.gradle.kts", "plugins { java }\n")


def test_gradle_multi_project_packages_and_subproject_commands(tmp_path):
    # 목적: include 대상(존재하는 디렉토리만)을 패키지로 나열하고, 하위 명령은 루트로 이동해 :proj:task 로 실행
    _gradle_multi(tmp_path)
    m = monorepo.detect(tmp_path)
    assert m["tool"] == "gradle-multi"
    by_name = {p["name"]: p for p in m["packages"]}
    assert list(by_name) == ["core", "api", "libs:util"]
    core = by_name["core"]["stacks"][0]
    assert core["lang"] == "jvm" and core["pm"] == "gradle"
    assert cmds(core) == {"build": "cd .. && ./gradlew :core:build -x test",
                          "test": "cd .. && ./gradlew :core:test",
                          "lint": "cd .. && ./gradlew :core:spotlessCheck"}
    util = by_name["libs:util"]["stacks"][0]
    assert by_name["libs:util"]["path"] == str(tmp_path / "libs" / "util")
    assert cmds(util)["test"] == "cd ../.. && ./gradlew :libs:util:test"
    # 루트 자체는 일반 wrapper 명령
    assert cmds(jvm.detect(tmp_path))["test"] == "./gradlew test"


def test_gradle_subproject_without_root_wrapper_uses_local_gradle(tmp_path):
    # 목적: 루트에 gradlew 가 없으면 하위 디렉토리에서 그대로 gradle 을 실행
    write(tmp_path, "settings.gradle", "include 'core'\n")
    write(tmp_path, "core/build.gradle", "")
    assert cmds(jvm.detect(tmp_path / "core"))["test"] == "gradle test"


@pytest.mark.parametrize("wrapper,prefix", [(True, "./mvnw"), (False, "mvn")])
def test_maven_single_wrapper_prefix(tmp_path, wrapper, prefix):
    # 목적: mvnw 유무에 따라 ./mvnw ↔ mvn 접두, package/test 후보
    write(tmp_path, "pom.xml", "<project></project>")
    if wrapper:
        write(tmp_path, "mvnw")
    s = jvm.detect(tmp_path)
    assert s["pm"] == "maven" and s["manifest_file"] == "pom.xml" and s["detail"] == "java"
    assert cmds(s) == {"build": f"{prefix} -q -DskipTests package", "test": f"{prefix} test"}


def test_maven_multi_module(tmp_path):
    # 목적: <modules> 를 패키지로 나열(주석·없는 디렉토리 제외)하고, 모듈 명령은 루트 mvnw 에 -pl 로 위임
    write(tmp_path, "pom.xml", """<project>
      <modules>
        <module>core</module>
        <module>web</module>
        <!-- <module>old</module> -->
        <module>missing</module>
      </modules>
    </project>""")
    write(tmp_path, "mvnw")
    write(tmp_path, "core/pom.xml", "<project/>")
    write(tmp_path, "web/pom.xml", "<project/>")
    (tmp_path / "web/src/main/kotlin").mkdir(parents=True)
    m = monorepo.detect(tmp_path)
    assert m["tool"] == "maven-modules"
    assert [p["name"] for p in m["packages"]] == ["core", "web"]
    core = m["packages"][0]["stacks"][0]
    assert cmds(core) == {"build": "cd .. && ./mvnw -q -DskipTests -pl core -am package",
                          "test": "cd .. && ./mvnw -q -pl core -am -Dsurefire.failIfNoSpecifiedTests=false test"}
    assert m["packages"][1]["stacks"][0]["detail"] == "kotlin"


def test_gradle_preferred_over_maven_and_node_unaffected(tmp_path):
    # 목적: Gradle·Maven 동시 존재 시 Gradle 우선, node 스택과 공존 가능
    write(tmp_path, "build.gradle", "")
    write(tmp_path, "pom.xml", "<project/>")
    write(tmp_path, "package.json", '{"name": "x", "scripts": {}}')
    stacks = detect_stacks(tmp_path)
    assert [s["lang"] for s in stacks] == ["javascript", "jvm"]
    assert stacks[1]["pm"] == "gradle"


def test_scan_target_jvm_schema_valid(tmp_path):
    # 목적: Gradle multi-project 스캔 결과(루트+하위 패키지)가 manifest 스키마를 통과
    _gradle_multi(tmp_path)
    t = scan.scan_target(tmp_path)
    assert t["stacks"][0]["lang"] == "jvm"
    assert t["monorepo"]["tool"] == "gradle-multi"
    validate({"runId": "r", "purpose": "p", "targets": [t]}, "manifest")


def test_scan_target_maven_modules_schema_valid(tmp_path):
    # 목적: Maven multi-module 스캔 결과도 manifest 스키마를 통과
    write(tmp_path, "pom.xml", "<project><modules><module>core</module></modules></project>")
    write(tmp_path, "core/pom.xml", "<project/>")
    t = scan.scan_target(tmp_path)
    assert t["monorepo"]["packages"][0]["stacks"][0]["verify_candidates"][1]["cmd"] == "mvn test"
    validate({"runId": "r", "purpose": "p", "targets": [t]}, "manifest")
