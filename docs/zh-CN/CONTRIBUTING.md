# 贡献指南

[English](../../CONTRIBUTING.md) | [한국어](../ko/CONTRIBUTING.md) | [日本語](../ja/CONTRIBUTING.md) | [简体中文](CONTRIBUTING.md) | [Русский](../ru/CONTRIBUTING.md)

贡献必须保留确定性、本地优先和最小权限的默认设置。

## 文档本地化

对任何面向用户文档的变更，都必须在同一次变更中更新对应的英语、韩语、日语、简体中文和俄语文档。提交前运行 `python3 scripts/validate_documentation.py`。隐私、条款、商标、notice 和第三方声明材料的译文仅供参考，并且必须保留共享的英文权威标记。不得翻译或替换 `LICENSE` 或随附依赖项的许可证文本。

提出变更前：

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_package.py
```

## 版本与发布记录

Enterprise 源码版本为0.10.0。发布变更需要新的 A.B.C 和带日期的 `CHANGELOG.md` 条目；A表示不同产品，B表示同一产品的大规模变更，C表示部分改进或修正。指定根文档和 `docs/**/*.md` 的普通文件新增或编辑可保留版本。只有 `scripts/validate_version_bump.py` 和 `tests/test_version_bump.py` 可随文档更新一同免于升版。运行代码、manifest、可执行技能/指令、非Markdown、删除、符号链接和模式变更仍须升版。CI将PR与基准、main push与上一revision比较。仅固定的历史未发布0.9.0基准对应0.8.2；禁止任意降版或改写已发布标签、提交哈希和归档历史。

发布版本前：

1. 同步插件 manifest、运行时常量、SBOM、评估元数据、发布验证器、CI 制品路径、测试和当前版本文档中的版本。
2. 在最终源代码状态上运行完整测试套件和软件包验证器。
3. 将两个确定性发布 profile 各重新构建并验证两次，确认其字节和 checksum 一致。
4. 根据最终提交的源代码状态刷新已注册的自本体，并向其血缘追加 declared 的版本政策事件和 validated 的发布证据事件。
5. 仅在最终 commit 和所需 CI 检查完成后创建发布 tag。绝不移动或替换已发布的 release tag。

只能使用合成 fixture。不得提交私有仓库、第三方源代码摘录、凭据、真实项目本体制品、模型权重或复制的专有 schema。

添加网络访问、目标代码执行、软件包安装、认证、遥测、持久服务、hook、可写 MCP、外部数据库或自动模型下载的变更，需要独立设计，并更新隐私、安全、威胁模型、测试、SBOM 和提交审查。

提交贡献即表示您声明自己有权依据 Apache-2.0 许可该作品。

## 0.9.0 隐私控制与发布证据

配置的私有HMAC-SHA256资料可在公开源码不含实名或个人邮件原文的情况下，拒绝受支持生成产物与读取结果中的指定标识。含密钥与指纹的配置本身仍是私有资料，保存在受保护源码及输出根之外，不作为公开产物。缺少可选配置不能确认实名保护。有界文本与编码检查不覆盖全部未知姓名、任意二进制或图片元数据、第三方输出；POSIX检查不认证Windows ACL。

公开PR前需要实际GitHub账户邮箱保护的最新可信确认记录，并审计全部选定源码与服务生成commit ref。本地git设置、手动声明、合成测试和仅HEAD检查不能替代。保留ref泄露在服务确认移除之前仍未解决。公开开发者身份可能显示battle-doll之外个人信息时，官方上传、提交和发布使用HOLD。不创建身份上传功能、telemetry或额外HTML报告。

参见[隐私操作](PRIVACY_OPERATIONS.md)。测试、服务确认、上传、提交、批准和发布分别作为证据。

[适用范围与本地安装](ARCHITECTURE_AND_ROADMAP.md#release-0100).
