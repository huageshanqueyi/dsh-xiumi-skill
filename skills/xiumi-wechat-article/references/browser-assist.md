# 浏览器辅助入口

接口读写只用于已有文本块；新增小节、图片、分栏及封面仍依赖真实编辑器界面。界面历史实测步骤见 [xiumi-workflow.md](xiumi-workflow.md)，不能保证站点更新后的 DOM 选择器。

使用安装包技能目录中的脚本（从项目根目录示例）：

    python skills/xiumi-wechat-article/scripts/xiumi_browser.py section
    python skills/xiumi-wechat-article/scripts/xiumi_browser.py image
    python skills/xiumi-wechat-article/scripts/xiumi_browser.py columns
    python skills/xiumi-wechat-article/scripts/xiumi_browser.py cover --open

脚本在普通模式只输出步骤，附加 `--open` 才打开秀米首页。它不会读取 Cookie、登录、导航到用户文章、点击保存或改变稿件。具备浏览器操作工具的宿主可以按计划逐步观察与操作真实页面；保存前应明确核对目标文章、预览及变更。没有经过真实登录页面验证的浏览器选择器不应冒充自动化。

## 登录安全

用本地交互终端执行同一技能目录的 `xiumi_cli.py login`；Cookie 输入不回显，新凭据先进行只读验证，验证失败不会覆盖旧凭据。用 `xiumi_cli.py auth-check` 独立检查会话，正常结果不会打印文章信息。

凭据默认保存在 `~/.dsh/xiumi.json`，可通过 `XIUMI_CONFIG` 指定自有文件。Windows 新写入通过当前用户 DPAPI 加密；macOS / Linux 限制为当前用户所有、0600 的本地 JSON（未加密）。旧文件仍可读取，用户本地执行 `auth-migrate` 可离线迁移，旧位置不自动删除。不要把配置放入公开仓库、同步盘或日志。
