# Third-party notices

## Lucide Icons

IAlocal bundles inline SVG paths from [Lucide](https://lucide.dev/) for interface navigation.

Copyright (c) 2024 Lucide Contributors

Licensed under the ISC License:

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION
OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN
CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.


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


## Local speech synthesis — Kokoro and MediaPipe

The optional local speech component downloads and executes the following upstream packages and model bundle on the user's computer:

| Component | Upstream | Declared license | Use |
|---|---|---|---|
| Kokoro-82M LiteRT bundle | [litert-community/Kokoro-82M](https://huggingface.co/litert-community/Kokoro-82M) | Apache-2.0 (verify exact model revision metadata) | Portuguese (Brazil) speech synthesis |
| MediaPipe Tasks Audio | [google-ai-edge/mediapipe](https://github.com/google-ai-edge/mediapipe) | Apache-2.0 | Text-to-speech runtime |
| Hugging Face Hub Python client | [huggingface/huggingface_hub](https://github.com/huggingface/huggingface_hub) | Apache-2.0 | Model acquisition |
| NumPy | [numpy/numpy](https://github.com/numpy/numpy) | BSD-3-Clause | PCM array handling |

The model weights are not committed to this repository. The installer stores the downloaded bundle locally and records its SHA-256 digest. Confirm the license and notices for the exact upstream revision and installed dependency versions when preparing a release. This notice does not relicense any third-party component.
