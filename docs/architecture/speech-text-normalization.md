# Normalização de texto para TTS

**Componente:** `agent/speech_text.py`  
**Domínio:** preparação textual para síntese de voz local  
**Tipo:** módulo puro de utilitários  
**API:** `normalize_speech_text(value: str) -> str`

## Responsabilidade

Remover sequências pictográficas de emoji do texto encaminhado ao mecanismo local de text-to-speech (TTS), preservando palavras, acentos, números, unidades, pontuação e símbolos que estejam em apresentação textual.

O módulo contém somente a política de reconhecimento/remoção de pictogramas e a normalização de espaços e pontuação resultante. Não inicializa mecanismos de voz, processos, modelos, rede, servidor HTTP ou estado global do Agent.

## Fronteira e dependências

- Depende apenas da biblioteca padrão Python (`re`).
- Não importa `ialocal_agent`, runtimes de voz, serviços, hardware ou armazenamento.
- Pode ser importado e testado isoladamente.
- `agent/ialocal_agent.py` importa `normalize_speech_text` de `speech_text` e mantém o símbolo disponível no módulo principal. Assim, chamadas existentes por `ialocal_agent.normalize_speech_text` continuam válidas.
- A chamada do normalizador no caminho de fala permanece no mesmo ponto do fluxo; a extração não altera seleção de modelo, geração de áudio, streaming, avatar ou protocolo.

## Contrato funcional

1. Entrada textual sem pictogramas permanece semanticamente inalterada, exceto pela compactação de espaços já definida pela implementação.
2. Sequências de emoji, incluindo modificadores de tom de pele, ZWJ, bandeiras e keycaps, são removidas antes do TTS.
3. Espaços residuais são compactados e espaços antes de pontuação terminal/intermediária são removidos.
4. Símbolos em apresentação textual, como `©` e `™`, permanecem no texto quando não estão explicitamente marcados com apresentação emoji.
5. Entrada vazia ou falsy resulta em string vazia, conforme o contrato histórico.

Esta função não é um parser Unicode geral, não implementa segmentação completa de grafemas e não substitui normalização linguística, tokenização ou pré-processamento específico de um mecanismo TTS.

## Verificação

- Testes unitários diretos em `agent/tests/test_speech_text.py`, sem importar o servidor principal.
- Teste de compatibilidade em `agent/tests/test_agent.py`, verificando que o símbolo continua exposto pela fachada `ialocal_agent`.
- Teste de integração de avatar/voz em `tests/avatar-integration.test.cjs`, verificando que a implementação está no módulo dedicado e o ponto de chamada continua no Agent.
- O workflow `IAlocal Agent tests` compila os fontes Python, executa Ruff no módulo novo e descobre toda a suíte `agent/tests`.

## Não objetivos e compatibilidade

Não há alteração de endpoint, payload, schema, arquivo de configuração, manifesto, dependência externa, versão do Agent ou comportamento de síntese. A mudança é uma extração estrutural, mantendo a função pública usada pelo Agent.
