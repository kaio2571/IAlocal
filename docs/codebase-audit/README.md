# Auditoria estrutural do IAlocal

Snapshot: main em b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5.
Agent: 0.31.96. Manifesto: 1.1.18.

## Inventário

- 500 entradas na árvore Git: 469 arquivos e 31 diretórios.
- 317 arquivos de código.
- 99 fontes Python de produção do Agent: 83 na raiz e 16 em backend.
- 151 arquivos de teste e 4 benchmarks.
- 15 páginas HTML, 20 módulos JS/MJS, 12 CSS e 9 fontes Rust.

## Método

Árvore consultada recursivamente; descrições sintetizadas a partir de docstrings, símbolos, imports e consumidores. Não houve execução local desta auditoria. O escopo é exclusivamente a main no SHA acima; PRs ainda abertas estão fora dele.

## Documentos

- [Pastas](folders.md)
- [Módulos do Agent](agent-modules.md)
- [Frontend e Launcher](frontend-and-launcher.md)
- [Testes e CI](tests-and-ci.md)
- [Achados](findings.md)

Esta é uma documentação estática e não modifica o comportamento do IAlocal.

## Evolução após o snapshot

Os números e inventários acima descrevem exclusivamente o commit-base indicado no início deste arquivo; eles não são uma contagem dinâmica da árvore atual. Modularizações posteriores são registradas separadamente para preservar a rastreabilidade histórica.

- [Normalização de texto para TTS](../architecture/speech-text-normalization.md): extração da função pura de normalização do módulo principal para `agent/speech_text.py`, mantendo o acesso legado por `ialocal_agent.normalize_speech_text`.
