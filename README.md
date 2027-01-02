# 墨架 · Kindle 漫画转换与发送

![墨架的深色书架，展示四部内置样书](https://github.com/user-attachments/assets/b9851c7d-0908-460e-89ea-43de2682d9e1)

[English](README.en.md) · [使用手册](docs/guide.md) · [隐私与备份](PRIVACY.md) · [反馈问题](CONTRIBUTING.md)

墨架（InkShelf）是一款本地漫画阅读器。可以直接打开 PDF、ZIP、CBZ 和 EPUB，也可以把多卷漫画放到同一个封面下，勾选想看的章节，制作成带目录的 EPUB 发送到 Kindle。已有 EPUB 可以直接发送。

## 下载

**Windows 2.1.29 预览版** 可选择安装目录，自带卸载程序，修正了点「＋」选文件时意外退出秘密书架的问题。安装包未签名，仍待 Windows 实机复测。[安装与卸载](https://github.com/zelda-666/InkShelf/blob/v2.1.29-windows.1/windows/README.md)

**Windows 新版界面**　[制作工作台](https://github.com/zelda-666/InkShelf/blob/windows-preview/docs/images/InkShelf-workbench.png) · [制作队列](https://github.com/zelda-666/InkShelf/blob/windows-preview/docs/images/InkShelf-queue.png) · [发送方式](https://github.com/zelda-666/InkShelf/blob/windows-preview/docs/images/InkShelf-send.png)

| 平台 | 安装包 | 版本说明与 SHA-256 |
| --- | --- | --- |
| macOS 15 及以上 · Apple 芯片 | **[Mac 2.1.17（DMG）](../../releases/download/v2.1.17-mac.1/InkShelf-Kindle-2.1.17-arm64.dmg)** | [正式版](../../releases/tag/v2.1.17-mac.1) |
| Windows 10 22H2 或 Windows 11 · x64 | **[Windows 2.1.29（EXE）](../../releases/download/v2.1.29-windows.1/InkShelf-Kindle-2.1.29-Windows-x64-preview.exe)** | [预览版](../../releases/tag/v2.1.29-windows.1) |

- **Mac**　打开 DMG，把墨架拖入「应用程序」，推出磁盘映像后启动。已内置 Python、Node 和 Java。
- **Windows**　退出旧版后运行安装程序，按提示完成自检。需要 .NET Framework 4.8、WebView2 和 Visual C++ x64 运行库。[安装与书库迁移](../../blob/windows-preview/windows/README.md)

**[2.1.16 已通过 Windows 11 x64 基础实机验收](docs/windows-2.1.16.md)** · 2027 年 1 月 1 日。已验证安装、导入、阅读、选章合并和 EPUB 输出。Windows 10、GPU 超分及实际 Kindle 投递等项目仍待验证，Windows 版继续作为预览版提供。

升级前请备份书库。Mac 包使用本机临时签名，未经 Apple 公证。Windows 包未签名。遇到系统拦截请保留安全设置。

<details>
<summary>查看 Mac 拖拽安装示意图</summary>

![打开 DMG 后，将墨架图标向右拖到应用程序文件夹](docs/images/InkShelf-install.png)

</details>

## 按页存放的图片漫画

点「加入书架」多选图片，或点「选择图片文件夹」选中整本漫画。也可以直接将文件夹拖到书架。同一目录里的图片默认算一章，按文件名中的数字排序。展开「查看图片的顺序」核对后再导入。详见[导入说明](docs/guide.md)。

## 用样书试做一本 EPUB

点书架底部的「显示样书」，打开《山野之间》。点章节名就能阅读，勾选两话后点「制作 EPUB」可合成一本。样书可以阅读和制作，发送到 Kindle 请使用自己的漫画。

![浅色模式下的《山野之间》目录，两话均已选中](https://github.com/user-attachments/assets/0ee29349-760e-4343-8779-87eab285d1ef)

<details>
<summary>查看制作界面与拼页预览入口</summary>

在「制作设置」中选择黑版、透亮版或原图版。勾选「人工核对」可逐页检查拼页顺序和接缝。只想离线阅读，可以先点「提前超分」，以后制作时会复用已处理的原稿页。

![深色模式下的制作界面，可查看章节顺序并勾选人工核对](https://github.com/user-attachments/assets/72f28803-864c-44bf-8c69-d35b032746c8)

</details>

## 常用操作

| 想做什么 | 从这里开始 |
| --- | --- |
| 先读一本，不复制原件 | 点「直接阅读」选择本地文件，按 F 切换全屏 |
| 把多卷归在一个封面下 | 点「加入书架」，批量导入并填写相同的作品名，再检查章节顺序和版本 |
| 换一种翻页方式 | 在「阅读设置」里选左右翻页、上下翻页或连续滚动，按作品保存 |
| 提前处理，稍后阅读 | 勾选章节并点「提前超分」，处理过的页面保存在本机，不生成 EPUB 或发送邮件 |
| 重发已有 EPUB | 勾选章节，等「直接发送」亮起，核对文件和收件人。同一收件地址重复发送相同章节时会提醒 |
| 为电子墨水屏排版 | 勾选章节，选择「制作 EPUB」，检查跨页接缝和左右顺序 |
| 让共享盘上的文件保持私密 | 在导入窗口选择「秘密书架」，核对存储位置和导入按钮 |

## 从源码构建与试读

以下步骤供自行编译的用户使用。制作独立 DMG 可参阅[打包说明](docs/mac.md)。

需要 Xcode 命令行工具、Apple 芯片原生终端和默认安装在 `/opt/homebrew` 的 [Homebrew](https://brew.sh/)。如果还没有命令行工具，先运行 `xcode-select --install`，等安装结束再继续。

从 GitHub 下载并解压源码，在包含 `build.sh` 的目录打开终端。已安装 Python 3.12 和 Node 22 或更新版本的用户可跳过第一行。

```bash
brew install python@3.12 node
bash build.sh
open "build/墨架.app"
```

首次构建会下载 Python 和 Node 依赖，以及 OpenComic 推理程序和模型，需要网络和数 GB 临时空间。脚本在本机编译、签名并验证应用。源代码包不含预编译应用。构建完成后，日常阅读、导入、超分和制作可以离线使用。

**第一次打开**会看到空的普通书架。点页脚「显示样书」，打开「山野之间」勾选两话，选择「制作 EPUB」。也可导入自己的书，核对检测出的章节，点章节开始阅读。样书由脚本绘制，使用虚构标题，不需要下载漫画或配置账号。

## 书名和简介

导入时可分别勾选「自动联网查询」和「自动用 AI 识别书名」。两项默认关闭。只选联网会把书名或编号发给 Bangumi，秘密书架也一样。只选 AI 会直接识别第一页。两项都选时先联网，查不到或连接失败才尝试识图。

在「设置 → 资料检索」选择模型并启用。模型栏留空或取消启用将跳过识图。向局域网或云端传图时，普通书架可自动发送，秘密书架每次确认。[设置说明](docs/guide.md)

## 阅读和超分

「设置 → 外观」支持跟随系统。点书架右上角的月亮或太阳可固定为深色或浅色，漫画和 EPUB 的颜色保持不变。

在「设置 → 阅读、超分与制作」可更改阅读版本、默认翻页、布局、提前超分模型、超分画面、制作参数和人工核对偏好。

阅读器默认优先打开所选章节的可用成品，找不到时读原稿。在「阅读设置 → 阅读版本」可改为「只读原稿」。实时超分默认关闭，已有的超分页面可直接读取。黑版和透亮版制作时会复用对应的原稿超分。

## 配置 Kindle 投递

打开「设置 → 发送设置」选择 QQ 邮箱、网易 163 或 126、Gmail、iCloud 邮件或自定义 SMTP。点字段旁的「?」查看专用凭据和 Kindle 白名单的操作步骤。仅接受 OAuth 登录的邮箱暂不支持。[详细说明](docs/guide.md)

## 查看书库密钥

点右上角的齿轮打开「设置」。在「隐私与加密」中点「查看密钥」，再点「验证并显示」。Mac 和已配置 Windows Hello 的 Windows 11 可在身份验证后查看 30 秒。Windows 10 请使用[加密迁移包](../../blob/windows-preview/windows/README.md)备份。请勿在共享屏幕时查看，也不要将密钥写入反馈或日志。请同时阅读[备份说明](PRIVACY.md)。

## 使用前请留意

- 「秘密书架」对导入的文件副本、封面与成品加密。悬停暂时看清封面，移开恢复模糊。能使用已解锁系统账户的人也能打开应用。导入前的原件仍在原处。
- 书库密钥、书库索引、阅读进度和可选的邮件设置均由每位使用者在本机创建。**丢失密钥会导致书库无法恢复**。请先看[备份说明](PRIVACY.md)。
- 默认不发送邮件、不自动查询线上资料、不开启实时超分。可单独启用 Bangumi 查询、本机视觉模型、邮件投递。邮件和 Kindle 会收到普通可读的 EPUB。
- 自动拼页可能误判。可勾选「人工核对」，检测拼页并逐页预览成品和接缝。不勾选就自动制作。当前导出针对 1264 × 1680 的页面设计，设备转换后效果可能不同。
- 仅使用自己有权阅读、处理和发送的文件。项目不提供漫画源、内容下载或 DRM 移除功能，与 Amazon、Kindle 或其他第三方服务无隶属关系。

## 参与项目

运行 `bash scripts/test.sh` 测试已构建的应用。测试使用临时书库和模拟邮件、收藏夹接口。登录、验证码、真实投递与具体设备的入库结果不在自动测试范围内。

[贡献指南](CONTRIBUTING.md) · [行为准则](CODE_OF_CONDUCT.md) · [安全报告](SECURITY.md) · [第三方声明](THIRD_PARTY.md) · [许可证](LICENSE)

InkShelf 原创代码按 GNU Affero General Public License v3.0 only 发布，不提供担保。第三方代码和模型保留其原有许可。
