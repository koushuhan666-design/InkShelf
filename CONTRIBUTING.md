# 贡献指南 · Contributing

欢迎使用中文或英文反馈。先搜索已有 Issue。报告问题时请说明 macOS、芯片、版本、格式、最少操作步骤以及预期和实际结果。优先用自动生成的样书复现。请勿附上书籍、封面、邮箱、登录信息、完整本机路径或服务地址。涉及隐私或安全的问题请按 [SECURITY.md](SECURITY.md) 处理。

## 在本机验证

1. 按 [README](README.md) 安装工具，从主分支建立独立分支。
2. 修改 `src/` 中的源文件。Swift 负责窗口和钥匙串，`server.py` 管理本机服务，`vault.py` 负责加密读写，`works.js` 和 `reader.js` 分别管理作品和阅读器。
3. 执行 `bash build.sh` 后执行 `bash scripts/test.sh`。修改代码后请重新构建，测试使用应用包中的代码。集成测试使用临时目录、虚构图册和模拟外部服务，不需要登录或发送真实邮件。
4. UI 改动请手测空书架、两个分类、键盘操作和最小窗口。文件读写改动请覆盖断盘、错误密钥、重复文件和失败清理。升级依赖时请同步核对锁文件的哈希和上游许可。
5. 每个 PR 聚焦一个目标，写明改动理由、验证方式和已知局限。先运行 `/opt/homebrew/opt/python@3.12/bin/python3.12 scripts/check_release.py`，再核对 `git diff --cached --stat`，避免提交应用包、下载的依赖、模型、私有书库或账号数据。

请确认有权提交这些改动，并同意按项目的 AGPL-3.0-only 许可提供原创贡献。新增第三方材料须列明出处、许可和修改情况。遵守[行为准则](CODE_OF_CONDUCT.md)。

## English

Open a focused issue or pull request in English or Chinese. Reproduce problems with generated samples and redact personal information. Build with `bash build.sh`, then run `bash scripts/test.sh`. Include test results and limitations. Do not submit real books, credentials, app bundles or downloaded dependencies. Contribute only work you are authorized to license under AGPL-3.0-only. Document third-party licenses and follow the code of conduct.
