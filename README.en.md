# InkShelf · Read manga and send EPUBs to Kindle

![InkShelf in dark mode with four built-in sample titles](docs/images/InkShelf.png)

[简体中文](README.md) · [Usage](docs/guide.md) · [Privacy](PRIVACY.md) · [Contributing](CONTRIBUTING.md)

Read local PDF, ZIP, CBZ and EPUB files on Mac or Windows. Group volumes under one cover, choose chapters and build an EPUB with a table of contents. You can also send an existing EPUB directly to Kindle. The app interface is in Simplified Chinese.

## Downloads

**Windows 2.1.29 preview** · Choose an install folder, uninstall from Windows Settings and import private books with the file picker. The unsigned installer still needs on-device testing. [Windows guide](https://github.com/zelda-666/InkShelf/blob/v2.1.29-windows.1/windows/README.md).

| Platform | Installer | Notes and SHA-256 |
| --- | --- | --- |
| Apple silicon · macOS 15 or later | **[Mac 2.1.17 DMG](../../releases/download/v2.1.17-mac.1/InkShelf-Kindle-2.1.17-arm64.dmg)** | [Mac release](../../releases/tag/v2.1.17-mac.1) |
| Windows 10 22H2 or Windows 11 · x64 | **[Windows 2.1.29 EXE](../../releases/download/v2.1.29-windows.1/InkShelf-Kindle-2.1.29-Windows-x64-preview.exe)** | [Windows preview](../../releases/tag/v2.1.29-windows.1) |

- **Mac** — Open the DMG and drag InkShelf to Applications. The package includes Python, Node and Java. It uses an ad hoc signature and has no Apple notarization.
- **Windows** — Close InkShelf before upgrading. The installer runs a self-test. This preview is unsigned. See [requirements and migration instructions](../../blob/windows-preview/windows/README.md).

**[Version 2.1.16 passed basic Windows 11 x64 on-device testing](docs/windows-2.1.16.md)** on January 1, 2027. The test covered installation, imports, reading, combining chapters and EPUB output. The Windows build remains a preview pending further checks, including Windows 10, GPU upscaling and Kindle delivery.

Back up your library before upgrading. Keep system security protections enabled.

## Import loose comic pages

Click **加入书架** to select images or **选择图片文件夹** to choose a folder. Each directory with images becomes a chapter. Check page order and chapter boundaries before importing. InkShelf stores the original image bytes in a CBZ and leaves the source files in place.

## Try the sample books

Select **显示样书** at the bottom of the shelf and open **山野之间**. Click a chapter name to read it or select both chapters and choose **制作工作台**. The samples support reading and conversion. To try Kindle delivery, use your own files.

<details>
<summary>View EPUB settings and manual review</summary>

Select chapters and choose **直接制作** to create a new EPUB without a preview. This keeps older editions and sends no mail. By default, up to 96 pages are sampled locally to choose a tone profile. Disable automatic tone selection in the reading and production settings. The shelf and detail views share a transparent toolbar. The books icon next to the theme button switches shelves.

![Choose a workbench preview or a direct build](docs/images/InkShelf-chapters.png)

Use **一键优化** for an automatic suggestion. Choose 基础调色 first. 微调预设 changes only the four sliders. Zero keeps the base curve active. The 16-level e-paper simulation affects only the preview. Switching apps hides the private workbench until you resume.

Open **制作工作台** to preview pages, undo a join, join adjacent pages or divide a wide scan at its midpoint. Choose **清透** for lighter shadows. Spreads turn 90° for a portrait device held sideways. Ordinary pages stay upright.

![Editing a landscape spread in the workbench](docs/images/InkShelf-workbench.png)

Reopen **… → 修改拼页** to edit. Replacing a version requires matching sources, chapter order and range. Choose **另存新版本** to keep both. Select and preview a version before direct sending. Attachments use the work title. Earlier editions without stored edits require a new scan.

</details>

## Build and run on macOS

Use macOS 15 or later, an arm64 terminal, Xcode Command Line Tools and [Homebrew](https://brew.sh/) in its default Apple silicon location. Install the tools with `xcode-select --install` if needed. Run these commands from the source directory.

```bash
brew install python@3.12 node
bash build.sh
open "build/墨架.app"
```

Node 22 or later is required. Allow several GB of free space. The build installs locked Python and Node dependencies, verifies OpenComic assets, draws fictional samples and signs the app locally. Keep Homebrew Python installed. Run `bash scripts/test.sh` after building to exercise the app against a temporary library. Delivery and collection tests use mocks.

## First session

1. Choose **直接阅读** to read in place. Choose **显示样书** for the generated samples or **加入书架** to copy your own files into the library. **存储位置** selects a local folder, a mounted NAS or a synced folder for new imports.
2. Open a cover and select a chapter. Click the middle of the page for controls. **阅读设置** offers left-to-right, right-to-left, vertical paging, scrolling and optional local 2× upscaling. Press **F** for full screen.
   By default the reader uses a matching finished edition when available and falls back to the original. Set reading, upscaling and export defaults in **设置 → 阅读、超分与制作**. **提前超分** processes selected pages for offline reading without exporting or mailing a file. Enhanced pages are cached locally in encrypted form. Clear them in **存储位置 → 清理超分**.
3. Select chapters and open **制作工作台**. Check the preview, then confirm. Enable **逐章核对** to require a separate check for every chapter.
4. The import dialog defaults to the current shelf. Choose one shelf per batch. **秘密书架** is the encrypted shelf. Hover to reveal a cover. Press **⌘R** on Mac or **Ctrl+R** on Windows to return to the ordinary shelf. The app uses macOS Keychain or Windows Credential Manager. Anyone with access to an unlocked session can open it. Keep your original keychain, encrypted index and library folders together when planning backups. The original external files remain unchanged. In 2.1.1, moving a chapter to the private shelf also protects indexed compilations containing it. Connect all related drives and retry if interrupted. Earlier files and caches are not retroactively scanned.
5. Network integrations are optional. Both shelves prefill the title or ID. Bangumi receives that text on search or when opt-in import lookup is enabled for that shelf. Under **设置 → 资料检索**, leave the model blank to skip AI. Uncheck **启用** to skip AI even with a saved model. Online search and AI are separate opt-ins. Selecting only AI skips text search and sends the first page directly to the configured model. With both enabled, AI runs on failed searches or missing Chinese titles. Local models require a separate installation. Refreshing the model list does not load a model. LAN models use unencrypted HTTP. OpenAI, DeepSeek and compatible HTTPS services require your own key, stored in the system credential store. When sending the first page off this computer, the ordinary shelf can upload automatically and the encrypted shelf asks every time. Review and save suggestions explicitly. For delivery, open **设置 → 发送设置** and select QQ, 163, 126, Gmail, iCloud Mail or custom SMTP. Use the question marks for app password and Kindle address instructions. OAuth-only accounts are unsupported. **直接发送** reuses an available EPUB for the selected chapters. **制作并发送** builds a new one. Both send a readable EPUB after confirmation. Automatic Amazon collection management is paused. A mail receipt does not confirm Kindle delivery.

Use only content you have permission to process. No comics are supplied for download. InkShelf is independent of the services it supports.

[Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Third-party notices](THIRD_PARTY.md) · [AGPL-3.0-only](LICENSE)

### Viewing the library key

Open **设置** with the gear. Choose **查看密钥 → 验证并显示** and authenticate on your Mac or via Windows Hello on Windows 11. On Windows 10, use the [encrypted transfer package](../../blob/windows-preview/windows/README.md). The native sheet masks the key after 30 seconds or when the app loses focus. Stop screen sharing first. Never share the key. Keep the original keychain, library index and folders. Viewing a key alone does not create a restorable backup.
