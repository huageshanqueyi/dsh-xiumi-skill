# Changelog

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
