# Kokoro TTS — IAlocal

## Estado
Primeira integração do serviço residente. O bundle e as dependências são instalados fora do Git. A síntese real e o desempenho precisam ser validados em cada host.

## Componentes
- `kokoro_server.py`: serviço HTTP local em `127.0.0.1:47654`.
- `install-tts.sh`: cria ambiente virtual isolado, instala MediaPipe Tasks, baixa o bundle CPU Kokoro e registra serviço systemd de usuário.
- Modelo: `litert-community/Kokoro-82M/kokoro_int8_fp16.litertlm`.
- Idioma: `pt-BR`; vozes: `pf_dora`, `pm_alex`, `pm_santa`.
- PCM: mono, float32 little-endian, 24 kHz.
- Transporte: NDJSON com amostras PCM em Base64 e timestamps por palavra.

## Contrato HTTP
- `GET /health`: readiness, modelo, voz e formato de áudio.
- `POST /v1/speech`: JSON `{"text":"...","voice_id":"pf_dora"}`.
- `POST /v1/cancel`: cancels an in-flight synthesis through MediaPipe `TextToSpeech.cancel()`.
- Cabeçalhos obrigatórios: `Origin: https://kaio2571.github.io` e `X-IAlocal-Client: web-v1`.
- A resposta contém eventos `audio` e termina com `complete`; erros são normalizados.

O serviço escuta somente em loopback. Chamadas de síntese são serializadas para não assumir thread-safety do runtime. A desconexão do cliente interrompe a entrega. O endpoint `/v1/cancel` também chama a API documentada `TextToSpeech.cancel()` para cancelar a síntese em andamento.

## Segurança
- Sem bind público, autenticação externa ou acesso a arquivos solicitado pelo cliente.
- Tamanho do corpo limitado, texto limitado a 6000 caracteres, vozes allowlisted.
- Modelo não é versionado no Git; hash SHA-256 é registrado no armazenamento local.
- Ambiente virtual separado do agente e do Ollama.

## Instalação
O instalador principal chama este provisionador após instalar o agente. O provisionador pode também ser executado manualmente pelo agente de instalação com as variáveis `IALOCAL_AI_ROOT` e `IALOCAL_AGENT_APP`.

## Gates pendentes
- [ ] Instalação MediaPipe confirmada em Arch Linux / Python suportado.
- [ ] Download do bundle e SHA-256 verificados.
- [ ] `/health` retorna ready.
- [ ] Três vozes sintetizam corretamente em pt-BR.
- [ ] Streaming NDJSON reproduzível e sem áudio truncado.
- [ ] Cancelamento imediato confirmado durante síntese real.
- [ ] Benchmark TTFA/RTF/RSS/CPU.
- [ ] Integração no navegador e sincronização facial com o relógio de áudio.
- [ ] Teste real de interrupção e concorrência.
