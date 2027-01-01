# 墨架 · Windows x64 预览版

本版基于墨架社区版 2.1.17，面向 Windows 10 22H2 和 Windows 11 的 x64 电脑。安装程序在 macOS 上交叉编译，已通过 Windows 自动构建与自检。请先试用样书，暂时保留原书库和备份。

## 2.1.17 图片文件夹导入

在「加入书架」多选图片或点「选择图片文件夹」。子目录用于分章，页码按文件名数字排序。确认前请检查章节数和图片顺序。本次新增的文件选择与拖放仍待 Windows 桌面实测。

## 2.1.16 已通过 Windows 11 x64 基础实机验收

2027 年 1 月 1 日，使用 GitHub 原始安装包在 Windows 11 x64（Build 26300）上完成安装、启动、导入、阅读、选章合并和成品回读。《山野之间》两话合成的 EPUB 共 8 页，包含导航目录，独立 EPUBCheck 校验通过。

本次未覆盖 Windows 10、超过 200 MB 的文件压缩、长篇批量转换、GPU 超分、拼页接缝人工核对、跨平台迁移及实际 Kindle 邮件投递。详见[实机验收记录](../docs/windows-2.1.16.md)。

## 从旧版升级

先退出旧版，保留书库和凭据，运行新版安装程序。安装程序会在替换前进行自检。墨架支持深色模式、黑版与透亮版、章节重命名和删除、整部作品删除与恢复。整部删除保留磁盘文件，可在书架底部恢复。单独删除成品会删除对应的 EPUB，无法撤销。详见[使用手册](../docs/guide.md)。

## 安装和试读

1. 在 Windows 上运行 **InkShelf-Setup-x64.exe**。这是未签名预览版。请核对来源及文件校验值，遇到安全拦截请停止安装。无需关闭安全软件。
2. 预留约 1.5 GB 可用空间。安装到当前用户的应用文件夹，创建桌面快捷方式。安装程序自带 Python、EPUBCheck 所需 Java、阅读与图像处理依赖、超分模型和虚构样书。系统需要 .NET Framework 4.8、[Microsoft Edge WebView2 运行时](https://developer.microsoft.com/en-us/microsoft-edge/webview2/) 和 [Microsoft Visual C++ x64 运行库](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170)。
3. 安装程序在临时目录检查书架、中文转换、图像读写、CPU 超分、加密阅读和 EPUB 校验。未通过会停止安装。通过后，首次使用可点「打开墨架」。如需迁入已有书库，请在第一次启动前点「迁入已有书库」。
4. 点击「显示样书」，选择「山野之间」，勾选章节试做 EPUB。测试不需要邮箱或 AI。可按 Ctrl+O 临时打开漫画，按 Ctrl+, 进入设置，阅读时按 F 切换全屏。Ctrl+R 回到普通书架。
5. 在「存储位置」选择本机、同步文件夹或已映射的网络驱动器。同步文件应先下载到本机。不要让两台电脑同时改同一书库，网络驱动器上的访问权限由系统控制。

## 加密和迁移

密钥、SMTP 授权码和云端 AI 密钥由当前账户的 Windows 凭据管理器保管。能够使用该 Windows 账户的人也能打开书库。秘密书架加密导入副本和成品，原件、普通书架和已发邮件仍可能直接可读。AI 与联网查询默认关闭。确认使用外部识图时，普通书架可自动发送第一页，秘密书架要求每次确认。

在 Windows 11 上使用已配置的 Windows Hello 查看书库密钥，30 秒后或切出窗口即隐藏。验证不可用时不显示密钥。Windows 10 可使用加密迁移包备份。请勿向任何人发送密钥、口令或书库索引。

迁移是一次性的书库搬迁。两台电脑的索引各自独立，进度、修改和新增章节不会自动合并。仅迁移自己可信的墨架社区版书库。请保留原件，优先使用独立副本。

- **从已有 Mac 版直接迁入**。在原版墨架设置中通过身份验证查看书库密钥，妥善离线保管。退出墨架。复制原社区版数据目录中的 catalog.ink 和每个存储目录的完整副本，包括本机书库、.inkshelf-id、.sealed 等隐藏文件。Mac 社区版数据目录为 ~/Library/Application Support/InkShelfCommunity/。仅在目标电脑本机输入密钥，勿把密钥与书库一起放上网盘。
- **也可使用迁移包**。在安装目录打开 PowerShell，退出墨架后运行下面的导出命令。使用独立长口令保护迁移包。它只包含密钥和加密索引，仍须复制上面提到的书库目录。邮箱、模型凭据、缓存及样书生成的成品不迁移。
- **在新电脑上恢复**。在安装结束时选择「迁入已有书库」，或在首次打开之前运行下方导入命令。填入迁移包路径和口令，或原始 catalog.ink 路径和 64 位十六进制密钥。按提示逐个填入包含 .inkshelf-id 的文件夹路径。会校验每本原稿，网络盘可能较慢。目标已有书库或存在不同的密钥时停止，不会合并或覆盖。请勿为迁移删除任何凭据或旧书库。

在 Windows 的 PowerShell 中按需运行其中一条命令，路径外层引号仅用于命令，不属于文件名。

~~~powershell
cd "$env:LOCALAPPDATA\Programs\InkShelf\WindowsPreview"
.\python\python.exe -I -B -X utf8 .\app\transfer.py export
.\python\python.exe -I -B -X utf8 .\app\transfer.py import
~~~

从本版源码重新构建的 Mac 应用也包含迁移工具。退出应用后在源码根目录选择 export 或 import 操作，Mac 导出时需要先在 App 验证身份并查看密钥。

~~~bash
/opt/homebrew/opt/python@3.12/bin/python3.12 -IB "build/墨架.app/Contents/Resources/transfer.py" export
~~~

## 超分、投递和本地 AI

- 实时超分默认关闭。Anime4K 在 Windows 上使用 CPU，可提前处理。具备 Vulkan 驱动的显卡可尝试 OpenComic 快速或均衡模型。实际兼容性和速度取决于驱动、显存和图像尺寸。无法调用显卡去网纹时，改用 CPU 去纹。显卡超分失败时保留原图，可手动切换 Anime4K。
- 先选少量页面查看效果，再决定是否提前超分。加密页面缓存保留在本机。同一原稿的缓存可用于阅读和制作。
- 发送设置和制作流程与 Mac 版共用。亚马逊收藏夹归档保持停用。发送邮件会生成可直接阅读的副本。
- LM Studio 和视觉模型由用户另行安装。默认检查用户目录里的 .lmstudio\bin\lms.exe。找不到命令行程序时，可自行启动本机兼容服务，在设置里选地址、端口并刷新模型列表。

## 排查与卸载

安装或启动失败时先检查系统运行库。安装后可在同一 PowerShell 目录运行自检。它不会调用收费 AI 或发送邮件。出现异常时请勿分享完整路径、终端截图或密钥。

~~~powershell
.\python\python.exe -I -B -X utf8 .\app\selfcheck.py
~~~

程序目录为 %LOCALAPPDATA%\Programs\InkShelf\WindowsPreview。升级时旧版程序目录会在同级保留为 stage-*.old。退出应用后，可移除桌面快捷方式和不再使用的程序目录。个人书库索引位于 %LOCALAPPDATA%\InkShelfCommunity，书库和凭据不随程序删除。请先备份，密钥丢失可能导致加密书库不可恢复。

## 源码构建

准备 Python 3.12 或更新版本、Pillow、curl 和 .NET 8 运行时。使用包含中文字体的环境生成样书。运行以下命令。首次构建从 Python.org、PyPI、NuGet、npm 和 GitHub 下载依赖并校验 SHA-256。安装包生成在 build/windows 下。

~~~powershell
python windows/build.py
~~~

Windows 版使用 Microsoft WebView2 SDK 1.0.3537.50、Python 3.14.11 嵌入式运行时、PyMuPDF 1.27.2.3、OpenComic 的 Windows x64 推理程序与 V4 去纹及 V3 超分模型。具体依赖见 wheels.json 和构建脚本。上游许可见 WebView2-LICENSE.txt、WebView2-NOTICE.txt、python/LICENSE.txt、app/packages 下各发行包的许可文件、app/opencomic 和 THIRD_PARTY.md。源码按 AGPL-3.0-only 提供。安装包继续以未签名的预览版提供。
