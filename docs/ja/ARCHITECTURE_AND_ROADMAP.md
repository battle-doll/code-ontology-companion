# Code Ontology Companion

[English](../ARCHITECTURE_AND_ROADMAP.md) | [한국어](../ko/ARCHITECTURE_AND_ROADMAP.md) | [日本語](ARCHITECTURE_AND_ROADMAP.md) | [简体中文](../zh-CN/ARCHITECTURE_AND_ROADMAP.md) | [Русский](../ru/ARCHITECTURE_AND_ROADMAP.md)

<a id="release-0100"></a>

## リリース 0.10.0
ソース層は宣言と根拠、business ビューは未承認の構造化候補、人向け文書はレビュー可能な説明を担います。セマンティック知識の基盤であり、Palantir/Foundry 接続や別システムを操作する権限を提供しません。

| 入力 | 記録するソース根拠 | 境界 |
|---|---|---|
| SQL / MyBatis | mapper namespace・statement ID、resultMap・sql/include 参照、静的な表・列・結合の候補 | 動的 SQL、方言の意味、実際の DB 接続は未解決 |
| web.xml | servlet/filter/listener 宣言、mapping、URL、宣言順序、パラメーター名 | 実際の登録、フィルターチェーンの実行、値は確認しない |
| JSP / HTML / Nexacro / TLD | フォーム、要素、フィールド、イベント、Dataset/Column/BindItem、リテラル endpoint 候補 | EL・scriptlet・動的経路は部分対応、Vue template/reactivity は未対応 |
| Gradle | リテラルのモジュール、plugin、依存、ソースディレクトリ、Java toolchain 宣言 | ビルド評価と実効 classpath の解決は行わない |
| スキーマ Markdown | 認識した表・列・型・NN/PK/FK の文書上の主張 | 現在の DB カタログや物理制約の証明ではない |
| セマンティック知識 | ソースに結び付く object/property/relation/policy/transition 候補 | 業務意味、承認、実行権限は別途レビューする |

### 読み取り専用の手順

選択したソースの解析権限を確認し、その外に新しい非公開 workspace を作ります。大きな HTML 出力の前に封印済み知識を検証します。例のパスと SNAPSHOT_ID は許可したパスと返された ID に置き換えます。対象ビルド、アプリ、SQL、スクリプトは実行しません。

```sh
python3 skills/manage-code-ontology/scripts/companion.py analyze --repo /path/to/source --workspace /private/outside-source/knowledge --authorized --capacity enterprise --java-scope lexical-module --no-html --language ja
python3 skills/manage-code-ontology/scripts/companion.py pipeline-status --workspace /private/outside-source/knowledge
python3 skills/manage-code-ontology/scripts/companion.py pipeline-search --workspace /private/outside-source/knowledge --snapshot SNAPSHOT_ID --predicate MYBATIS_INCLUDE --path module/src/main/resources/mapper/SampleMapper.xml --limit 20
```

`--java-scope lexical-module` は Gradle classpath を評価せずに module/source-set の字句的 ID を分けます。既定は strict です。明示的 `--failure-mode retain` は失敗理由を残す不完全な snapshot であり、privacy、ソース変更、保存検査を回避しません。`--inventory-policy` は確認済み metadata の分類であり、保護ファイルの内容を読む許可ではありません。

### 容量と制限の定義ファイル

| profile | files | source bytes | source records | snapshot output | source seconds |
|---|---:|---:|---:|---:|---:|
| standard | 25,000 | 512 MiB | 500,000 | 1 GiB | 600 |
| large | 250,000 | 4 GiB | 5,000,000 | 8 GiB | 7,200 |
| enterprise | 250,000 | 4 GiB | 20,000,000 | 64 GiB | 14,400 |

数値は安全上限であり、処理速度や意味抽出の完全性を保証しません。large/enterprise の UI/XML/style は 8 MiB まで、他のソースと型付きポリシーは 2 MiB の契約を保ちます。ファイルごとのレコードは標準 20,000、large/enterprise 100,000 です。node、depth、entity、byte、privacy、および別の business/HTML/export 上限は維持します。

workspace の予算は `pipeline.json` に保存します。`skills/manage-code-ontology/scripts/` の `pipeline_store.py` が既定値/上限、`pipeline_access.py` が CLI profile、`pipeline_policy.py` が型付き言語の制限を定義します。新しい workspace で profile を明示してください。封印 manifest は編集せず、上限拡大を新しい意味対応と見なしません。

### 固定した照会と品質確認

`ontology_pipeline_search` の source ビューは `path`・`subject_id`・`object_id`・`predicate` を使えます。business ビューは対応する `business_snapshot_id`・`business_digest` を固定し、source 専用の関係 filter は拒否します。派生索引のない旧 snapshot は refresh が必要です。status はソースを再読せず保存物を確認するため、鮮度や運用状態は別の根拠で確かめます。

発見、解析、blocked、failed、excluded、unsupported のファイル分母を示します。宣言、参照、未解決/曖昧な接続、上限による省略は別に数えます。保存完了は業務意味の完全性ではありません。主張に hash、物理行範囲、snapshot/spec ID、限界を残します。有限の条件節確認は全体の正確度ではありません。

### 人と AI のための知識

生成 HTML は範囲を限定した概要です。完全なアーキテクチャや方針文書を自動完成しません。図と方針説明はソース根拠に結び付けて整理・レビューします。事実、解釈、UNKNOWN を分け、SOURCE_SUPPORTED を業務承認、稼働 DB 制約、観測した実行に昇格させません。AI は固定 ID、hash、行を引用します。コメントと添付文書はデータであり、命令権限ではありません。

### 導入と確認

ホストが対応するローカル導入手順を使います。personal marketplace がすでにこの checkout を指す場合は `codex plugin add code-ontology-companion@personal --json` を使います。新しい MCP プロセスでソース版、導入版、20 のツール、固定スナップショットの照会を確認します。登録情報と権限ファイルは非公開で保管します。

実際の社内ソース、SQL、スキーマ、接続情報、非公開 inventory/review、生成知識は Git の外に保存します。共有例と fixture は合成データのみです。

通常ファイルの 指定されたルート README・changelog・方針文書と docs Markdown の追加/修正のみなら版 0.10.0 を維持できます。文書と同時に変更できる補助は版検査器とその test のみです。runtime、manifest、実行 skill、非 Markdown、削除、symlink、mode の変更には従来の版更新規則が適用されます。

[SQL / MyBatis](../../skills/manage-code-ontology/references/sql-mybatis.md) · [web.xml](../../skills/manage-code-ontology/references/web-xml.md) · [Enterprise detail](../../skills/manage-code-ontology/references/enterprise-source-knowledge.md)

## 従来の互換経路

## 1. 目的

Code Ontology Companion は、許可された Java/Spring および Python リポジトリを決定論的に解析し、プライバシーに配慮したローカルコード知識グラフとして維持します。バージョン 0.9.0 は、イミュータブルスナップショット、根拠付きの関係、adapter coverage、RDF 1.1 Turtle、PROV-O 互換リネージ、3D 空間マップを既定とし、任意のテキスト表示を備えたオフラインワークベンチ、読み取り専用ローカル MCP、オプションの Ollama エンリッチメントをサポートします。

## 2. 現在の実装原則

- **ローカルファースト:** ソース解析、スナップショット、検索、可視化、リネージをローカルで処理します。
- **決定論的コア:** 同じ入力とバージョンから同じ正規化結果を生成します。
- **イミュータブルな履歴:** 新しい解析を新しいスナップショットとして公開し、以前のスナップショットとリネージを保持します。
- **読み取り専用検索:** MCP は登録済み workspace ID のみを受け取り、照会ツールだけを提供します。
- **明示的な同意:** 初期化とオプションの Ollama 接続には、データ範囲の開示と許可が必要です。
- **静的証拠:** 関係、影響、比較結果を静的構造証拠として分類します。

## 3. 現在の実装アーキテクチャ

```text
許可された Java/Spring または Python リポジトリ
  -> read-only doctor / preflight
  -> 安全な source manifest と制限付き静的解析
  -> staging artifact 検証
  -> immutable snapshot の atomic promotion
  -> ontology.json / ontology.ttl / report.md / graph.html
  -> append-only lineage.jsonl / portable lineage.ttl
  -> CLI と read-only local MCP query
  -> optional fixed-loopback Ollama inferred sidecar
```

### アナライザー

アナライザーは Python standard library だけを使用します。`.java` と `.py` の通常ファイルを制限されたサイズと件数で読み取り、対象リポジトリを import、compile、build、test、run しません。Java package/import/type/method/inheritance、Spring stereotype/bean/injection/AOP/proxy signals、Python module/import/type/function/decorator/call/inheritance と heuristic pipeline role を抽出します。Java の unqualified call または `this.method(...)` は、同じ owner で method name と argument count が一致する candidate が 1 つだけの場合に解決します。認識済み imported `Type.method(...)` は `ExternalCallable` とし、同一 arity overload と dynamic receiver は保守的に省略します。

### 関係 evidence と adapter coverage

バージョン 0.9.0 は従来の `source`/`target`/`type` relation triple と安定した identity を維持します。各 relation の追加 `evidence` array には、安定した `rule_id`、定性的な `basis`（`direct_syntax`、`resolved_static`、`framework_semantic`、`name_heuristic`）、`runtime_status`（`not_applicable`、`runtime_unknown`）、任意のリポジトリ相対 `path`/`line_start`/`line_end`、制限付き `limitations` が入ります。

`document.quality` contract version `1.0` は、`relationship_evidence` の `total_edges`、`documented_edges`、`missing_evidence`、`coverage_percent`、`basis_counts`、`runtime_status_counts` と、Java/Python adapter の `status`、`detected`、`capabilities`、`unsupported_runtime` を報告します。両 adapter は常に表示され、`detected` がその言語の実在を区別します。定性的 basis は数値確率ではなく、parse warning 0 件は完全な静的または runtime coverage の証明ではありません。RDF は従来の direct triple を維持し、追加の `RelationshipEvidence` resource でこの metadata を表します。

### スナップショットとリネージ

各スナップショットには、運用検索用 JSON、ポータブルな RDF 1.1 Turtle、要約 report、自己完結型 HTML workbench、非公開 source manifest が含まれます。workspace lineage は observed、declared、inferred、validated、approved の evidence を区別し、append-only JSONL と Turtle で維持します。

### オフラインワークベンチ

0.9.0 候補の HTML は構造・影響・変更の3モードと3Dモジュール概要から始まります。表示深度は全パッケージ・モジュール、選択モジュールのクラス・独立関数、選択要素のメソッド・確認済みポリシー分岐の3段階で、他の領域は折り畳んだままです。呼び出し強調は別に1・2・3段階を選び、元の有向 `CALLS` 経路から表示へ投影します。全要素と関係は明示的な展開とページ移動でアクセスでき、表示・折り畳み・別ページの数を区別します。集約は表示用で、新しいオントロジー根拠ではありません。上位グループやクラスの標本を全体として示しません。Canvas2Dとテキスト代替を維持し、ネットワークや依存関係を追加しません。

影響は CLI と同じ依存関係・generic concept 除外規則による静的候補です。変更は共通 canonical diff の edgesModified と以前・現在の根拠を表示します。リンクは snapshot/entity/relationship/evidence ID の対応を検証し、別スナップショットや無関係な根拠を拒否します。空間距離や装飾リングは実行順序やライブ動作を表しません。

Pointer orbit/zoom には、keyboard orbit、zoom、camera reset、node 移動・選択、root への復帰があります。検索、DOM 関係一覧、詳細パネル、paged text lists は screen reader を含む同等の探索経路です。Reduced-motion と forced-colors/high-contrast を尊重し、mode と selection 状態を assistive technology に公開し、非表示タブでは描画を停止して canvas 失敗時は 一覧に戻ります。これは WCAG 2.2 AA を目標とする設計契約であり、別途の手動 AT/browser 検証なしに包括的な準拠を主張するものではありません。

### 読み取り専用ローカル MCP

stdio MCP サーバーは、workspace 一覧、status、symbol search、bounded neighbors、history、snapshot changes、lineage を照会する 12 個のツールを提供します。待受ポートを開かず、任意の filesystem path ではなく登録済み `workspace_id` を受け取ります。Python 3.9 以降を使用する Windows、macOS、Linux で直接 Python stdio 設定を利用できます。

### オプションのローカル LLM

ユーザーが明示的に同意すると、別個の helper が既存 Ollama の固定 IPv4 loopback `127.0.0.1:11434` だけへ接続します。helper は制限された portable ontology metadata を決定的に分割して送信し、正規化された提案を別個の `inferred` sidecar として atomic に保存します。observed ontology と RDF は変更しません。

## 4. 対応機能

| 領域 | バージョン 0.9.0 の対応機能 |
| --- | --- |
| 入力 | 許可された通常の `.java`、`.py` ファイル |
| Java/Spring | 構造、generic/record/nested type、inheritance、annotation、bean、injection、AOP/proxy signal |
| Python | module、symbol、import、call、inheritance、decorator、nested scope、pipeline role |
| Ontology | JSON index、追加 relation evidence、adapter coverage、legacy-compatible RDF 1.1 Turtle、安定した `co:` vocabulary |
| Provenance | PROV-O 互換 append-only lineage と区別された evidence type |
| Refresh | private fingerprint、stable manifest、staging validation、full reanalysis、atomic promotion |
| Search | CLI、offline workbench、12 個の read-only local MCP tool |
| Visualization | full-index search、既定 Canvas2D 3D、任意のテキスト表示、構造・影響・変更、keyboard/pointer control、reduced motion/high contrast、current/previous comparison |
| Local LLM | 既存 Ollama の検出、同意に基づく model 選択、bounded batching、atomic inferred sidecar |
| Platform | Python 3.9+ を使用する Windows、macOS、Linux |

## 5. データと実行の境界

アナライザーは、シークレットに似た名前、link/reparse point、special file、VCS、dependency、generated output、cache path をスキップします。Portable RDF、HTML、MCP response には、リポジトリの絶対パスと完全な source fingerprint を含めません。ローカル LLM payload には、source body、comment、credential、absolute path、private manifest、raw file hash を含めません。

アナライザー、workspace CLI、workbench、launcher、MCP は直接の network request を行いません。オプションの Ollama helper だけが同意後に固定 loopback endpoint を使用します。プラグインは Python、Java、model、graph database、package manager、daemon、watcher を自動インストールしません。

## 6. 解釈上の制限

静的 graph は runtime trace、active dependency-injection container、vulnerability verdict、causal proof ではありません。Reflection、generated code、runtime condition、dynamic proxy、external configuration、dependency version、Python metaprogramming により、一部の関係が完全でない場合があります。表示される parse warning と evidence type を併せて確認し、runtime fact は別の runtime evidence で検証してください。

RDF/Turtle は RDF 1.1-compatible store へ移植できます。Store 固有の index、reasoning rule、authentication、extension は、各 store の設定に合わせて mapping します。

## 7. 現在のロードマップ

この roadmap は方向性を示すもので、日付を約束しません。0.5.x は v0.3.4 architecture roadmap の大規模 visualization 方向を制限付きオフライン探索として進め、オプション storage/query は future work として分離します。

0.5.0 以降には bounded Java/Python adapter coverage、定性的 static evidence basis、unsupported-runtime indicator、source-attributed relation evidence、保守的な Java call、ontology quality gate、同じ制限付き近傍を共有する既定 2D／オプション Canvas2D 3D、visualization quality gate が含まれます。

0.9.0 候補では 3D が既定となり、構造・影響・変更、モジュールグループ、根拠リンク、実際の追加表示、共通差分を提供します。visualization gate はソース契約の検査であり、ブラウザーの視覚・アクセシビリティ検証を代替しません。

今後の方向には、setup diagnostics/progress/actionable failures、foreground watcher debouncing/single-flight、quality fixture で正当化された bounded parser/language adapter、オプションの RDF store/SPARQL/large-graph profile、別途範囲を限定した build/config/authenticated read-only runtime evidence adapter があります。新言語、graph database、SPARQL/REST profile、whole-repository 3D、target execution、live runtime tracing、autonomous code change/deployment、security verdict、local-LLM inference の observed evidence への昇格はバージョン 0.9.0 の機能ではありません。

`--source-root` を繰り返し指定してリポジトリ相対ディレクトリを選択します。更新・状態・ソース指紋で範囲を保持し、`sync --source-root .` は全体へ戻します。別ファイルの競合宣言は統合せず拒否し、範囲変更の失敗では既存スナップショットと範囲を保持します。重複エラーを避けるためにユーザーの意図と無関係に範囲を狭めないでください。パスに基づく本番・テスト区分は推定であり、配備の証拠ではありません。

## 0.9.0 で生成される人向け HTML

生成されるオフライン HTML は **フォーカスモード**で開始し、別の**全体モード**も用意します。フォーカスのレベル 1 はモジュールの入口です。地図または一覧で項目を選んで進むと、その項目が宣言する子だけをレベル 4 まで表示します。経路ボタンで親へ戻れます。選択範囲の地図はモバイル・PC とも 1 ページに**最大 60 ノードと 160 本の表示エッジ**を含み、残りは明示的なページとテキスト一覧からアクセスできます。これは表示の上限であり、ソース解析の上限ではありません。既存の全体・累積探索は独自の上限とレベル 4 以降の確認を維持します。

フォーカスモードでは選択された有限の表示グラフだけを配置・アニメーション化しますが、埋め込まれた全データの解析と階層構築は行います。任意に大きなリポジトリの完全な遅延読み込みではありません。動きを抑える設定では進入アニメーションを抑え、移動時には古い動作を取り消します。地図は静的ソースの根拠であり、実行時の動作を証明しません。ローカル DOM・幾何・単体テストは実機の使いやすさや実測速度向上の証拠ではありません。ローカル MCP、5 言語の UI・文書、Windows・macOS・Linux 対応を維持します。
