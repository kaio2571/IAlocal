# Third-party notices

## Three.js

The compact MetaHuman facial avatar uses Three.js 0.180.0 (MIT), including the browser modules GLTFLoader, FBXLoader and GLTFExporter. The version is pinned in the import maps used by the Chat and Setup pages.

Copyright © 2010-2025 three.js authors

The MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

Source: https://github.com/mrdoob/three.js/tree/r180


## Lucide Icons

The IAlocal WebUI and native GTK4 Launcher reuse the Lucide navigation icon set. The native Launcher bundles the original SVG assets in `launcher/data/icons`, pinned to Lucide 1.85.0 at commit `a05d1700c9aad259b076faa696107d303823bec5`. The icon-name mapping follows `NAV_ICONS` in `assets/app.js`.

Copyright (c) 2026 Lucide Icons and Contributors

Licensed under the ISC License. The complete notice is included in `launcher/data/icons/LICENSE` and installed as `/usr/share/licenses/ialocal-launcher/LUCIDE-LICENSE`.

Source: https://github.com/lucide-icons/lucide/tree/1.85.0

The `shopping-bag` icon is derived from Feather and is covered by the MIT notice in the same bundled license file.

## Local chat formatting libraries

The chat interface loads these version-pinned browser libraries for client-side rendering:

| Library | Version | License | Purpose |
|---|---:|---|---|
| markdown-it | 14.3.3 | MIT | Markdown parsing |
| highlight.js (@highlightjs/cdn-assets) | 11.12.0 | BSD License | Source-code syntax highlighting |
| KaTeX | 0.19.1 | MIT | TeX/LaTeX math rendering |

Project and license sources:
- [markdown-it](https://github.com/markdown-it/markdown-it)
- [highlight.js](https://github.com/highlightjs/highlight.js)
- [KaTeX](https://github.com/KaTeX/KaTeX)

These libraries execute in the browser. Chat requests are sent only to the configured local IAlocal Agent/Ollama endpoint. The libraries are fetched as static, version-pinned assets; conversation content is not submitted to their hosting CDN or to a third-party rendering API.

Security configuration:
- Markdown raw HTML is disabled.
- Markdown image embedding is disabled to prevent model output from triggering remote image requests.
- KaTeX runs with trust disabled, bounded expansion, and bounded size.
- Markdown links open in a separate tab with noopener noreferrer.


## Model equation normalization

Before Markdown parsing, the chat protects recognized math expressions from Markdown escape processing and restores them with KaTeX. In addition to standard dollar and LaTeX delimiters, the renderer recognizes math-like expressions emitted as square-bracket display equations and parenthesized inline equations. Fenced and inline code spans are excluded from math normalization.


## Chat code artifact downloads

Assistant fenced code blocks can be downloaded as files generated locally in the browser. The interface uses the browser Blob and object-URL APIs; no code content is sent to a file-conversion service. Supported language labels map to common file extensions and MIME types. An assistant may specify a filename in the fence info string, such as `html filename="index.html"`. Requested filenames are reduced to a safe basename and invalid filesystem characters are replaced before starting a download.


Generated code is presented as a downloadable file card. Its source is collapsed by default and can be expanded with “Mostrar código”. Mathematical code fences such as `math`, `latex`, and `tex` are excluded from file download controls.

## @pixiv/three-vrm

The avatar runtime loads VRM 0.0 and VRM 1.0 files with @pixiv/three-vrm 3.5.0 (MIT). It is loaded as a pinned browser module and is used with Three.js 0.180.0.

Copyright (c) 2019-2026 pixiv Inc.

MIT License

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

Source: https://github.com/pixiv/three-vrm/tree/v3.5.0


## OpenANImates OpenANI-1 (optional local motion runtime)

IAlocal can supervise an externally provisioned OpenANImates OpenANI-1 checkout as an optional local motion-generation runtime. This repository does not vendor OpenANImates source code, model checkpoints, or gesture assets; the integration communicates with its local producer process through the documented JSON-lines protocol.

The upstream OpenANImates source repository is distributed under the MIT License.

Copyright (c) 2026 OpenANImates contributors

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

Source: https://github.com/howdeploy/OpenANImates
