# 隐私与备份 · Privacy

## Windows 2.1.29 的本机安装记录

安装器将程序路径、版本和卸载命令登记在当前用户的 Windows 注册表中，供系统卸载和下次安装使用。变更位置不会搬迁漫画、索引或密钥。卸载后仍会保留个人数据及其他版本。安装目录和卸载记录无需发送到网络。

## Windows 2.1.28 文件选择

从秘密书架或向秘密书架添加文件时，系统文件选择器使主窗口失焦后，墨架会遮住书架和导入框，暂存当前选择。返回后继续核对。系统选择器中的文件名仍由 Windows 显示。取消选取不会提交文件，关闭导入框会丢弃当前选择。直接使用 Ctrl+R 仍可退出秘密书架。

本版的[制作工作台](docs/guide.md)支持修正拼页、清透预设和多版本选择。公开的 2.1.17 安装包尚未包含这些功能。新增功能尚待 Windows 桌面实测。

墨架没有项目方账户、广告或内置遥测。初次打开时使用本机普通书架，更多服务由使用者按需操作。应用启动一个仅监听本机回环地址的服务，使用随机端口和会话路径。请勿分享完整网址、控制台输出或浏览器会话。

## 平台差异

以下路径和钥匙串说明适用于 macOS。Windows 预览版使用当前用户的 LocalAppData 和 Windows 凭据管理器。参阅 [Windows 隐私与迁移说明](windows/README.md)。迁移包包含受口令保护的密钥和索引，仍需单独备份漫画目录。

## 文件和访问范围

| 位置 | 内容和访问方式 |
| --- | --- |
| `~/Library/Application Support/InkShelfCommunity/` | 书目、进度和阅读制作偏好保存在加密的 `catalog.ink` 中。还可能包含本机书库、缓存、地址配置和旧版本留下的独立 Edge 配置 |
| 所选目录下的「墨架书库」 | 普通书架的原稿、封面和 EPUB 可能直接可读。导入「秘密书架」的文件副本使用 AES-256-GCM 分块加密，使用不含书名的文件名。文件大小、数量、变更时间仍可能可见 |
| macOS 钥匙串 | 本机生成的书库密钥和可选的邮箱凭据、识图 API 密钥。墨架不把书库密钥同步到外置书库。使用系统的钥匙串访问控制 |
| 本机数据目录内的 `reading-sr/` | 两个书架的提前超分和实时超分结果都加密保存在本机，退出后保留。移出书籍后可在「存储位置 → 清理超分」统一清理 |
| 本机临时目录 | 处理中可能产生可读页面和 EPUB。正常完成会清理制作目录，启动时清理遗留的墨架临时任务目录。2.1.1 起，去纹缓存随本次任务清理。早期缓存可在「存储位置」中手动清理 |

封面模糊仅减少旁观时的可见性。书库加密主要防止拿到磁盘文件的人直接打开。**使用已解锁 Mac 账户的人可以在应用内查看内容。** 原始文件、转换前的同步历史、快照、系统备份和已发送副本不受此保护。

从 2.1.1 起，普通章节转入「秘密书架」时也会加密仍在当前索引中、包含该章节的合订本。跨盘合订本需要对应磁盘都在线。章节分属两种分类或有章节被移出时，合订本会从列表中隐藏。移回普通书架不会主动解密磁盘上的文件。失败或断盘时请重新连接并重试，在确认转换成功前请按仍有明文处理。

升级不会自动扫描历史目录或改动已经转入的旧书。被移出书架的文件、未登记副本、已发送文档、同步盘历史版本及旧缓存请单独核对。移动分类无法撤回外部副本。

## 哪些操作会传输内容

- 构建时从 PyPI、npm 和 GitHub 的上游项目获取依赖与模型。在应用中选择同步目录时，网盘客户端按自己的规则同步。
- 两个书架均自动带入作品名或编号。点「编辑资料 → 联网查资料 → 联网搜索」或勾选导入后自动查询时，该文字会发给 Bangumi。自动检索可以分别设置，默认关闭。秘密书架加密无法隐藏已经提交的搜索词。
- 检索偏好、服务地址、端口和模型标识保存在本机数据目录的 `vision.json`。导入时单独勾选 AI 会把第一页直接交给所选模型服务。同时勾选联网查询时，先查文字，没有中文候选或查询失败后才自动识图。手动查询默认只发文字，可在资料检索中单独启用识图备选。也可在联网结果不匹配时点选查验。请确认服务可信、不会转发图像。模型服务的缓存和日志由该服务管理。关闭开关或留空模型标识会跳过 AI。
- 打开本地模型设置时，墨架会查询本机模型列表。使用局域网地址时，点「刷新列表」才会查询该地址的模型列表。此时不发送书页。默认本机端口还会通过已安装的 LM Studio 命令行工具读取模型列表和运行状态。识图时才按需启动服务、加载所选本机模型。
- 本机回环服务可多次核对第一页。局域网 IP 使用未加密 HTTP，仅在可信网络上使用。第三方 API 通过 HTTPS 连接，密钥保存在钥匙串。切换服务或关闭识图不会删除已保存密钥。可在对应服务设置中勾选删除并保存，撤销密钥需前往服务商。
- 启用外部服务后，普通书架可自动发送第一页。秘密书架每次发往局域网设备或云端前单独确认。请求包含第一页 JPEG、识别指令及模型参数。对方可能留存图片或收费。取消不影响此前提交的文字。请仅处理有权提供给所选服务的内容。
- 灰阶抽样分析、模拟和预览均在本机完成，无需联网。自定义预设名称和参数按书架分别存入本机加密索引，备份及恢复时请一并保留索引和密钥。临时预览只在当前会话复用。秘密书架工作台切换应用后会遮挡内容，未提交的设置仍暂存在内存中。切换书架的图标不提供额外密码保护。
- 工作台预览在本机生成。关闭后释放临时预览。制作参数、拼页标记、版本范围与文件校验信息保存在本机加密索引中。邮件使用独立临时副本，作品名会出现在邮件主题、附件名和墨架成品的书名中。替换本机成品不会删除邮件和 Kindle 副本。
- 保存发送设置会将两端地址、服务商及服务器配置写入本机 `kindle-mail.json`，授权码写入钥匙串。「清除配置」会尝试移除当前地址和相应授权码。更换账号或服务器不会自动清除旧账号的凭据。移除本机配置不会撤销服务商发放的凭据。
- 确认发送时，所选邮箱服务商、亚马逊和收件设备会收到可读的文件及相关标题。收藏夹归档及后台重试已暂停，旧任务和浏览器配置留在本机。

## 查看书库密钥

点右上角的齿轮或按 `⌘ + ,`，在「设置」的「隐私与加密」中点「查看密钥」。关闭录屏和屏幕共享后，点「验证并显示」，按照系统提示验证身份。验证取消或失败时，密钥保持隐藏。

窗口显示两行共 64 个十六进制字符。按从左到右、从上到下的顺序读取，空格和换行仅用于分组。点「立即隐藏」、关闭窗口、切换应用或等待 30 秒即可隐藏。再次查看需要重新验证。阅读时无需重复验证。

请勿向他人提供密钥、截图或录屏。拿到密钥和书库文件的人可能读到书库内容。查看密钥不会自动备份书库，应用目前也没有手动输入密钥恢复的入口。请保留原钥匙串、书目索引和各个书库目录。

## 备份与移除

先退出应用。保留原机钥匙串、本机数据目录和各书库完整副本，保留相对路径、`.inkshelf-id` 和 `.sealed`。备份自身也需要防止他人访问。请勿向公开仓库上传任何数据目录。仅有 `.ink` 文件、源码或安装包不足以恢复书库。支持单独运行离线迁移工具，无法在线找回密钥。更换电脑或重置系统前，请先在原环境验证备份计划。

「删除整部作品」会在本机加密索引中标记为已删除，可以恢复，磁盘文件仍会保留。单独「移出此文件」会移除该文件的索引条目，保留磁盘副本，可能同时失去通过界面打开加密副本的入口。卸载应用不会主动删除书库、钥匙串或外部服务中的记录。确认不再需要数据后再处理这些副本。

## English summary

The library starts locally. No project account or analytics are required. The encrypted shelf protects stored copies. It cannot prevent access through an unlocked Mac, erase originals or revoke previous exports. Temporary processing files can be readable. Preserve the original login keychain, application data and all storage folders. Losing the key can permanently prevent recovery.

Bangumi receives submitted text. Optional recognition sends the first page to the selected local, LAN or cloud service. The encrypted shelf asks for confirmation before each off-device image transfer. Enhanced pages persist in an encrypted local cache until cleared. Sending exposes a standard EPUB to the mail provider and Amazon. Collection automation and background retries are paused. Treat profiles, backups, addresses and diagnostic URLs as confidential.

### 重复发送提醒

墨架在本机加密索引中记录收件地址的摘要、文件标识、章节页码、提交时间和分册提交状态。「移出此文件」会清除该文件的提醒记录，「删除整部作品」会保留这些记录。检查时不会查询亚马逊账号或邮箱。

### 制作记录与备份

制作队列和分册提交进度保存在本机加密索引中，包含章节、制作参数、版本标识和邮箱匹配摘要。等待任务的暂缓状态和新任务的结束时间也保存在加密索引中。当前页的暂停只在本次运行有效，暂停期间本机制作临时文件仍然保留。每个书架保留最近 60 条结束记录，可以手动清除。队列不保存邮箱密码、临时解锁令牌或页面图片。备份时请保留索引、密钥、原稿和成品。恢复旧备份后，请核对邮件，避免重复发送。两个书架的 Real-CUGAN 都在本机运行。它会将当前页临时解码为可读图片，放在应用本机的独立临时目录，不将这些图片放入共享书库。临时文件在单页处理完成或报错后清理，强制结束时可能留到下次启动。加密原稿、秘密书架成品和超分缓存仍以加密形式保存。使用已登录系统账户的人或有本机高权限的程序可能在制作期间访问临时内容。

The encrypted local catalogue records queue plans, holds, finish times and delivery receipts. Pausing the active job lasts for this session and keeps its local working files until processing ends. Back up the catalogue, key, originals and outputs together. Review sent mail after restoring a backup. Real-CUGAN runs locally on either shelf. Temporary plaintext images are confined to the local app workspace. Normal completion and errors trigger cleanup. A forced exit may leave files until the next start. Private exports and persistent page caches remain encrypted.

### 网页上传与临时文件

普通和秘密书架都只在确认后在本机生成可读 EPUB，书库中的加密成品保持原样。浏览器打开 Amazon 网站后，由你选择文件和提交。使用同一系统账号的人在清理前可能读取临时文件，文件名也可能进入系统最近记录。网页和邮箱不会互相回退。墨架不会读取网站登录凭据或确认网页入库结果。

上传后点「清理临时副本」。30 分钟后和正常退出时会尝试自动清理。如果强制退出或文件仍被占用，可能留到下次启动。不要备份临时目录。清理不会删除浏览器记录、自行另存的文件或已提交的副本。

Web uploads require a confirmed, readable local EPUB, including for the private shelf. Choose files and submit them on Amazon yourself. Remove temporary files after uploading. The app attempts cleanup after 30 minutes and on exit. After an interruption, files may remain until the next launch. Browser history and copies outside the app are unaffected.

## 2.1.26 本地画面设置

灰阶优化在本机分析最多 96 页原稿，进度仅在本次分析期间保留，不发送漫画或预设。自定义预设按书架保存。设为全局默认时，只保存基础灰阶与滑杆数值，两个书架均能使用这些参数。模型选择与调色参数会随本机制作记录保存。
