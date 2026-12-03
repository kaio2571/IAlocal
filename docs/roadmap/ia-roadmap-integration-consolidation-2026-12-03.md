# Consolidação das nove frentes do IAlocal — IA Roadmap

**Data:** 2026-12-03  
**Branch:** `integration/ia-roadmap-nine-workstreams-2026-12-03`  
**Base:** `main` em `942d7d9e65808971411b707a1f239f6d34b08495`  
**Estado:** registro técnico da consolidação proposta na PR #136; as evidências e limitações abaixo correspondem ao último HEAD validado.

## Objetivo e método

Consolidar as PRs #131, #132, #133, #134, #135, #46, #57, #58 e #79 em uma única linha de integração, preservando a `main` como baseline e reaproveitando funcionalidades já absorvidas. Branches antigas não são copiadas integralmente: somente mudanças compatíveis com a arquitetura e os contratos atuais são portadas.

A execução segue os princípios de inspeção antes da edição, snapshot/base imutável, mudanças proporcionais, validação independente, rastreabilidade e declaração explícita de limitações definidos no [IA Roadmap — AGENTS.md](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/AGENTS.md), no [AIVP](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/artifact-intelligence-verification-protocol.md) e na [Norma de Manipulação Inteligente de Código](https://github.com/kaio2571/IARoadMap-for-Projects/blob/main/architecture/intelligent-code-manipulation.md).

## Arquitetura consolidada

### 1. Contexto adaptativo e ingestão de anexos — #131 e #132

- O `adaptive_token_manager` passa a compor as opções de geração do Ollama, considerando a janela de contexto e a reserva de saída.
- O processador de anexos mantém proveniência dos registros-fonte e apresenta ao modelo metadados compactos, hashes, locators e marcadores de cobertura.
- A alteração não transforma análise parcial em cobertura integral: os estados de cobertura permanecem explícitos.
- A documentação de processamento de anexos registra o plano, as evidências e os gates.

### 2. Ciclo de mídia e instalação verificável — #133 e #134

- O inventário de voz combina o estado do instalador com os jobs de download/preparação; a Loja diferencia verificando, baixando, preparando, pronto, baixado/preparável e falha.
- A sincronização do catálogo não rebaixa um modelo já instalado para estado de download após refresh.
- O instalador valida a resposta HTTP real de `/health` depois que o systemd informa serviço ativo, com tentativas limitadas e diagnóstico local em caso de falha.

### 3. Agentes especializados — #46

- O workspace passa a criar áreas separadas para Registry, Profiles, Instances, Memory, Tools, Workflows e Logs.
- A página de Agentes expõe a estrutura e sua finalidade.
- **Limite funcional:** esta etapa estabelece organização e navegação; não declara CRUD completo, execução autônoma, isolamento por processo ou orquestração de agentes como implementados. Esses itens exigem um contrato de runtime separado, permissões explícitas e testes de execução.

### 4. Hardware e adaptação de recursos — #57

- O endpoint `/v1/hardware` e o monitor de hardware da Loja já estavam presentes na `main`, incluindo atualização periódica e pausada quando a página está oculta.
- Essa frente é considerada incorporada pela base e não é reaplicada como uma segunda implementação.
- A compatibilidade exibida é uma estimativa baseada em inventário; não equivale a benchmark nem prova execução de um modelo na GPU.

### 5. Geração local de imagens — #58

- O adaptador ComfyUI, o bridge da biblioteca local, a API do Agent e o Estúdio de Imagens integram a Loja ao backend local.
- O backend só aceita loopback; o transporte ignora proxies e bloqueia redirecionamentos. O bridge restringe os symlinks e o YAML de caminhos ao workspace.
- Solicitações são limitadas e resultados aceitam somente formatos raster aprovados.
- Não há instalação automática do ComfyUI nem promessa de compatibilidade ROCm/Vulkan ou de todos os modelos de imagem.

### 6. Identidade visual dos provedores — #79

- O conjunto de 26 ativos locais que já existia na `main` permanece inalterado; o loader preserva correspondência explícita por chave de marca e aliases não são inferidos por semelhança.
- LM Studio e Perplexity não são adicionados nesta integração: a coleção de origem não concede autorização coletiva de redistribuição, e não há licença individual dos titulares registrada para esses dois SVGs. A interface conserva o fallback textual/monograma até existir autorização verificável.
- O importador genérico de ZIP da branch original **não é portado nesta etapa**: precisa de limites de tamanho compactado/descompactado e por entrada, rejeição de path traversal, symlinks e arquivos duplicados, validação XML/SVG, hashes e revisão de proveniência. A GPL-3.0 do projeto aplica-se ao código, não às marcas de terceiros.

### 7. Avatar de conversa — #135

- O avatar MetaHuman é importado manualmente pelo usuário e permanece no IndexedDB do navegador.
- O iframe usa sandbox sem `allow-same-origin`; a observação das respostas usa clone do stream e não consome a resposta do chat.
- A integração não afirma sincronização labial real com áudio; as expressões são heurísticas e a geração de áudio continua pertencendo ao runtime TTS existente.

## Dependências e ordem lógica

1. Contexto/anexos e contratos do Agent.
2. Inventário de mídia e instalação verificável.
3. Workspace de modelos/agentes e governança de recursos.
4. Adaptadores locais (voz/imagem) conectados ao Agent.
5. Interface (Loja, Agentes, Chat, Estúdio e Avatar).
6. CI por Python/Node, depois navegador e validação física.

As frentes #57 e parte da #79 são reutilização da base já existente, não novas implementações paralelas. A #46 é um scaffold organizacional, não uma capacidade de execução pronta.

## Segurança e governança

- O Agent permanece local e conserva os contratos existentes de Host, Origin e cabeçalho de cliente.
- O ComfyUI não é exposto por uma porta pública; o adaptador não usa proxies nem segue redirects.
- Downloads, recibos e modelos ficam em áreas específicas do workspace; não se movem pesos do Ollama.
- Segredos não devem ser armazenados no frontend, logs de agente ou perfis de agentes.
- Os logos mantêm proveniência e ressalva de direitos de marca. Nenhum ativo gráfico ganha automaticamente licença GPL-3.0.
- A proposta permanece em Draft. Não há merge, publicação ou deploy automático.

## Matriz de validação

| Gate | Evidência esperada | Estado nesta revisão |
|---|---|---|
| V0 — baseline e sobreposições | PRs de origem, commit base e capacidades já existentes identificados | **PASS** |
| V1 — IA Roadmap static validator | 14 páginas first-party tocadas, no commit fixado do IA Roadmap | **PASS** — 14 páginas, 0 erros, 6 avisos herdados apenas de recursos externos na página Chat |
| Python 3.10 | Unit/security tests do Agent + Adaptive Token Manager | **PASS** — 390 testes do Agent + 6 testes específicos do Adaptive Token Manager, ambos executados na workflow |
| Python 3.12 | Unit/security tests do Agent + Adaptive Token Manager | **PASS** — 390 testes do Agent + 6 testes específicos do Adaptive Token Manager, ambos executados na workflow |
| Node/browser contracts | Sintaxe JS e contrato de integração do Avatar | **PASS** |
| V2 — Chat/composer | Smoke test Playwright Chromium real | **PASS** |
| V2 — Agentes e Estúdio de Imagens | Chromium, navegação, viewport e fluxo UI → Agent mock → preview | **PASS** em 1440, 768, 390 e 320 px; fluxo de geração simulado, sem ComfyUI real |
| V3 — visual/accessibility amplo | Revisão visual, teclado, leitor de tela e WCAG | **NOT_RUN**; V2 não substitui auditoria WCAG integral |
| Zyphon — hardware real | Agent, TTS, ComfyUI, CPU/RAM/VRAM e estabilidade | **NOT_RUN** |
| Direitos de terceiros | Licenças e proveniência de logos, modelos e assets | **PARTIAL**; manifesto documenta origem, mas não concede redistribuição |

**Critério de promoção:** V1 e V2 aplicáveis, Python 3.10/3.12 e contratos do Avatar devem estar verdes no HEAD promovido. A validação Chromium do Estúdio usa um Agent HTTP mockado e prova somente o contrato da interface. CI verde não substitui teste físico no Zyphon, benchmark AMD/ROCm/Vulkan ou V3 de acessibilidade.

### Avisos V1 herdados e justificados

Os seis avisos concentram-se em dependências CDN já presentes na main antes desta PR: KaTeX CSS, Markdown-It e Highlight.js, além das verificações de origem externa. As URLs têm versões fixadas; KaTeX já usa SRI. Markdown-It e Highlight.js ainda não declaram SRI. Esses avisos não foram suprimidos nem introduzidos por esta consolidação; ficam registrados como dívida de cadeia de suprimentos para adicionar SRI verificado ou hospedar os arquivos localmente.

### Evidência CI desta consolidação

A evidência de CI deve ser lida nos checks da [PR #136](https://github.com/kaio2571/IAlocal/pull/136/checks), sempre vinculada ao HEAD atual. A workflow de Agent executa 390 testes em `agent/tests` e, separadamente, 6 testes de `tests/test_adaptive_token_manager.py` para Python 3.10 e 3.12. O workflow web publica o relatório V1 e a evidência Chromium V2; o workflow do Avatar valida sintaxe e contrato. Não reutilizar resultados de commits anteriores como evidência do HEAD promovido.

O browser test confirma UI e contrato HTTP local simulado; não confirma instalação real do ComfyUI, compatibilidade GPU, desempenho ou estabilidade em hardware. A integração de agentes continua como scaffold organizacional, não runtime autônomo.

## Licença

O código-fonte do IAlocal permanece sob GPL-3.0 conforme o arquivo `LICENSE` do repositório. Modelos, checkpoints, logos, marcas, assets MetaHuman e componentes upstream mantêm seus próprios termos; verificar cada recurso antes de redistribuir.
