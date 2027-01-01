# Changelog

## 1.8.6

- 修复 HTTP 200 下的业务保存拒绝误报成功：保存、修改标题摘要、新建与删除只接受明确业务成功；错误非零退出，编辑恢复文件带基线且采用唯一文件名、POSIX 0600。网络或业务异常时应先只读核验远端，不自动重试。
- `text` 导出增加身份、saved_at、数据路径、全文与每块指纹；`edit` 默认核验同一导出文件，拒绝缺失或过期基线、重复块号和未知富文本。无内容变更保留原始 HTML 且不发 PUT。
- `pull`/恢复文件改为附基线的完整文档 JSON 封装；`push` 默认拒绝旧版本、错误图文或账号。旧裸 JSON 或已过期备份仅在本人核对且明确接受整篇覆盖时用 `--force`；仍拒绝错误身份及最后一次读取后的并发变化。
- 严格检查列表/登录响应的业务状态，修复 `new` 标题参数及参数解析；增加离线写入、竞态和富文本测试，打包后执行同样回归。DSH 安装范围不变，不访问真实账号或稿件。

## 1.8.5

- Windows 新写入的 Cookie/uid 使用当前用户 DPAPI 加密；解密或加密失败时不覆盖原文件，不降级成明文。其他平台继续使用 0600 私有配置，拒绝不安全链接和可由其他用户写入的凭据目录。
- 保留旧 JSON 兼容读取，提供离线 `auth-migrate`；不删除旧脚本目录凭据，迁移后需用户验证会话。明确加密文件不支持跨用户和旧版插件直接使用。
- `list` 自动分页至空页，支持单页、页大小和分页上限；重复数据、格式不符、达到上限均非零退出，不把不完整输出当成完整列表。
- 补充 Windows DPAPI、旧配置兼容、分页及 npm 安装后 Python 回归测试；默认/旧凭据和临时恢复文件显式排除出安装包（合成打包验收）。DSH 安装兼容范围不变，真实宿主 CI 新增 0.4.0-rc.2 和 0.4.1-alpha.1。真实秀米账号不在自动测试范围内。

## 1.8.4

- Allow installation on the bounded DSH 0.4 family from alpha.1 up to but excluding 0.5.0 prereleases, retaining earlier declarations. Future version admission is not future host certification.
- Preserve all six pinned real-host/packed-profile CI cases and exercise the native engine evaluator against admitted/rejected prospective versions.
- Report missing host skill APIs and stop activation when no known cleanup lifecycle exists; preserve optional health-tool behavior. No Xiumi workflow, authentication or draft mutation changes.

## 1.8.3

- Add exact DSH compatibility for 0.4.0-alpha.2, 0.4.0-alpha.3 and 0.4.0-rc.1, retaining the previous declarations.
- Verify the real host and isolated packed-plugin install, health and uninstall on rc.4, rc.5, alpha.1–alpha.3 and 0.4.0-rc.1; add these versions to CI. This does not change the article workflow or authenticate against Xiumi.

## 1.8.2

- Standardize Chinese, English and Japanese README introductions, platform links and installation guidance.
- Align package and DSH plugin-manager descriptions with the Market listing; document offline review, guarded editing and publication boundaries.
- No change to the article workflow, layout scripts, authentication, runtime registration or declared DSH compatibility.

## 1.8.1

- Explicit DSH compatibility for the 0.3 release candidates and 0.4.0-alpha.1 without changing the Xiumi article workflow.
- Test real DSH rc.4, rc.5 and alpha.1 host registration, read-only health, isolated CLI profile tarball installation/removal and absence after removal.
- Run pinned real-host compatibility tests in CI and synchronize package/SKILL metadata and three-language npm installation documentation.
- DSH alpha is a preview; no live Xiumi requests, draft mutations, or desktop UI claims.

## 1.8.0

- Added standalone, browser-local HTML layout check and before/after comparison.
- Skill resources are resolved from the Host-provided base directory rather than assuming a file-skill installation.
- Package/SKILL versions are synchronized; health checks report known installation copies read-only.
- Added Python offline smoke tests, CI matrix and tagged GitHub release packaging.
- Added npm repository metadata, public publish configuration and Japanese documentation to the package.
- Improved local credential handling, read-only authentication checks, redacted errors, and safe browser operation planning. Legacy credentials remain readable.
- No automatic npm publish or live Xiumi modifications as part of tests.
