# 변경 이력

[English](../../CHANGELOG.md) | [한국어](CHANGELOG.md) | [日本語](../ja/CHANGELOG.md) | [简体中文](../zh-CN/CHANGELOG.md) | [Русский](../ru/CHANGELOG.md)

## 1.0.3 - 2026-12-15

모든 언어에서 개발자 표시명을 `battle-doll`로 통일했습니다.

## 1.0.2 - 2026-12-15

Java 수치 조건을 평가하고 고정된 스냅샷에서 호출자와 변경 영향을 확인할 수 있습니다. 간소화된 MCP 도구 목록, 파일별 오류 안내, CSV 참고값 연결, 제한된 병렬 분석을 추가했습니다.

## 1.0.1 - 2026-12-14

분석기와 안내서, 예제 앱에서 문서 편집과 게시 사례를 사용합니다. 작업 공간을 새로고침하면 정책 분류가 갱신됩니다. 이전 분류가 남은 스냅샷은 정책 조회 전에 새로고침이 필요할 수 있습니다.

## 0.9.3 - 2026-10-28

Windows 공개는 고정한 디렉터리 핸들을 기준으로 교체 없는 native rename을 사용합니다. 경로·핸들 stat은 파일 동일성으로 연결하고 각 조회 방식 안의 변경 검사를 유지합니다. 공개 완료를 확인할 수 없으면 native 메모리와 산출물을 보존하고 해당 프로세스의 추가 내보내기를 차단합니다. 작성한 산출물은 원래 파일 동일성과 정확한 바이트를 닫힌 뒤의 경로 메타데이터에 연결하며, 이후 읽기에서도 경로·핸들의 변경 검사를 각각 유지합니다. 중첩 내보내기는 서로 호환되는 생성 잠금을 유지하고 최종 이름 변경 직전에 원래 디렉터리 동일성과 생성 당시 권한을 다시 확인합니다. Windows 정책 작업 프로세스는 Python 버전이 달라도 같은 전체 native 볼륨·파일 식별 정보를 사용하며 메타데이터·권한·바이트 해시 검사를 유지합니다.

공개 Python 진입점이 검증된 런타임 번들에 바이트코드를 생성하지 않도록 합니다. 검증용 컴파일 캐시는 별도 임시 경로로 분리하며, 예상하지 못한 런타임 항목은 계속 차단합니다.

소스와 업무 지식의 원래 목록, 생성 당시 무결성, 게시 직전 현재 권한을 확인하는 전체 범위 HTML/RDF 분할 내보내기를 추가합니다. 일반 예산과 미완료 상태를 보존하며, 내보내기 성공을 의미의 완전성과 구분합니다.

근거에 연결된 Java 산술·시간·비동기 API 계약, enum 인자와 필드의 연결, 비민감 정책 리터럴의 비공개 위치별 검토를 추가했습니다. 미해결 사례·개인정보 차단·소스 변경 시 무효화를 유지합니다. 해석 방법·검토 입력·완전성 한계는 [품질 개선 절차](QUALITY_0_9_3.md)를 참고하세요.

개발자: battle-doll. 로컬 MCP, 사람용 오프라인 HTML, 5개 언어 및 Windows·macOS·Linux 지원을 유지합니다.

깊은 JSON 필드는 `companion.flat-json.v1` 형식을 사용할 수 있습니다. 순서가 있는 `nodes` 표와 `$ref` 연결로 `root`를 복원하고 `originalSha256`과 `sourceBinding`을 검증하세요. 레코드 ID·근거·페이지 정보는 유지됩니다. 정보 손실 없는 전달 형식이며 새로운 분석 결과나 권한이 아닙니다. 기존 바이트·노드·깊이·개인정보 제한도 유지됩니다.

Java 선언은 제네릭 인자, 애너테이션, throws와 헤더·선언·본문 위치를 구분해 보존합니다. 타입별 원문, 해석된 타입 또는 null, 해석 사유를 제공합니다. 선언을 유일하게 식별해 정적 호출을 연결하더라도 미해결 타입 정보는 그대로 남깁니다. 모호한 후보는 정확한 호출로 세지 않으며, 정적 해석은 런타임 구현체 선택의 증거가 아닙니다.

정책 조각은 지원되는 구문의 제어 문맥과 동작 순서를 보존합니다. 불투명 리터럴, 미해결 호출, 런타임 구현체 선택과 미확인 단위는 명시적으로 남깁니다. 구문만으로 업무 규칙의 실행 가능성·승인·의미 완전성을 보증하지 않습니다.

사람용 HTML은 `data/`의 페이지별 원시 기록을 5개 언어가 공유합니다. 오프라인 스크립트가 읽기 좋은 JSON 보기와 원시 값 검색을 제공하며, 스크립트를 불러오지 못해도 정적 JSON 링크로 내용을 확인할 수 있습니다. 모든 기록·소스 고정 정보·개인정보 검사·출력 한도를 유지합니다. 내보낸 폴더 전체를 함께 보관하세요.

소스에 연결된 업무 지식 보기를 추가해 범위가 명시된 개념·관계·타입 속성·검토 이력을 표현합니다. 소스 근거·운영자 선언·승인을 구분하며 오래되거나 철회된 지식은 조회에서 차단합니다. 읽기 전용 MCP는 소스와 업무 스냅샷을 명시적으로 고정하고 사람용 HTML은 이 보기를 기존 코드 지도와 연결합니다. 로컬 검토 관리에는 별도 권한이 필요합니다. 게시 경계와 근거 조회 전용 메타데이터 보호를 강화했습니다. 안전한 TypeScript 선언과 지원되는 순수 함수를 함께 보존하되 선언 수는 정책 규칙과 따로 집계합니다. RDF 의미 조각에는 실제 추출기 버전을 기록합니다.

## 0.9.2 - 2026-10-26

전체 선정 범위를 먼저 목록화하고 제외·실패·미확인 항목을 분모에 남깁니다. Java 호출은 정확한 선언·후보·미해결로 구분하며, 안전한 조건·계산식 조각과 스냅샷 고정 커버리지 조회를 제공합니다. 정책서 검증은 독립 검토와 소스·문단 해시를 요구합니다. 누락이 남으면 PARTIAL/BLOCKED를 유지합니다.

## 0.9.1 - 2026-10-25

- 현재 소유자 확인 후 Windows 비공개 디렉터리의 OWNER RIGHTS 권한을 올바르게 처리합니다. 다른 사용자 권한, 소유자 불일치와 지원하지 않는 ACL 항목은 계속 거부합니다.
- 생성 HTML의 첫 화면을 움직이는 3D 지도로 복원했습니다. 상단 전체 기록에서 카탈로그와 정책을 열 수 있으며, 지도는 제한된 페이지·전체/확대 모드·모션 감소 설정을 유지합니다.

## 0.9.0 - 2026-10-23

- 불변 분할 SQLite 스냅샷, 변경 없는 파일 사실 재사용, 복구 가능한 승격과 고정된 소스 재조회 없는 읽기를 갖춘 제한형 로컬 데이터 파이프라인을 추가합니다. 문서에 명시한 언어 단계별 선언·가져오기 어댑터는 보수적으로 처리하고 부분·미지원 범위를 명시하며, 완전한 컴파일러나 프로그램 전체 증명을 제공하지 않습니다. 구현된 실행 프로필은 `workers=1`이며 설정 한도는 실측 용량이 아닙니다.
- 정적 Bash/POSIX shell 함수, source 참조, 명령·파이프라인·제어 흐름 경계와 보수적인 PowerShell 선언·가져오기 인식을 추가합니다. 스크립트를 실행하거나 비밀 인자를 수집하지 않으며 인용부호·heredoc이 불명확한 영역은 제공하지 않습니다.
- 6개 도메인 후보의 형식화된 정책 지식을 추가합니다. Python은 명시한 불리언·정수·Decimal 범위를, Java와 TypeScript는 명시적 타입을 갖는 순수 불리언 조건 함수를 지원합니다. 봉인된 파이프라인·정책 조회용 읽기 전용 로컬 MCP 도구 7개를 추가하여 총 19개로 확장합니다. 정책 질문은 소스 재조회 없이 저장된 스냅샷을 사용하고 미지원 컨텍스트·실행 상태는 `UNKNOWN`으로 유지하며, 추출 성공은 업무 승인이 아닙니다.
- 소유자만 기본 허용하는 비공개 지식 접근권한과 6개 작업 `read_structure`, `read_policy`, `read_evidence`, `export_html`, `export_bundle`, `manage_access`를 추가합니다. 신뢰할 수 있는 실행 환경에서 주체를 지정하고 잘못된 권한은 거부하며, 정책 전용 조회에서 소스 위치를 숨기고 기밀 경계별로 별도 승인된 워크스페이스를 사용합니다.
- 50건 페이지, 정확한 근거 앵커, 제한된 기존 3D 조작을 갖춘 5개국어 오프라인 HTML을 생성합니다. RDF/PROV-O 계보를 유지하고 소스 매니페스트·캐시·접근 정책·로컬 설정을 제외한 비공개 이동용 번들을 제공합니다. 정적 내보내기는 모든 읽기 권한과 해당 내보내기 권한이 필요하며 이후 ACL 변경으로 사본을 회수할 수 없습니다.
- HTML·이동용 내보내기에 비공개 개인정보 거부 프로필을 요구하고 파일 권한을 검사하며 실패·취소·출력 용량 초과 시 불완전 출력을 되돌립니다. 로컬 MCP, 사람용 오프라인 HTML, Windows·macOS·Linux 지원 대상을 유지합니다. 개발자명은 `battle-doll`이며 생성 출력에서 실명과 개인 이메일을 제외합니다.
- 네이티브 Windows 실행, 실제 브라우저 사용성, 실측하지 않은 대규모 처리 용량은 미검증으로 남깁니다. 단위 테스트는 운영 성공을 입증하지 않습니다. 이번 로컬 후보에서 공식 제출·승인·공개는 수행하지 않습니다.

## 0.8.3 - 2026-10-22

- 전체 보기와 선택 확대 모드, 상위 항목 확대, 선택 확대 지도 페이지 한도(모바일·PC 공통 노드 최대 60개 / 표시 관계 최대 160개)를 추가합니다. 모션 감소와 페이지·텍스트 목록을 통한 전체 색인 접근을 유지합니다. 정적 소스 근거와 로컬 기하 테스트는 실제 실행·실기기 사용성·실측 성능 향상을 입증하지 않습니다.
- 미공개 HTML 후보의 모바일 화면에 그래프 전용 영역, 간결한 조작부와 접을 수 있는 분석 정보, 레이어 변경 후 화면 크기에 맞춘 배치, 두 손가락 확대·축소와 이동을 추가합니다. PC 화면·5개 UI 언어·오프라인 동작을 유지하며, DOM·기하 검사는 실제 모바일 브라우저 사용성 검증을 대신하지 않습니다.
- 미공개 0.8.3 HTML 후보의 심볼을 입체 구형으로 분산하고 모듈별 밀도에 맞춘 간격, 소유 계층별 깊이, 실제 화면 맞춤과 호출 설명의 겹침 방지를 보완합니다. 기하 검사는 실제 브라우저 사용성 검증과 구분합니다. 레이어 추가·삭제의 모든 단계에서 모듈 전체를 입체 공간에 배치하여 얕은 행·열 배치로 돌아가지 않도록 합니다.
- 0.8.x 제품 계열을 유지하여 미공개 0.9.0 작업을 0.8.2로 대응하고 이번 일부 UI 개선은 0.8.3으로 기록합니다. 기존 배포 식별자, 5개국어 문서, 로컬 MCP, 오프라인 HTML과 Windows·macOS·Linux 지원을 보존합니다.

## 0.8.2 - 2026-10-11

이 항목은 이전에 **0.9.0**으로 표기한 미공개 개발 후보의 정식 0.8.2 기록입니다. 이전 표기는 과거 별칭으로 남기며 배포 완료나 현재 버전을 뜻하지 않습니다.

- 복구 가능한 스냅샷 트랜잭션, 불변 산출물 매니페스트, 중복 없는 복구와 소스·생성기 최신성 분리 검사를 추가합니다.
- 비공개 인증 파일별 파싱 캐시와 전체 분석의 의미 일치를 검증합니다. Windows는 캐시를 기록하지 않고 전체 분석으로 처리합니다.
- 고정 근거의 중복을 제거하고 결과·페이로드·실제 전송량을 제한하는 12번째 읽기 전용 로컬 MCP 도구 `ontology_evidence_pack`을 추가합니다.
- 생성되는 오프라인 HTML에 5개 언어, 지도·목록 모드, 변경 페이지, 저장된 이전·이후 속성, 경로 근거와 스냅샷 신뢰 정보를 제공합니다.
- 독립 품질 사례를 5개에서 13개로 늘리고 선택 개발 의존성으로 RDF 그래프 일치 및 SHACL/PROV 검증을 추가합니다.
- 러시아어 상세 문서를 보완하고 Windows·macOS·Linux 지원을 유지합니다. 명시적 `--public` 패키지 준비에는 비공개 개인정보 프로필이 필요하며 개발자명은 `battle-doll`을 유지합니다.
- 이 로컬 후보는 Windows 실제 실행, 브라우저 사용성, 모델 정확도, 공식 제출·승인·공개를 입증하지 않습니다.

## 0.8.1 - 2026-10-03

- 지원하는 생성 온톨로지 산출물·AI 출력에 로컬 비공개 HMAC 개인정보 프로필 검사를 추가합니다. 공개 코드·패키지·fixture·보고서에 배포자의 실명·개인 이메일을 넣지 않습니다. 로컬 MCP·오프라인 HTML·3개 OS 범위를 유지합니다.
- 공개 PR 전에 최신의 신뢰할 수 있는 GitHub 이메일 보호 확인 기록을 요구하고 선택한 소스·서비스 자동 생성 commit ref를 모두 감사합니다. 공식 공개 개발자 이름이 battle-doll만 표시되지 않으면 보류합니다. 수동 주장·로컬 설정·테스트 통과는 서비스 확인 기록이 아닙니다.
- 개인정보 운영 가이드를5언어로 추가하고 프로필·검사 범위·외부 서비스의 한계를 명시합니다. 게시된0.8.0 태그와 과거 benchmark를 보존하며 전체 개인정보 삭제·모델 우위·서비스 측 삭제·새 속도 결과를 입증하지 않습니다.

## 0.8.0 - 2026-10-03

- 기존 7개 읽기 전용 로컬 MCP 도구를 유지하고 고정된 대규모 프로젝트 카탈로그의 모듈 목록·검색·단일 모듈 경로와 정적 근거 묶음을 추가하여 11개로 확장합니다. 로컬 stdio, 등록 ID, 명시적 쓰기 권한 경계를 유지합니다.
- 사람을 위한 오프라인 HTML 탐색에서 내비게이션·조작 안내·소스 근거·키보드와 텍스트 대안을 개선합니다. 실제 사용성·브라우저 검증은 정적 테스트와 구분합니다.
- 신규 핵심 사용 가이드를 5언어로 제공하고 번역 범위를 명시합니다. Windows·macOS·Linux와 사용자가 선택한 모델·추론 강도를 유지하며 모델 성능 우위를 주장하지 않습니다.
- 버전·패키지·제출 메타데이터를 정합화합니다. 기존 0.7.0은 미공개 로컬 후보였으며 테스트·업로드·제출·승인·게시는 별도 상태입니다.

## 0.7.0 - 2026-09-19

- 2D 보기와 관련 라이브러리를 제거하고 3D 지도·페이지형 목록 탐색을 유지합니다. 긴 선 선택, 계층 멤버 선택, 링크 복원, 동시 범위 갱신, Java 종류 간 중복 선언 및 직접 재귀 CALLS를 보완합니다.

- 선택 영역만 펼치는 3단계 노출과 독립적인 1·2·3차 마우스·키보드 호출 강조를 추가합니다. 임의 표본 대신 접힘·다른 지도 페이지·관계 페이지 수를 명시하여 분석된 전체 목록 접근을 보존합니다.
- 클래스 위주 표본 대신 근거에 연결된 모듈 요약 지도를 제공합니다. 모든 그룹 탐색, 집계 관계 수 확인, 구성 요소 페이지 이동 및 실제 심볼 관계 확장을 기존 렌더링 한도 안에서 지원합니다.
- 호출·정책 관계 필터, 표시/전체 개수와 경로에 근거한 추정 범위 필터를 추가합니다. 정적 소스 근거와 실행 상태를 구분합니다.
- 저장소 상대 `--source-root`를 반복 지정할 수 있습니다. 범위는 갱신·상태·소스 지문에 유지되며, 변경된 범위와 새 스냅샷은 함께 원자적으로 승격됩니다.
- 서로 다른 파일의 충돌 선언을 조용히 합치지 않고 거부합니다. 패키지·개념 공유와 외부 심볼 해석은 유지합니다.
- 큰 그래프, 숨겨졌던 그룹, 소스 경계, 중복 선언과 범위 변경 실패를 합성 회귀 사례로 검증합니다. 기존 스냅샷은 불변으로 유지되며 계속 읽을 수 있습니다.

## 0.6.1 - 2026-09-06

- `apply-code-ontology`로 현재 대화에 적용하고 기존 작업공간의 상태와 첫 검색·영향 조회를 실제 실행합니다.
- 설치·스킬 노출·MCP 노출·검증된 CLI를 구분하고, 기존 설정을 보존하며 실행 가능한 제품만 연결합니다.
- 지원 소스 변경 뒤 허가된 갱신과 최신 상태·경고를 확인하고 미지원·혼합 언어 범위를 명시합니다.
- Context는 선택·확정된 기록과 재조회, Contracts는 선택한 실제 교환 자료 검증으로 제한합니다.
- 두 스킬의 패키지·추출 실행 검증을 추가합니다. 체크포인트 근거 검사 뒤 최신 상태와 스냅샷 일치를 다시 확인해 검사 중 발생한 변경을 놓치지 않습니다.

## 0.6.0 - 2026-09-05

- GPT-6 Astra 출시를 기념해 검색 지침을 간결하게 정리하고 사람용 3D 화면과 AI용 자료를 분리했습니다. 측정하지 않은 모델 성능 향상이나 공식 제휴는 주장하지 않습니다.
- 제한된 실제 소스 지도를 3D로 먼저 표시하고 구조·영향·변경, 카메라 포커스, 근거 선택, 딥링크, 키보드·텍스트 탐색과 안전한 평면 대체 보기를 제공합니다.
- 정확한 심볼 우선 검색, 구조 필터, 이어서 조회, 스냅샷 고정, 방향별 의존 경로, 노드·관계·근거 수정 비교를 추가했습니다.
- 근거 ID를 보존하고 가려진 타입명과 미해결 호출을 보수적으로 처리합니다. 안전한 파일 판독과 내용 검증 후 제한된 스냅샷·검색 인덱스를 재사용합니다.
- 원본 Code 참조와 Context용 불변 로케이터를 추가했습니다. 실제 스냅샷의 엄격한 Contracts draft 변환은 미지원이며 합성 호환 테스트와 구분합니다.
- 커밋한 공개 저장소 자체를 분석해 소스 리비전과 체크섬이 있는 공개 데모를 생성합니다. 비공개 등록 정보는 게시하지 않습니다.
- 추출·검색·화면 동작·상호운용 테스트와 재현 가능한 전체/스킬 전용 패키지를 갱신했습니다. 실제 Astra A/B 평가는 미측정입니다.

## 0.5.3 - 2026-08-29

- Manifest, skill trigger, agent prompt, submission metadata를 source-level
  architecture, dependency injection, static change impact, snapshot 비교와
  runtime·deployment·web research·교차 plugin 경계 중심으로 명확히 했습니다.
- 5개 README 첫 화면을 문제 중심의 설치/사용, 대표 요청, 핵심 경계로 개선하고
  기존 architecture, security, privacy, 다국어 상세 문서는 보존했습니다.
- 한국어와 영어로 Direct 10개, Indirect 20개, Negative 20개인 discovery golden
  set을 추가하고 Adaptive Orchestrator, Screenshot Action Inbox, runtime observation
  제외를 명시해 기존 dependency-free package 검증에 연결했습니다.
- 0.5.3이 게시되었고 정확한 이름의 공개 디렉터리 검색에 표시됨을 기록하되, 자동
  selector routing 성공률을 측정했다고 주장하지 않습니다. Analyzer behavior,
  ontology schema, read-only MCP, permission, privacy, network boundary,
  deterministic packaging은 변경하지 않았습니다.

## 0.5.2 - 2026-08-15

- 완전한 러시아어 제품 README를 추가하고 영어, 한국어, 일본어, 중국어 간체,
  러시아어 루트 가이드 모두에 동일한 5개 언어 전환 링크를 적용했습니다.
- 표준 언어 전환 링크, 공통 기능·안전 마커, 동일한 명령 예제 구조로 루트 README
  정합성을 검증합니다. 상대 언어 링크가 로컬에서 유효하도록 complete GitHub
  package에 5개 루트 가이드를 모두 포함하면서 기존 4개 언어 전체 문서 매트릭스와
  Skills-only 경계는 유지합니다.
- 릴리스 메타데이터, 런타임 버전 마커, SBOM 날짜, 평가 메타데이터, CI artifact
  이름, validator, test, submission 문서를 동기화했습니다. 공개된 v0.5.1 tag와
  artifact는 그대로 유지하며 analyzer semantics, ontology schema, permission,
  privacy boundary, dependency는 변경하지 않았습니다.

## 0.5.1 - 2026-08-13

- 공식 Skills-only manifest에 rule-attributed relationship evidence와 제한된
  Java/Python adapter coverage를 명시해 canonical listing과 정렬했습니다.
- 함께 제공되는 skill agent metadata를 접근 가능한 기본 2D/선택형 3D
  workbench 및 evidence/coverage workflow와 정렬했습니다.
- 공개된 v0.5.0 tag와 artifact는 변경하지 않습니다. 이 patch는 release
  metadata만 변경하며 analyzer semantics, ontology schema, visualization
  behavior, 권한·privacy 경계, vendored dependency는 그대로입니다.

## 0.5.0 - 2026-08-13

- 기존 2D 보기에 표시되는 것과 동일한 제한된 관계 이웃을 선택형 대화형
  **3D 별자리** 보기로 탐색할 수 있습니다. 2D는 기본값이자 상시 fallback이며,
  두 보기는 선택한 심볼, 온톨로지 identity, 관계 evidence, 상세 정보, 필터와
  한계를 함께 사용합니다.
- `graph.html`에 이미 포함된 결정론적 데이터와 브라우저 내장 canvas API만으로
  3D projection을 로컬에서 렌더링합니다. CDN, package, WebGL, worker, telemetry,
  network 요구사항을 추가하지 않으며 graph database, SPARQL, runtime tracing
  지원을 주장하지 않습니다.
- Pointer orbit/zoom과 keyboard orbit, zoom, camera reset, node 순회·선택,
  root 복귀를 지원합니다. Reduced-motion과 forced-colors/high-contrast 환경을
  존중하고, 상태와 도움말을 assistive technology에 제공하며, 숨겨진 탭에서는
  렌더링을 멈추고 canvas 사용이 불가능하면 keyboard-accessible 2D 보기로
  안전하게 돌아갑니다.
- 전체 저장소 그래프를 한 번에 표시하지 않고 선택한 관계 이웃으로 시각화를
  제한합니다.

- 모든 생성 관계의 `evidence` array에 안정적인 `rule_id`, 정성적 `basis`,
  `runtime_status`, 선택적 저장소 상대 `path`와 line span, 제한된
  `limitations`를 기록합니다. 호환 가능한 consumer를 위해 기존 relation
  triple과 node/edge identity는 유지합니다.
- Versioned `document.quality` contract와 제한된 Java/Python adapter coverage
  matrix를 제공해 snapshot, report, query, offline workbench, read-only MCP 결과가 supported,
  partial, heuristic, runtime-unknown 영역을 구분하도록 제한된 Java/Python
  adapter coverage matrix를 제공합니다. Parse warning이 없다는 사실을 완전한
  coverage의 증거로 취급하지 않습니다.
- 같은 owner의 method 및 인식된 import type을 통한 명시적 `Type.method`
  Java call을 보수적으로
  해석하고, 모호한 candidate는 관계를 만들어내지 않고 생략합니다.
- Expected/prohibited node와 relation, evidence metadata, coverage, 결정론적
  동작을 확인하는 실행 가능한 golden/forbidden ontology quality gate를
  추가합니다. 이 gate는 target repository를 실행하지 않습니다.
- Python standard library 기반 zero-dependency analyzer, 안정적인 RDF
  vocabulary, immutable snapshot, target-code 미실행과 direct-network 차단
  경계, 별도 동의 기반 inferred Ollama sidecar를 유지합니다.

## 0.4.0 - 2026-08-10

- 제품, 정책, 제출, 아키텍처, 참고 및 현지화 문서를 현재 지원하는 범용
  온톨로지 워크플로 중심으로 정리하고 기존 프로젝트 전용 명령, 구현, 테스트,
  평가 사례를 제거했습니다.
- 권한 있는 기존 Java/Spring 또는 Python 코드를 source-level static reverse
  engineering으로 불변 JSON, RDF/Turtle, 계보 및 대화형 오프라인 온톨로지로
  구성하고 갱신·비교하는 사용법을 추가했습니다.
- 공식 Skills 번들에 Windows, macOS, Linux용 선택적 읽기 전용 로컬 MCP 설정
  가이드와 프롬프트를 포함하고, 전체 GitHub 패키지에는 동일 버전의 서버와
  런처를 제공합니다.
- Windows에서 Python 3.9 이상을 실제로 확인하고 MCP stdio를 UTF-8로 고정하며,
  스냅샷·스테이징·릴리스 소스의 링크 및 reparse point를 fail closed 처리합니다.
- 로컬 Ollama 프롬프트의 역할 목록을 정규 스키마와 동기화하고 `Validate` 역할과
  0.3.5의 제한된 결정론적 배치 처리를 유지합니다.

## 0.3.5 - 2026-08-03

- 선택적 로컬 Ollama 보강을 결정적으로 분할하여 각 요청이 최대 후보
  20개와 직렬화된 이식 가능 메타데이터 16 KiB 이하만 포함하도록 했습니다.
- 모델 사고를 비활성화하고 요청별 컨텍스트를 8,192토큰, 응답당 출력 토큰을
  2,048개로 제한하며, 지원되는 로컬 하드웨어에서 제한된 보강이 완료될 수
  있도록 요청당 최대 180초를 허용합니다.
- 모든 배치를 검증한 뒤 하나의 inferred 사이드카를 원자적으로 게시합니다.
  실패하거나 완료되지 않은 부분 실행은 보강 산출물을 남기지 않습니다. 허용된
  역할 vocabulary와 일치하는 제안만 연결하고, 같은 역할의 중복에는 더 낮은
  confidence를 사용하며 역할이 충돌하는 node는 분리합니다.

## 0.3.4 - 2026-08-02

- Java/Spring/Python 분석, snapshot, RDF, lineage, workbench, read-only local MCP 및 선택적 Ollama 기능 설명을 제품, 운영, 안전, 개인정보 보호, 제출, 참조 문서 전반에서 동기화합니다.
- 릴리스 artifact와 추출된 CLI를 결정적으로 검증하는 fail-closed validation을 강화합니다.

## 0.3.3 - 2026-08-02

- 버전 0.3.2를 변경되지 않은 기능 기준선으로 유지하면서 전체 로컬 우선 아키텍처와 단계별 버전 로드맵을 공개합니다.
- 사람이 읽는 모든 제품, 운영, 안전, 정책, 제출, 참고 문서에 영어, 한국어, 일본어, 중국어 간체 진입점과 번역을 추가합니다.
- 영어 라이선스 및 정책 문서를 권위 있는 원문으로 보존하고, 법률 번역을 정보 제공용으로 표시하며, source package에서 문서 언어 parity를 검증합니다.

## 0.3.2 - 2026-08-02

- 추적되는 모든 릴리스 변경에 새 semantic version과 날짜가 적힌 changelog 항목을 요구하고, baseline-aware CI enforcement, 동기화된 metadata, deterministic artifact를 적용합니다.
- 최종 source state에서 plugin의 등록된 self-ontology를 refresh하고 declared 및 validated lineage를 기록하는 release checklist를 추가합니다.
- patch release 전반에서 호환되고 동의를 받은 local-LLM workspace configuration을 보존하면서 malformed 또는 future-version provenance는 거부합니다.

## 0.3.1 - 2026-08-01

- generic 및 record 선언, multi-interface hierarchy, nested import, 검증된 Spring annotation, same-package wildcard shadowing, compact/generic constructor detection, conservative constructor injection, `@Bean` parameter injection에 대한 결정론적 Java 정확도를 개선합니다.
- relative 및 aliased import, internal call, lexical shadowing, nested function, 명시적인 `self`/`cls` call, `src/` layout, comprehension scope, 제한된 AST depth/count, token 기반 pipeline-role classification에 대한 Python 정확도를 개선합니다.
- fail-closed source, graph, impact, output resource limit를 추가합니다.
- 명시적 동의 후 선택적으로 workspace 범위 Ollama enrichment를 추가합니다. 고정 IPv4 loopback만 사용하고, 보고된 cloud/remote marker나 필수 metadata 누락을 거부하고, 제한된 이식 가능 metadata subset을 전송하고, `keep_alive=0`으로 즉시 model unload를 요청하며, observed ontology evidence를 변경하지 않고 create-only `inferred` sidecar를 저장합니다.
- Git revision metadata read와 제한된 MCP response contract를 강화합니다.
- 추출 후 smoke check를 포함하여 release archive에 대한 정확하고 재현 가능한 validation을 추가합니다.
- platform 전반의 text checkout을 정규화하고, file identity, size, mtime guard를 유지하면서 Windows file-change check를 Python 3.12와 호환되게 합니다.

## 0.3.0 - 2026-07-31

- ID 순서 ring graph를 자체 완결형 대화형 ontology workbench로 교체합니다. full-index search, 제한된 relationship lens, guided exploration, 사람이 읽을 수 있는 상세 정보, current-versus-previous snapshot change를 제공합니다.
- CDN, 설치 단계, telemetry, network access 없이 로컬 same-thread layout을 제공하도록 Cytoscape.js 3.34.0과 ELK.js 0.12.0을 vendor하고 integrity pin을 적용합니다.
- core ontology/RDF 1.0 vocabulary를 안정적으로 유지하고 static evidence boundary를 보존합니다. 표시된 관계는 runtime causality를 확립하지 않습니다.

## 0.2.0 - 2026-07-31

- 임의 문자열 literal을 보존하지 않으면서 Java `PolicyLeaf`에서 `RuntimeBranch`로 이어지는 static data-flow edge를 추가합니다.

## 0.1.1 - 2026-07-30

- append 또는 read 전 lineage journal symlink, reparse point, hard link, file-swap race를 거부합니다.
- snapshot manifest에 descriptor 기반의 제한된 source read를 재사용하여 discovery-to-read symlink swap과 oversize growth를 fail closed 처리합니다.
- `O_NOFOLLOW`가 없는 platform을 포함해 보호된 read 전, 중, 후에 file identity와 stable metadata를 검증합니다.
- symlink target, open-time swap, oversize growth, raw-byte manifest hashing에 대한 regression coverage를 추가합니다.

## 0.1.0 - 2026-07-29

- 결정론적 Java/Spring 및 Python static ontology extraction을 추가합니다.
- immutable snapshot, stable refresh fingerprint, staging validation, atomic promotion, last-known-good recovery를 추가합니다.
- RDF 1.1 Turtle export 및 PROV-O-compatible lineage를 추가합니다.
- structural query, bounded impact, snapshot history, diff command를 추가합니다.
- 자체 완결형 offline graph를 추가합니다.
- 등록된 workspace만 대상으로 하는 read-only local MCP tool 7개를 추가합니다.
- privacy, terms, security, threat model, SBOM, reviewer eval, deterministic release packaging을 추가합니다.

일반 파일인 지정된 루트 README·changelog·정책 문서와 docs Markdown의 추가/수정만 있는 문서 갱신은 0.10.0을 유지할 수 있습니다. 문서 변경과 함께 버전 검사기·해당 테스트만 동반할 수 있습니다. 실행 코드·매니페스트·실행 스킬·비 Markdown·삭제·심볼릭 링크·파일 모드 변경은 기존 버전 증가 규칙을 유지합니다.
