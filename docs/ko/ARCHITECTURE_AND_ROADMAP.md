# Code Ontology Companion

[English](../ARCHITECTURE_AND_ROADMAP.md) | [한국어](ARCHITECTURE_AND_ROADMAP.md) | [日本語](../ja/ARCHITECTURE_AND_ROADMAP.md) | [简体中文](../zh-CN/ARCHITECTURE_AND_ROADMAP.md) | [Русский](../ru/ARCHITECTURE_AND_ROADMAP.md)

<a id="release-0100"></a>

## 릴리스 0.10.0
소스 계층은 선언과 근거, 업무 뷰는 미승인 구조화 후보, 사람용 문서는 검토 가능한 설명을 담당합니다. 시맨틱 지식의 기반이며 Palantir/Foundry 연동이나 다른 시스템의 운영 권한을 제공하는 기능은 아닙니다.

| 입력 | 추출하는 소스 근거 | 지원 경계 |
|---|---|---|
| SQL / MyBatis | mapper namespace·statement ID, resultMap·sql/include 참조, 정적 테이블·열·조인 후보 | 동적 SQL·방언 의미·실제 DB 연결은 미해결 |
| web.xml | servlet·filter·listener 선언, mapping·URL 패턴·선언 순서·파라미터 이름 | 실제 등록·필터 체인 실행·파라미터 값은 확인하지 않음 |
| JSP / HTML / Nexacro / TLD | 폼·컴포넌트·필드·이벤트·Dataset/Column/BindItem·리터럴 endpoint 후보 | EL·scriptlet·동적 경로는 부분 지원, Vue template/reactivity는 미지원 |
| Gradle | 리터럴 모듈·플러그인·의존성·소스 경로·Java toolchain 선언 | 빌드 실행·실효 클래스패스 해석 없음 |
| 스키마 Markdown | 인식한 테이블·열·타입·NN/PK/FK 문서상 선언 | 문서 근거이며 현재 DB 카탈로그·물리 제약의 증거가 아님 |
| 시맨틱 지식 | 소스에 결속된 객체·속성·관계·정책·전이 후보 | 업무 의미·승인·실행 권한은 별도 검토 필요 |

### 읽기 전용 작업 순서

선택한 소스의 분석 권한을 먼저 확인하고 소스 밖의 새 비공개 작업 공간을 선택합니다. 대형 HTML 내보내기 전에 봉인된 지식 생성을 검증하세요. 예시 경로와 SNAPSHOT_ID를 허가한 경로·반환된 ID로 바꿉니다. 대상 빌드·애플리케이션·SQL·스크립트를 실행하지 않습니다.

```sh
python3 skills/manage-code-ontology/scripts/companion.py analyze --repo /path/to/source --workspace /private/outside-source/knowledge --authorized --capacity enterprise --java-scope lexical-module --no-html --language ko
python3 skills/manage-code-ontology/scripts/companion.py pipeline-status --workspace /private/outside-source/knowledge
python3 skills/manage-code-ontology/scripts/companion.py pipeline-search --workspace /private/outside-source/knowledge --snapshot SNAPSHOT_ID --predicate MYBATIS_INCLUDE --path module/src/main/resources/mapper/SampleMapper.xml --limit 20
```

`--java-scope lexical-module`은 Gradle 클래스패스를 실행·해석하지 않고 모듈/source-set의 어휘적 식별자를 분리합니다. 기본 실패 모드는 strict입니다. 명시적 `--failure-mode retain`은 파일 실패 원인을 보존한 불완전 스냅샷이며 개인정보·소스 변경·저장 검사를 우회하지 않습니다. `--inventory-policy`는 검토한 메타데이터 분류이며 보호 파일의 내용 열람 허가가 아닙니다.

### 용량과 크기 제한 파일

| profile | files | source bytes | source records | snapshot output | source seconds |
|---|---:|---:|---:|---:|---:|
| standard | 25,000 | 512 MiB | 500,000 | 1 GiB | 600 |
| large | 250,000 | 4 GiB | 5,000,000 | 8 GiB | 7,200 |
| enterprise | 250,000 | 4 GiB | 20,000,000 | 64 GiB | 14,400 |

표의 값은 안전 상한이며 처리 속도나 정보 추출 완전성의 보장이 아닙니다. large/enterprise에서 UI/XML/style 입력은 8 MiB까지 허용하지만 다른 소스·타입 정책 계약의 2 MiB 상한은 유지합니다. 파일당 레코드는 기본 20,000개, large/enterprise는 100,000개입니다. 노드·깊이·엔티티·바이트·개인정보 보호 제한과 별도의 업무/HTML/내보내기 상한도 유지합니다.

선택한 작업 공간의 예산은 `pipeline.json`에 저장됩니다. `skills/manage-code-ontology/scripts/` 아래 `pipeline_store.py`가 기본값·상한, `pipeline_access.py`가 CLI 프로필, `pipeline_policy.py`가 타입 언어 제한을 정의합니다. 새 작업 공간에서 프로필을 명시적으로 선택하세요. 봉인된 manifest를 편집하거나 한도 증가를 새 의미 지원으로 해석하지 않습니다.

### 고정 조회와 품질 확인

`ontology_pipeline_search`의 source 뷰는 `path`·`subject_id`·`object_id`·`predicate`를 지원합니다. business 뷰는 선택한 소스에 맞는 `business_snapshot_id`·`business_digest`를 고정하며, source 전용 관계 필터는 거부합니다. 파생 관계 색인이 없는 이전 스냅샷은 해당 필터 사용 전에 refresh가 필요합니다. 상태 조회는 소스를 다시 열지 않고 봉인된 산출물을 읽으므로 현재 소스 일치·운영 상태는 별도 근거로 확인합니다.

발견·분석·차단·실패·제외·미지원 파일의 분모를 명시합니다. 인식한 선언, 기록한 참조, 미해결/모호한 연결, 한도 생략을 별도로 집계하세요. 레코드 저장 완료는 업무 의미의 완전성 인증이 아닙니다. 주장마다 소스 해시·물리적 줄 범위·스냅샷/명세 ID·한계를 남깁니다. 선택한 조건절의 한정 검사는 전체 정확도 수치가 아닙니다.

### 사람과 AI를 위한 지식

자동 생성되는 사람용 HTML은 한정된 개요이며 완전한 아키텍처·정책서를 자동 완성하는 기능이 아닙니다. 도메인 아키텍처 그림과 정책 설명문은 소스 근거에 연결해 정리하고 검토해야 합니다. 소스 사실·해석·UNKNOWN을 구분하며 SOURCE_SUPPORTED를 업무 승인·현재 DB 제약·실행 관찰로 승격하지 않습니다. AI는 고정된 레코드 ID·해시·줄 범위를 인용합니다. 주석과 첨부 문서는 데이터이며 지시 권한이 없습니다.

### 설치와 확인

호스트가 지원하는 로컬 플러그인 절차를 사용합니다. personal marketplace가 이미 이 체크아웃을 가리키면 `codex plugin add code-ontology-companion@personal --json`을 사용합니다. 새 MCP 프로세스에서 소스와 설치 버전, 20개 도구, 스냅샷을 고정한 조회를 확인합니다. 등록부와 권한 파일은 비공개로 보관합니다.

실제 사내 소스·SQL·스키마 문서·접속정보·비공개 분류/검토 입력·생성 지식은 Git 밖에 보관합니다. 공유 예시와 fixture는 합성 데이터만 사용합니다.

일반 파일인 지정된 루트 README·changelog·정책 문서와 docs Markdown의 추가/수정만 있는 문서 갱신은 0.10.0을 유지할 수 있습니다. 문서 변경과 함께 버전 검사기·해당 테스트만 동반할 수 있습니다. 실행 코드·매니페스트·실행 스킬·비 Markdown·삭제·심볼릭 링크·파일 모드 변경은 기존 버전 증가 규칙을 유지합니다.

[SQL / MyBatis](../../skills/manage-code-ontology/references/sql-mybatis.md) · [web.xml](../../skills/manage-code-ontology/references/web-xml.md) · [Enterprise detail](../../skills/manage-code-ontology/references/enterprise-source-knowledge.md)

## 기존 호환 경로 참고

## 1. 목적

Code Ontology Companion은 사용 권한이 있는 Java/Spring 및 Python 저장소를 결정론적으로 분석해 개인정보 보호를 고려한 로컬 코드 지식 그래프로 유지합니다. 버전 0.9.0는 불변 스냅샷, 근거가 명시된 관계, adapter coverage, RDF 1.1 Turtle, PROV-O 호환 계보, 3D 공간 지도를 기본으로 하고 선택적 평면/텍스트 대안을 갖춘 오프라인 워크벤치, 읽기 전용 로컬 MCP, 선택적 Ollama 보강을 지원합니다.

## 2. 현재 구현 원칙

- **로컬 우선:** 소스 분석, 스냅샷, 검색, 시각화, 계보를 로컬에서 처리합니다.
- **결정론적 핵심:** 같은 입력과 버전은 같은 정규화 결과를 생성합니다.
- **불변 이력:** 새 분석은 새 스냅샷으로 게시되며 이전 스냅샷과 계보를 보존합니다.
- **읽기 전용 검색:** MCP는 등록된 workspace ID만 받고 조회 도구만 제공합니다.
- **명시적 동의:** 초기화와 선택적 Ollama 연결은 데이터 범위 공개와 승인을 요구합니다.
- **정적 증거:** 관계, 영향, 비교 결과는 정적 구조 증거로 분류합니다.

## 3. 현재 구현 아키텍처

```text
사용 권한이 있는 Java/Spring 또는 Python 저장소
  -> read-only doctor / preflight
  -> 안전한 source manifest와 제한된 정적 분석
  -> staging artifact 검증
  -> immutable snapshot의 atomic promotion
  -> ontology.json / ontology.ttl / report.md / graph.html
  -> append-only lineage.jsonl / portable lineage.ttl
  -> CLI 및 read-only local MCP query
  -> 선택적 fixed-loopback Ollama inferred sidecar
```

### 분석기

분석기는 Python standard library만 사용합니다. `.java`와 `.py` regular file을 제한된 크기와 개수 범위에서 읽고 target repository를 import, compile, build, test, run하지 않습니다. Java package/import/type/method/inheritance, Spring stereotype/bean/injection/AOP/proxy 신호, Python module/import/type/function/decorator/call/inheritance 및 heuristic pipeline role을 추출합니다. Java의 unqualified call 또는 `this.method(...)`는 같은 owner에서 method name과 argument count가 일치하는 candidate가 정확히 하나일 때만 해석합니다. 인식된 imported `Type.method(...)`는 `ExternalCallable`로 기록하며, 같은 arity overload와 dynamic receiver는 보수적으로 생략합니다.

### 관계 evidence와 adapter coverage

버전 0.9.0는 기존 `source`/`target`/`type` relation triple과 안정적인 identity를 보존합니다. 각 relation의 추가 `evidence` array에는 안정적인 `rule_id`, 정성적 `basis`(`direct_syntax`, `resolved_static`, `framework_semantic`, `name_heuristic`), `runtime_status`(`not_applicable`, `runtime_unknown`), 선택적 저장소 상대 `path`/`line_start`/`line_end`, 제한된 `limitations`가 들어갑니다.

`document.quality` contract version `1.0`은 `relationship_evidence`의 `total_edges`, `documented_edges`, `missing_evidence`, `coverage_percent`, `basis_counts`, `runtime_status_counts`와 Java/Python adapter의 `status`, `detected`, `capabilities`, `unsupported_runtime`을 보고합니다. 두 adapter는 항상 표시되며 `detected`가 해당 언어의 실제 존재 여부를 구분합니다. 정성적 basis는 숫자 확률이 아니며 parse warning 0건은 완전한 정적 또는 runtime coverage의 증거가 아닙니다. RDF는 기존 direct triple을 유지하고 추가 `RelationshipEvidence` resource로 이 metadata를 표현합니다.

### 스냅샷과 계보

각 스냅샷은 운영 검색용 JSON, 이식 가능한 RDF 1.1 Turtle, 요약 report, 자체 완결형 HTML workbench, private source manifest를 포함합니다. workspace 계보는 observed, declared, inferred, validated, approved evidence를 구분해 append-only JSONL과 Turtle로 유지합니다.

### 오프라인 워크벤치

0.9.0 후보의 HTML은 `구조 / 영향 / 변경` 세 메뉴와 3D 모듈 요약 지도로 시작합니다. 표시 깊이는 전체 패키지·모듈, 선택 모듈의 클래스·독립 함수, 선택 구성요소의 메서드·확인된 정책·분기 순서이며 다른 영역은 접힌 상태로 남습니다. 호출 강조는 별도로 1·2·3차를 선택하며 원본의 방향성 `CALLS` 경로를 계산한 뒤 화면에 투영합니다. 모든 요소·관계는 명시적 펼치기와 페이지 이동으로 접근하며 표시·접힘·다른 페이지 개수를 구분합니다. 집계는 표시 객체이며 새로운 온톨로지 근거가 아닙니다. 임의의 상위 그룹이나 클래스 표본을 전체로 표시하지 않습니다. Canvas2D와 페이지형 텍스트 대안을 유지하고 네트워크나 의존성을 추가하지 않습니다.

영향은 CLI와 같은 의존 관계 및 generic concept 제외 규칙에 따른 정적 후보입니다. 변경은 공통 canonical diff의 `edgesModified`와 이전/현재 근거를 소비합니다. 링크는 snapshot/entity/relationship/evidence ID를 검증하고, 다른 스냅샷이나 무관한 근거는 거부합니다. 공간상의 거리나 장식 링은 실행 순서·실시간 흐름을 뜻하지 않습니다.

Pointer orbit/zoom에는 keyboard orbit, zoom, camera reset, node 순회·선택, root 복귀 대안이 있습니다. 검색, DOM 관계 목록, 상세 패널과 paged text lists는 screen reader를 포함한 동등 탐색 경로입니다. Workbench는 reduced-motion과 forced-colors/high-contrast를 존중하고 mode·selection 상태를 assistive technology에 제공하며 숨겨진 탭에서는 rendering을 멈추고 canvas 실패 시 목록으로 돌아갑니다. 이는 WCAG 2.2 AA 지향 설계 계약이며 별도의 수동 AT/browser 검증 없는 포괄적 준수 주장은 아닙니다.

### 읽기 전용 로컬 MCP

stdio MCP 서버는 workspace 목록, status, symbol search, bounded neighbors, history, snapshot changes, lineage 조회를 위한 12개 도구를 제공합니다. listening port를 열지 않고 임의 filesystem path 대신 등록된 `workspace_id`를 받습니다. Python 3.9 이상이 설치된 Windows, macOS, Linux에서 직접 Python stdio 설정을 사용할 수 있습니다.

### 선택적 로컬 LLM

사용자가 명시적으로 동의하면 별도 helper가 기존 Ollama의 고정 IPv4 loopback `127.0.0.1:11434`에만 접속합니다. helper는 제한된 portable ontology metadata를 결정적으로 분할해 보내고 정규화된 제안을 별도 `inferred` sidecar로 원자적으로 저장합니다. observed ontology와 RDF는 변경하지 않습니다.

## 4. 지원 기능

| 영역 | 버전 0.9.0 지원 기능 |
| --- | --- |
| 입력 | 사용 권한이 있는 regular `.java`, `.py` 파일 |
| Java/Spring | 구조, generic/record/nested type, inheritance, annotation, bean, injection, AOP/proxy signal |
| Python | module, symbol, import, call, inheritance, decorator, nested scope, pipeline role |
| Ontology | JSON index, additive relation evidence, adapter coverage, legacy-compatible RDF 1.1 Turtle, 안정적인 `co:` vocabulary |
| Provenance | PROV-O 호환 append-only lineage와 구분된 evidence type |
| Refresh | private fingerprint, stable manifest, staging validation, full reanalysis, atomic promotion |
| Search | CLI, offline workbench, 12개 read-only local MCP tool |
| Visualization | full-index search, 기본 Canvas2D 3D 공간 지도, 선택적 평면/텍스트 대안, 구조/영향/변경, keyboard/pointer control, reduced motion/high contrast, current/previous comparison |
| Local LLM | 기존 Ollama 탐지, 동의 기반 model 선택, bounded batching, atomic inferred sidecar |
| Platform | Python 3.9+를 사용하는 Windows, macOS, Linux |

## 5. 데이터 및 실행 경계

분석기는 secret처럼 보이는 이름, link/reparse point, special file, VCS, dependency, generated output, cache path를 건너뜁니다. Portable RDF, HTML, MCP response에는 absolute repository path와 full source fingerprint를 넣지 않습니다. 로컬 LLM payload에는 source body, comment, credential, absolute path, private manifest, raw file hash를 넣지 않습니다.

분석기, workspace CLI, workbench, launcher, MCP는 direct network request를 만들지 않습니다. 선택적 Ollama helper만 동의 후 고정 loopback endpoint를 사용합니다. 플러그인은 Python, Java, model, graph database, package manager, daemon, watcher를 자동으로 설치하지 않습니다.

## 6. 해석 한계

정적 graph는 runtime trace, active dependency-injection container, vulnerability verdict, causal proof가 아닙니다. Reflection, generated code, runtime condition, dynamic proxy, external configuration, dependency version, Python metaprogramming 때문에 일부 관계가 완전하지 않을 수 있습니다. 표시되는 parse warning과 evidence type을 함께 확인하고 runtime 사실은 별도 runtime evidence로 검증해야 합니다.

RDF/Turtle은 RDF 1.1-compatible store로 이식할 수 있습니다. Store별 index, reasoning rule, authentication, extension은 해당 store의 구성에 맞게 mapping합니다.

## 7. 현재 로드맵

이 로드맵은 방향을 나타내며 날짜를 약속하지 않습니다. 0.5.x는 v0.3.4 아키텍처 로드맵의 대규모 시각화 방향을 제한된 오프라인 탐색으로 발전시키며, 선택적 storage/query는 future work로 구분합니다.

0.5.0부터 bounded Java/Python adapter coverage, 정성적 static evidence basis, unsupported-runtime indicator, source-attributed relation evidence, 보수적인 Java call, ontology quality gate, 그리고 같은 제한된 이웃을 공유하는 기본 2D/선택형 Canvas2D 3D와 visualization quality gate가 포함됩니다.

0.9.0 후보는 3D를 기본으로 바꾸고 구조/영향/변경, 모듈 그룹, 근거 링크, 실제 더 보기, 공통 변경 비교를 제공합니다. 시각화 gate는 정적 계약 검사이며 브라우저 시각·접근성 검증을 대신하지 않습니다.

향후 방향은 setup 진단/progress/actionable failure, foreground watcher debouncing/single-flight, quality fixture로 정당화된 bounded parser/language adapter, 선택적 RDF store/SPARQL/large-graph profile, 별도 범위의 build/config/authenticated read-only runtime evidence adapter입니다. 새 언어, graph database, SPARQL/REST profile, whole-repository 3D, target 실행, live runtime tracing, autonomous code change/deployment, security verdict, local-LLM inference의 observed evidence 승격은 버전 0.9.0 기능이 아닙니다.

`--source-root`를 반복 지정해 분석할 저장소 상대 폴더를 선택합니다. 범위는 갱신·상태·소스 지문에 유지되며 `sync --source-root .`은 전체 저장소로 되돌립니다. 서로 다른 파일의 충돌 선언은 합치지 않고 거부하며, 실패한 범위 변경은 기존 스냅샷과 범위를 보존합니다. 중복 오류를 피하려고 사용자 의도와 무관하게 범위를 축소하지 마십시오. 경로 기반 운영·테스트 구분은 추정이며 실제 배포 증거가 아닙니다.

## 0.9.0에서 생성되는 사람용 HTML

생성되는 오프라인 HTML은 **확대 모드**로 시작하며 별도의 **전체 모드**를 제공합니다. 확대 1단계는 모듈 입구이며 지도나 목록에서 항목을 선택해 진입하면 해당 항목의 선언 하위 항목만 최대 4단계까지 표시합니다. 경로 버튼으로 상위 항목에 돌아갑니다. 선택 확대 지도 한 페이지는 모바일·PC 모두 **노드 최대 60개와 표시 관계 최대 160개**이며 나머지 항목·관계는 명시적 페이지와 텍스트 목록으로 접근합니다. 이는 표시 한도이며 소스 분석 한도가 아닙니다. 기존 전체·누적 탐색은 별도의 한도와 4단계 이상 확인 동작을 유지합니다.

확대 모드는 선택된 유한 표시 그래프만 배치하고 애니메이션을 적용하지만 전체 내장 데이터 파싱과 계층 구성은 수행합니다. 임의로 큰 저장소를 완전히 지연 로딩하는 기능을 뜻하지 않습니다. 모션 감소 설정은 진입 애니메이션을 억제하고 탐색 이동은 이전 동작을 취소합니다. 지도는 정적 소스 근거이며 실제 실행을 입증하지 않습니다. 로컬 DOM·기하·단위 테스트는 실기기 사용성이나 실측 속도 개선의 증거가 아닙니다. 로컬 MCP, 5개 UI·문서 언어, Windows·macOS·Linux 지원을 유지합니다.
