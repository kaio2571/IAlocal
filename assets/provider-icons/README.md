# Provider icons

This directory contains the **26 provider marks currently mapped by the IAlocal model catalog**, selected from the canonical collection in `IARoadMap-for-Projects/resources/icon-libraries/provider-icons/`.

- Source archive: `icons.tar.gz`
- Source archive SHA-256: `d5de20a547b91c705ec90a4b5102c55861f6551e516efaa27618543d30fbbb9f`
- Source collection: 1,001 SVG files
- Imported here: 26 SVG files used by current provider mappings
- The remaining collection is not copied into IAlocal because those marks are not currently mapped to catalog providers.

## Integration

Provider-to-file mappings are kept in `assets/app.js` and `assets/model-brand-icons.js`. The renderer prefers these canonical SVGs, then falls back to the existing model-specific marks in `assets/model-brands/`, and finally to a neutral monogram. Monochrome SVGs are inverted for contrast on the dark card surface.

Exact model identities are preserved: for example, Llama uses the Meta mark; Qwen TTS, Piper, Kokoro, F5-TTS, PixArt, Playground, eSpeak NG, GPT-SoVITS and CosyVoice retain their dedicated legacy assets or neutral fallback where no exact provider mark exists in this pack. No inference is made from visual similarity.

## Rights and attribution

The source archive does not establish a license for the third-party logos. Their respective names and marks remain the property of their owners. This import does **not** relicense those assets under GPL-2.0 or GPL-3.0. Verify upstream trademark and redistribution terms before redistributing the icons outside this project.

The original SVG files were copied byte-for-byte from the supplied archive. See `manifest.json` for per-file sizes and SHA-256 checksums.
