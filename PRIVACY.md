# 隐私与备份 · Privacy

墨架没有项目方账户、广告或内置遥测。初次打开时使用本机普通书架，更多服务由使用者按需操作。应用启动一个仅监听本机回环地址的服务，使用随机端口和会话路径。请勿分享完整网址、控制台输出或浏览器会话。

## 文件和访问范围

| 位置 | 内容和访问方式 |
| --- | --- |
| `~/Library/Application Support/InkShelfCommunity/` | 书目、进度和归档队列保存在加密的 `catalog.ink` 中。还可能包含本机书库、缓存、地址配置及独立 Edge 配置 |
| 所选目录下的「墨架书库」 | 普通书架的原稿、封面和 EPUB 可能直接可读。导入「秘密书架」的文件副本使用 AES-256-GCM 分块加密，使用不含书名的文件名。文件大小、数量、变更时间仍可能可见 |
| macOS 钥匙串 | 本机生成的书库密钥和可选的邮箱凭据、识图 API 密钥。墨架不把书库密钥同步到外置书库。使用系统的钥匙串访问控制 |
| 本机数据目录内的 `reading-sr/` | 两个书架的提前超分和实时超分结果都加密保存在本机，退出后保留。移出书籍后可在「存储位置 → 清理超分」统一清理 |
| 本机临时目录 | 处理中可能产生可读页面和 EPUB。正常完成会清理制作目录，启动时清理遗留的墨架临时任务目录。2.1.1 起，去纹缓存随本次任务清理。早期缓存可在「存储位置」中手动清理 |

封面模糊仅减少旁观时的可见性。书库加密主要防止拿到磁盘文件的人直接打开。**使用已解锁 Mac 账户的人可以在应用内查看内容。** 原始文件、转换前的同步历史、快照、系统备份和已发送副本不受此保护。

从 2.1.1 起，普通章节转入「秘密书架」时也会加密仍在当前索引中、包含该章节的合订本。跨盘合订本需要对应磁盘都在线。章节分属两种分类或有章节被移出时，合订本会从列表中隐藏。移回普通书架不会主动解密磁盘上的文件。失败或断盘时请重新连接并重试，在确认转换成功前请按仍有明文处理。

升级不会自动扫描历史目录或改动已经转入的旧书。被移出书架的文件、未登记副本、已发送文档、同步盘历史版本及旧缓存请单独核对。移动分类无法撤回外部副本。

## 哪些操作会传输内容

- 构建时从 PyPI、npm 和 GitHub 的上游项目获取依赖与模型。在应用中选择同步目录时，网盘客户端按自己的规则同步。
- 两个书架均自动带入作品名或编号。点「联网查资料」、提交搜索或勾选导入后自动查询时，该文字会发给 Bangumi。自动检索可以分别设置，默认关闭。秘密书架加密无法隐藏已经提交的搜索词。
- 检索偏好、服务地址、端口和模型标识保存在本机数据目录的 `vision.json`。导入时单独勾选 AI 会把第一页直接交给所选模型服务。同时勾选联网查询时，先查文字，无结果或查询失败后才自动识图。也可在联网结果不匹配时点选查验。请确认服务可信、不会转发图像。模型服务的缓存和日志由该服务管理。关闭开关或留空模型标识会跳过 AI。
- 打开本地模型设置时，墨架会查询本机模型列表。使用局域网地址时，点「刷新列表」才会查询该地址的模型列表。此时不发送书页。默认本机端口还会通过已安装的 LM Studio 命令行工具读取模型列表和运行状态。识图时才按需启动服务、加载所选本机模型。
- 本机回环服务可多次核对第一页。局域网 IP 使用未加密 HTTP，仅在可信网络上使用。第三方 API 通过 HTTPS 连接，密钥保存在钥匙串。切换服务或关闭识图不会删除已保存密钥。可在对应服务设置中勾选删除并保存，撤销密钥需前往服务商。
- 启用外部服务后，普通书架可自动发送第一页。秘密书架每次发往局域网设备或云端前单独确认。请求包含第一页 JPEG、识别指令及模型参数。对方可能留存图片或收费。取消不影响此前提交的文字。请仅处理有权提供给所选服务的内容。
- 人工核对的成品预览在本机生成。关闭预览时释放预览缓存，确认制作时可复用相同设置的图片。预览不会触发第三方识图。
- 保存发送设置会将两端地址、服务商及服务器配置写入本机 `kindle-mail.json`，授权码写入钥匙串。「清除配置」会尝试移除当前地址和相应授权码。更换账号或服务器不会自动清除旧账号的凭据。移除本机配置不会撤销服务商发放的凭据。
- 确认发送时，所选邮箱服务商、亚马逊和收件设备会收到可读的文件及相关标题。选择收藏夹归档时，应用使用专用 Edge 配置访问 Amazon.com，核对并修改个人文档的收藏夹归属。已排队的任务会在下次启动继续。请在该浏览器窗口自行完成登录或验证。

## 查看书库密钥

点右上角的齿轮或按 `⌘ + ,`，在「设置」的「隐私与加密」中点「查看密钥」。关闭录屏和屏幕共享后，点「验证并显示」，按照系统提示验证身份。验证取消或失败时，密钥保持隐藏。

窗口显示两行共 64 个十六进制字符。按从左到右、从上到下的顺序读取，空格和换行仅用于分组。点「立即隐藏」、关闭窗口、切换应用或等待 30 秒即可隐藏。再次查看需要重新验证。阅读时无需重复验证。

请勿向他人提供密钥、截图或录屏。拿到密钥和书库文件的人可能读到书库内容。查看密钥不会自动备份书库，应用目前也没有手动输入密钥恢复的入口。请保留原钥匙串、书目索引和各个书库目录。

## 备份与移除

先退出应用。保留原机钥匙串、本机数据目录和各书库完整副本，保留相对路径、`.inkshelf-id` 和 `.sealed`。备份自身也需要防止他人访问。请勿向公开仓库上传任何数据目录。仅有 `.ink` 文件、源码或安装包不足以恢复书库。程序没有在线找回密钥或跨机一键恢复功能。更换电脑或重置系统前，请先在原环境验证备份计划。

「移出书架」保留磁盘副本，可能同时失去通过界面打开加密副本的入口。卸载应用不会主动删除书库、钥匙串或外部服务中的记录。确认不再需要数据后再处理这些副本。

## English summary

The library starts locally. No project account or analytics are required. The encrypted shelf protects stored copies. It cannot prevent access through an unlocked Mac, erase originals or revoke previous exports. Temporary processing files can be readable. Preserve the original login keychain, application data and all storage folders. Losing the key can permanently prevent recovery.

Bangumi receives submitted text. Optional recognition sends the first page to the selected local, LAN or cloud service. The encrypted shelf asks for confirmation before each off-device image transfer. Enhanced pages persist in an encrypted local cache until cleared. Sending exposes a standard EPUB to the mail provider and Amazon. Optional collection automation uses its own Edge profile and may resume on restart. Treat profiles, backups, addresses and diagnostic URLs as confidential.
