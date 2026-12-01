# Proveniência dos ícones — pacote atualizado ezyZip.zip

Fonte: arquivo fornecido pelo usuário `ezyZip.zip` (SHA-256 `8aab8864e45f8abe1cac6fac416981cbf4c3774f70d8777a3f35835e9babfccc`). O pacote contém 36 PNGs RGBA de 1024×1024 e README.

## Regra obrigatória de associação

Um ícone só pode ser aplicado a um card quando o nome da marca identificado no PNG corresponde à marca do próprio card. Não associar por semelhança, fornecedor relacionado, empresa-mãe, runtime ou conveniência. Quando não houver card da mesma marca, o ativo permanece sem uso no catálogo. Cards sem correspondência usam monograma neutro.

## Ativos integrados nesta revisão

| Card | Marca | Arquivo de origem | Ativo local |
|---|---|---|---|
| Modelos Qwen | Qwen | `Qwen.png` | `qwen.webp` |
| Qwen3-TTS 0.6B | Qwen TTS | `Qwen_tts.png` | `qwen-tts.webp` |
| Modelos DeepSeek | DeepSeek | `10 — DeepSeek.png` | `deepseek.webp` |
| FLUX.1 Schnell / FLUX.1 Dev | Black Forest Labs | `16_Black_Forest_Labs.png` | `black-forest-labs.webp` (já existente) |

Os três novos ativos foram convertidos para WebP transparente de 64×64 para uso nos cards; o conteúdo visual é derivado dos PNGs fornecidos. Qwen e Qwen TTS possuem chaves distintas para evitar que o símbolo de uma família seja reutilizado na outra.

## Ativos sem card correspondente nesta revisão

OpenAI, Google Gemini, Anthropic/Claude, NVIDIA, Microsoft Copilot, Meta AI, Suno, Midjourney, Pika, Firefly, Cursor, Runway, BRIA, Udio, MiniMax, ACE-Step, ElevenLabs, AssemblyAI, Hugging Face, Docker, AMD Radeon, Ollama, ComfyUI, AUTOMATIC1111, PyTorch e Gradio permanecem sem associação quando não existe card da mesma marca/ferramenta nos catálogos de modelos atuais.

Piper, eSpeak NG, Kokoro, Coqui, F5-TTS, GPT-SoVITS, CosyVoice, Fish Audio, Gemma, Llama, Nomic, Stability AI, PixArt e Playground também não recebem ícones de marcas diferentes.

## Renderização e fallback

Os cards de modelos gerais e de mídia usam o mesmo renderizador de identidade visual. Ativos locais são carregados por chave exata; falhas de carregamento retornam ao monograma. Não há busca remota de logos.

## Integridade e licenças

Os arquivos-fonte PNG não são alterados no pacote original. Os WebPs integrados são derivados locais otimizados. O ZIP não declara licença específica para as marcas; não atribuir GPL-3.0 ou outra licença de software aos logotipos. As marcas pertencem aos respectivos titulares.


## Associação visual corrigida — catálogo especializado

Os SVGs locais abaixo já existiam no repositório, mas não estavam registrados no carregador de marcas. A integração foi corrigida para usar as chaves exatas emitidas pelos cards:

| Card / marca | Chave do catálogo | Ativo local |
|---|---|---|
| Piper TTS | `piper` | `piper.svg` |
| eSpeak NG | `espeak` | `espeak.svg` |
| Kokoro TTS | `kokoro` | `kokoro.svg` |
| XTTS-v2 / Coqui | `coqui` | `coqui.svg` |
| F5-TTS | `f5` | `f5.svg` |
| GPT-SoVITS | `gpt-sovits` | `gpt-sovits.svg` |
| CosyVoice 3 | `cosyvoice` | `cosyvoice.svg` |
| Fish Speech S2 Pro | `fishaudio` | `fishaudio.svg` |
| Stable Diffusion / Stability AI | `stability` | `stability.svg` |
| PixArt | `pixart` | `pixart.svg` |
| Playground | `playground` | `playground.svg` |

O carregador observa a criação dinâmica dos cards e substitui o monograma pelo SVG local correspondente. Se a imagem falhar, o renderizador original mantém o fallback textual. Nenhum arquivo de imagem foi recriado ou associado a uma marca diferente.
