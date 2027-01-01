# InkShelf · Manga conversion and delivery to Kindle

![InkShelf for Mac showing four built-in sample works](docs/images/InkShelf.png)

[简体中文](README.md) · [Usage](docs/guide.md) · [Privacy](PRIVACY.md) · [Contributing](CONTRIBUTING.md)

**Community edition 2.1.16**

A local manga library and EPUB maker for Apple silicon Macs. Open a CBZ, ZIP, PDF or EPUB directly, or group volumes under one cover. Pick individual chapters for an illustrated EPUB with a table of contents. The app interface is in Simplified Chinese.

**[Download for Apple silicon · macOS 15+](../../releases/download/v2.1.16-mac.1/InkShelf-Kindle-2.1.16-arm64.dmg)** · [Release notes](../../releases/tag/v2.1.16-mac.1) · [Windows preview](../../releases/tag/v2.1.16-windows.1)

Open the DMG, drag the app to Applications, eject the image and launch the app. Python, Node and Java are included. This build has an ad hoc signature only. It has no Apple Developer ID signature or notarization. macOS may block the first launch. You can build from source below if needed.

<details>
<summary>Mac installation diagram</summary>

![Drag InkShelf into Applications](docs/images/InkShelf-install.png)

</details>

## Choosing chapters

Open a title and check the chapters you want to include in one EPUB. Select the chapter name to start reading.

![A sample work with two chapters selected](docs/images/InkShelf-chapters.png)

## Build and run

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
3. Check individual chapters or **全选**, select **制作 EPUB**, and optionally check **人工核对** to review the rendered pages and seams before building. With review off, processing starts automatically. The default target is 1264 × 1680. Stretching a spread to fill a landscape screen may change its proportions.
4. The import dialog defaults to the current shelf. Choose one shelf per batch. **秘密书架** is the encrypted shelf. Hover to reveal a cover. Press **⌘R** to return to the ordinary shelf. The app uses the current Mac login keychain. Anyone with access to an unlocked session can open it. Keep your original keychain, encrypted index and library folders together when planning backups. The original external files remain unchanged. In 2.1.1, moving a chapter to the private shelf also protects indexed compilations containing it. Connect all related drives and retry if interrupted. Earlier files and caches are not retroactively scanned.
5. Network integrations are optional. Both shelves prefill the title or ID. Bangumi receives that text on search or when opt-in import lookup is enabled for that shelf. Under **设置 → 资料检索**, leave the model blank to skip AI. Uncheck **启用** to skip AI even with a saved model. Online search and AI are separate opt-ins. Selecting only AI skips text search and sends the first page directly to the configured model. With both enabled, AI runs on failed searches or missing Chinese titles. Local models require a separate installation. Refreshing the model list does not load a model. LAN models use unencrypted HTTP. OpenAI, DeepSeek and compatible HTTPS services require your own key, stored in Keychain. When sending the first page off this Mac, the ordinary shelf can upload automatically and the encrypted shelf asks every time. Review and save suggestions explicitly. For delivery, open **设置 → 发送设置** and select QQ, 163, 126, Gmail, iCloud Mail or custom SMTP. Use the question marks for app password and Kindle address instructions. OAuth-only accounts are unsupported. **直接发送** reuses an available EPUB for the selected chapters. **制作并发送** builds a new one. Both send a readable EPUB after confirmation. Automatic Amazon collection management is paused. A mail receipt does not confirm Kindle delivery.

Use only content you have permission to process. No comics are supplied for download. InkShelf is independent of the services it supports.

[Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Third-party notices](THIRD_PARTY.md) · [AGPL-3.0-only](LICENSE)

### Viewing the library key

Open **设置** with the gear or Command-comma. Choose **查看密钥 → 验证并显示** and authenticate on your Mac. The native sheet masks the key after 30 seconds or when the app loses focus. Stop screen sharing first. Never share the key. Keep the original keychain, library index and folders. Viewing a key alone does not create a restorable backup.
