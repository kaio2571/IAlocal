# Consolidação das nove frentes do IAlocal — IA Roadmap

**Data:** 2026-12-03  
**Branch:** `integration/ia-roadmap-nine-workstreams-2026-12-03`  
**Base:** `main` em `942d7d9e65808971411b707a1f239f6d34b08495`  
**Estado:** proposta integrada em Draft; ainda não mergeada.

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

- O manifesto curado é preservado e ampliado para 28 ativos locais; os dois mapeamentos adicionais são LM Studio e Perplexity.
- O loader usa correspondência explícita por chave de marca; aliases não são inferidos por semelhança.
- O importador genérico de ZIP da branch original **não é portado nesta etapa**: precisa de limites de tamanho compactado/descompactado e por entrada, rejeição de path traversal, symlinks e arquivos duplicados, validação XML/SVG, hashes e revisão de proveniência. A coleção de logos não concede uma licença coletiva de redistribuição. A GPL-3.0 do projeto aplica-se ao código, não às marcas de terceiros.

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
| V0 — inspeção e snapshot | Base SHA, PRs e sobreposições identificadas | **PASS** |
| V1 — implementação estática | Branch integrada, arquivos e testes adicionados | **PASS** após inspeção dos diffs; CI desta branch ainda pendente |
| Python 3.10 | Unit/security tests do Agent e novos módulos | **PASS** — 383 testes |
| Python 3.12 | Unit/security tests do Agent e novos módulos | **PASS** — 383 testes |
| Node/browser contracts | Sintaxe JS, contrato do Avatar e testes web | **PASS** |
| IA Roadmap web validator V1 | Workflow faz checkout do IA Roadmap no commit fixado e executa `web_site_validator.py` para `pages/chat.html` | **PASS** |
| V2 — browser E2E | Chromium smoke test Playwright do Chat/composer | **PASS** para o Chat; não cobre todo o Estúdio, Loja ou workspace de Agentes |
| V3 — visual/accessibility | Viewports, teclado, leitores de tela, regressão visual ampla | **NOT_RUN** fora dos checks pontuais existentes |
| Zyphon — hardware real | Agent, TTS, ComfyUI, CPU/RAM/VRAM, estabilidade | **NOT_RUN** |
| Direitos dos logos | Proveniência e termos dos titulares | **PARTIAL**; manifesto documenta origem, mas não concede redistribuição |

**Critério de promoção:** a PR permanece Draft até CI desta branch estar verde, diff ser revisado e gates de navegador/hardware aplicáveis serem executados. CI verde não substitui validação física; nenhuma compatibilidade AMD ou performance é inferida apenas do código.


A workflow `.github/workflows/chat-composer-web-quality.yml` fixa o IA Roadmap validator no commit `963e40b5ec53897425aa2fbb0cea60c9ef0b1afe`, gera JSON e roda Chromium/Playwright. Seu escopo é `pages/chat.html` e os smoke tests do composer. Não generalizar esse resultado para as outras páginas ou para conformidade WCAG integral.


### Evidência CI desta consolidação

- Commit validado: `5c72a7eb083d136492041495e399d0f6f7b70359`.
- Agent tests: [Python 3.10/3.12 — run 47098806626](https://github.com/kaio2571/IAlocal/actions/runs/47098806626), 383 testes em cada matriz, ambos PASS.
- IA Roadmap V1 + Chromium V2: [run 47098806717](https://github.com/kaio2571/IAlocal/actions/runs/47098806717), PASS; artefato `chat-composer-web-quality` gerado.
- Avatar JS + contrato: [run 47098806674](https://github.com/kaio2571/IAlocal/actions/runs/47098806674), PASS.
- Esses resultados comprovam CI e smoke test do Chat; não substituem V3 completo, nem validação física em Zyphon.

## Licença

O código-fonte do IAlocal permanece sob GPL-3.0 conforme o arquivo `LICENSE` do repositório. Modelos, checkpoints, logos, marcas, assets MetaHuman e componentes upstream mantêm seus próprios termos; verificar cada recurso antes de redistribuir.
