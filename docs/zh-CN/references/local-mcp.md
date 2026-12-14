# 可选只读本地 MCP

> 0.9.0新增磁盘分区流水线、已封存策略知识和默认仅所有者访问控制。1.0.3完整包共有**24个只读MCP工具（既有12个＋流水线12个）**。下文未明确指出流水线命令时描述既有兼容流程；新多语言与策略工作区请使用实现指南。 [0.9.0](https://github.com/battle-doll/code-ontology-companion/blob/main/docs/zh-CN/PIPELINE_0_9_0.md)

[English](../../../skills/manage-code-ontology/references/local-mcp.md) | [한국어](../../ko/references/local-mcp.md) | [日本語](../../ja/references/local-mcp.md) | [简体中文](local-mcp.md)

Code Ontology Companion complete package 包含一个本地 stdio MCP server，用于查询通过 Companion CLI 明确初始化的工作区。它不开放监听端口，只接受已注册的工作区 ID，而不接受任意 filesystem path；它仅提供只读、幂等工具。它不会初始化或刷新工作区、追加血缘、修改目标代码、安装软件、上传数据或调用可选本地 LLM 增强。

## Claude Code · [MCP](https://code.claude.com/docs/en/mcp)

使用完整包，将路径替换为实际绝对路径，只运行适用于本机的命令。

**macOS / Linux**

```sh
claude mcp add --transport stdio --scope local code-ontology-companion -- node "/absolute/path/to/code-ontology-companion/mcp/launcher.mjs"
```

**Windows · PowerShell**

```powershell
claude mcp add --transport stdio --scope local code-ontology-companion -- node "C:\absolute\path\to\code-ontology-companion\mcp\launcher.mjs"
```

默认 auto 显示管道工具，有可访问的旧版工作区时再添加旧工具。设置服务器环境变量 CODE_ONTOLOGY_MCP_PROFILE 即可选择。full 包含输出模式。可用 --label 覆盖默认的源码目录名。

`CODE_ONTOLOGY_MCP_PROFILE` → `auto` (13 / 24), `pipeline` (13), `policy` (5), `full` (24).

## 包边界

官方 Skills bundle 提供此 configuration workflow、确定性 analyzer 和可选本地 LLM helper。相同版本的 complete GitHub package 通过以下 file tree 提供 local server：

```text
code-ontology-companion/
  mcp/server.py
  skills/manage-code-ontology/scripts/companion.py
  skills/manage-code-ontology/scripts/code_ontology_core.py
```

请从项目的 [GitHub Releases](https://github.com/battle-doll/code-ontology-companion/releases) 页面使用同版本 complete package，并在配置前核对已发布的 checksum。让 server 与内置 script 保持在一起；不要混用不同版本，也不要静默下载或安装任何软件。

## 前提条件

1. 使用 Python 3.9 或更新版本。
2. 通过 Companion CLI 初始化至少一个已获授权的仓库。初始化会生成并注册一个随机工作区 ID。
3. 确认 complete package 中的 `mcp/server.py` 及其内置 Companion 脚本都是普通文件。不要使用目标仓库中同名文件。
4. 仅在用户请求时配置 MCP。在编辑 Codex 配置前，展示准确的 Python 和 server 路径，并保留无关条目。
5. 如果 complete plugin package 的 `.mcp.json` 已成功加载，不要添加重复的手动 server 条目。

## macOS

在不更改计算机的情况下解析并检查 Python：

```bash
command -v python3
python3 --version
```

在 `~/.codex/config.toml` 中填写已解析 interpreter 和 complete-package server 的绝对路径：

```toml
[mcp_servers."code-ontology-companion-local"]
command = "/absolute/path/to/python3"
args = ["/absolute/path/to/complete-code-ontology-companion/mcp/server.py"]
startup_timeout_sec = 30
enabled = true
```

## Linux

解析发行版已有的 Python 3 interpreter，并确认其版本不低于 3.9：

```bash
command -v python3
python3 --version
```

在 `~/.codex/config.toml` 中使用其绝对路径和已解压 complete package 中的 server：

```toml
[mcp_servers."code-ontology-companion-local"]
command = "/absolute/path/to/python3"
args = ["/absolute/path/to/complete-code-ontology-companion/mcp/server.py"]
startup_timeout_sec = 30
enabled = true
```

## Windows

在不安装新软件的情况下解析现有 Python interpreter：

```powershell
py -3 --version
py -3 -c "import sys; print(sys.executable)"
```

在 `%USERPROFILE%\.codex\config.toml` 中使用输出的 interpreter 绝对路径和 TOML literal string：

```toml
[mcp_servers."code-ontology-companion-local"]
command = 'C:\absolute\path\to\python.exe'
args = ['C:\absolute\path\to\complete-code-ontology-companion\mcp\server.py']
startup_timeout_sec = 30
enabled = true
```

如果 Python launcher 不可用，请使用另一个已经安装并明确验证的 Python 3.9+ executable。Companion 不安装 Python。

## 在全新 Codex process 中验证

添加或修改 MCP 条目后，完整启动一个全新的 Codex process。正在运行的 process 可能保留旧 server version 或 tool list。

1. 不带参数调用 `ontology_list_workspaces`。
2. 选择返回的工作区 `id`。
3. 使用 `{"workspace_id":"<id>"}` 调用 `ontology_status`。
4. Search、neighbors、history、changes 和 lineage 使用相同的 snake-case `workspace_id`。不要使用 `workspaceId`，也不要传入 filesystem path。

十二个工具均为只读：

- `ontology_list_workspaces`
- `ontology_status`
- `ontology_search`
- `ontology_neighbors`
- `ontology_history`
- `ontology_changes`
- `ontology_lineage`
- `ontology_large_modules`
- `ontology_large_search`
- `ontology_large_neighbors`
- `ontology_evidence_bundle`
- `ontology_evidence_pack`

每个工具都声明 `readOnlyHint: true`、`destructiveHint: false`、`openWorldHint: false` 和 `idempotentHint: true`。初始化、刷新、血缘记录、删除、安装、上传和任意路径访问都不是 MCP 操作；需要获授权的写入时，请使用明确的 Companion CLI 工作流。

## 故障排除

- 如果无法运行 `node ./mcp/launcher.mjs` 且没有 `node`，请使用上面的 direct Python stdio 配置，而不是安装 Node。
- 如果工具缺失或报告旧版本，请完整启动新的 Codex process，并确认配置路径指向单个版本一致的 complete package。
- 如果工作区 ID 未知，请使用初始化该工作区的同一 OS 用户列出已注册工作区。不要用路径替代 ID。
- 如果启动失败，请先只运行 Python 版本和普通文件检查。排查时不要执行目标代码，也不要削弱工作区、链接、权限或输出保护。

## 0.9.0 检索契约

`ontology_list_workspaces` 使用 `mode: "large"` 标识大型父工作区。`ontology_large_modules` 使用已注册 `workspace_id`、可选 `catalog_snapshot_id`、搜索词及分页范围。`ontology_large_search` 要求准确 `module_roots` 和 `term`；`ontology_large_neighbors` 要求一个 `module_root` 与 `symbol`，仅查询单模块。请检查实际公开的输入模式。

仅适用于普通工作区的 `ontology_evidence_bundle` 接受 `workspace_id`、可选 `snapshot_id` 及1–8个 `requests`。每项有唯一 `id`、`operation: "search"` 或 `"neighbors"` 及该操作输入。开始时固定一次快照；各项为 `ok/error`，整体为 `ok/partial`。最多200个结果，规范结构JSON不超过262144 UTF-8 byte；超大项返回安全错误。重复协议文本及wire byte不属于此预算。不能把失败项当作成功答复，不要混用目录ID与普通快照ID。

## 0.9.0

[0.9.0 工作流程、紧凑证据与恢复](v090-workflow.md)
