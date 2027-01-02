# 第三方组件与许可 · Third-party notices

墨架的原创代码使用 [AGPL-3.0-only](LICENSE)。第三方项目保留各自的版权和许可。以下链接用于定位上游项目及相应源代码。构建脚本按锁文件安装依赖，并保留软件包随附的许可文件。

| 组件 | 用途及来源 | 许可和署名 |
| --- | --- | --- |
| Anime4K | [CNN x2 VL shader](https://github.com/bloc97/Anime4K/tree/master/glsl/Upscale) | © 2019–2021 bloc97，MIT，全文保留在 [GLSL](src/Anime4K_Upscale_CNN_x2_VL.glsl) 文件头 |
| OpenComic AI | [opencomic-ai-bin 1.6.5](https://www.npmjs.com/package/opencomic-ai-bin/v/1.6.5) 的 JS 模块和 [Upscayl 推理程序](https://github.com/ollm/upscayl-ncnn) | JS 模块 © 2025 Oleguer Llopart Mora，[MIT](src/opencomic/LICENSE)。构建时提取 ARM64 推理程序并在本机签名。二进制和子组件适用各自上游条款 |
| OpenComic AI models | [原始权重](https://github.com/ollm/opencomic-ai-models/tree/d4b4d4e37c7733427a1a8b826d16394703f9a262/models) 的 Descreen Hard Fast / Balanced V4 Preview、Descreen Mask Fast V4、Artifact Removal Fast V4 Preview 和 Upscale 2× Fast / Balanced V3 | OpenComic AI by Oleguer Llopart Mora, © 2025, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Unmodified models downloaded at build time. [Attribution](src/opencomic/LICENSE_MODELS) |
| PyMuPDF | [PDF 与 EPUB 渲染](https://github.com/pymupdf/PyMuPDF) | Artifex Software，采用其 AGPL v3 选项 |
| EPUBCheck | [EPUB 校验](https://github.com/w3c/epubcheck) | BSD-3-Clause。Java 运行时由 jdk4py 在构建时安装，适用其随附的许可和例外条款 |

[Python 直接依赖](requirements.txt) 和 [完整锁文件](requirements.lock) 覆盖 Flask、Waitress、Pillow、OpenCV、NumPy、MLX、cryptography、keyring、Requests、Playwright、epubcheck、jdk4py 和 PyMuPDF 的运行环境。[Node 锁文件](src/opencomic/package-lock.json) 记录 sharp、oslllo-potrace 及传递依赖。[Windows 预览版](windows/README.md) 的运行时和引擎按 [独立清单](windows/wheels.json) 与构建脚本获取。源码仓库不分发这些包、模型或编译后的应用。再次分发二进制前，请单独核对各上游组件的许可、署名、源代码和再分发要求。

样书由本仓库的绘制脚本生成。系统字体、Microsoft Edge 和本地视觉模型均由使用者自行提供。Kindle、Amazon、QQ、Bangumi、Apple 和其他第三方名称归相应权利人所有。项目未获这些服务赞助或背书。

### Optional Real-CUGAN

[Real-CUGAN NCNN Vulkan 20220728](https://github.com/nihui/realcugan-ncnn-vulkan/releases/tag/20220728) runs locally when separately installed. No executable or model weights are included in this source tree. See upstream for the license and model terms.
