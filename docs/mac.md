# 墨架 · Kindle 漫画转换与发送

## 安装

适用于 Apple 芯片的 Mac，需 macOS 15 或更高版本。打开 DMG，把墨架拖进「应用程序」，复制完成后推出磁盘映像，再从「应用程序」启动。内含阅读、制作、超分所需的运行时和模型。首发包仅使用本机临时签名，没有 Apple Developer ID 签名或 Apple 公证，系统可能阻止首次启动。遇到拦截可改用仓库首页的源码构建方式。请勿关闭系统的安全功能。

## 构建同类安装包

在上述 Mac 上，按仓库 README 的源码说明准备环境，另安装 uv。以下命令在仓库根目录执行，使用独立的构建环境。发布时使用 python-build-standalone 20260825 的 CPython 3.12.14 和 dmgbuild 2.0.0。

```bash
umask 022
bash build.sh
export UV_PYTHON_INSTALL_DIR="$PWD/build/python"
uv python install 3.12.14 --no-bin
python3.12 scripts/bundle_mac.py "$UV_PYTHON_INSTALL_DIR/cpython-3.12.14-macos-aarch64-none"
bash scripts/test.sh
uv run --python 3.12 --with dmgbuild==2.0.0 scripts/dmg.py
hdiutil verify build/InkShelf-Kindle-2.1.12-arm64.dmg
```

## 对应源码及第三方组件

墨架社区版及构建脚本采用 AGPL-3.0-only，完整源代码可从同一发布页的 Source code 下载。应用包 Contents/Resources 保留 LICENSE、THIRD_PARTY.md、Python 许可和随依赖分发的声明。版本见 requirements.lock 和 src/opencomic/package-lock.json。

- [CPython 3.12.14](https://github.com/python/cpython/tree/v3.12.14) 和 [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases/tag/20260825)。本包仅带解释器与所需标准库，运行时路径改为随应用定位。
- [PyMuPDF 2.3](https://github.com/pymupdf/PyMuPDF/tree/09f4ff9e0666e071c71676780d444d9d0e55cbed) 和 [MuPDF 1.28.7](https://mupdf.com/downloads/archive/mupdf-1.28.7-source.tar.gz)，使用上游 AGPL 选项。未打包文档版面分析模块。
- [Node.js 26.15.1](https://github.com/nodejs/node/tree/v26.15.1) 随 Playwright 提供，用于 OpenComic 图像处理。
- [jdk4py 25.0.5.1](https://github.com/activeviam/jdk4py/tree/f0042d77807a7c4fa3dc2389a6b37481148d28c0) 使用 [Temurin 25.0.5.1+2](https://github.com/adoptium/temurin25-binaries/releases/tag/jdk-25.0.5.1%2B2) 构建。[OpenJDK 对应源码](https://github.com/openjdk/jdk25u/tree/d748fac9683a445a8d76c40f132a83604df82efb) 和 [构建工具](https://github.com/adoptium/temurin-build) 可供下载。许可及例外条款见 Contents/Resources/packages/jdk4py/java-runtime/legal。
- [OpenComic AI 1.6.5](https://www.npmjs.com/package/opencomic-ai-bin/v/1.6.5) 提供 macOS ARM64 推理程序。[Upscayl NCNN 源码及子模块](https://github.com/ollm/upscayl-ncnn/tree/d4deb721ee31a313acbb810b1bbd4f437868da22) 和 [许可](https://github.com/ollm/upscayl-ncnn/blob/d4deb721ee31a313acbb810b1bbd4f437868da22/LICENSE) 单独适用。OpenComic AI 模型由 Oleguer Llopart Mora 提供，© 2025，使用 CC BY 4.0。本版原样使用 [指定版本的模型权重](https://github.com/ollm/opencomic-ai-models/tree/d4b4d4e37c7733427a1a8b826d16394703f9a262/models)。
