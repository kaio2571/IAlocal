# Achados da auditoria estrutural

Base: main em b8f1bcc10a462bb1fda921e304cfc5f076e7dfb5. Auditoria estática; nenhum runtime foi alterado. P1/P2/P3 é prioridade sugerida para engenharia, não severidade de vulnerabilidade confirmada.

## P2 — Concentração de responsabilidade em módulos centrais

Evidência:
- agent/ialocal_agent.py: cerca de 8.605 linhas; servidor HTTP, allowlists, inventário, composição de serviços e integração.
- agent/agents_runtime.py: cerca de 3.651 linhas; runtime/fachadas e compatibilidade.
- agent/backend/agents/team_orchestrator.py: cerca de 2.832 linhas.
- agent/llama_cpp_runtime.py: cerca de 2.916 linhas.
- agent/engine_contracts.py: cerca de 2.196 linhas.
- agent/conversation_memory.py: cerca de 1.685 linhas.
- assets/app.js: cerca de 11.066 linhas.
- launcher/src/ui.rs: cerca de 2.371 linhas.

Risco: raio de impacto elevado, custo de revisão e concentração de conhecimento. Tamanho isolado não prova defeito.

Recomendação: extrações verticais e incrementais, com contratos, preservação de fachadas, testes de import boundary e CI por domínio. Não reescrever nem mover módulos apenas por contagem de linhas.

## P2 — Migração das rotas HTTP não concluída

Evidência: existem nove handlers em agent/backend/api/routes, mas agent/ialocal_agent.py ainda contém o servidor/handler e a allowlist explícita de POST. O próprio agent/http_router.py declara que o registry é aditivo e as rotas antigas permanecem no AgentHandler.

Risco: coexistem padrões de dispatch e autorização; uma migração parcial pode deixar handler, teste, manifesto ou controle HTTP divergentes.

Recomendação: inventário de método/caminho/handler/autorização/schema/teste; migração por domínio; manter a allowlist e os testes de regressão. Evitar autorização genérica por prefixo.

## P2 — Dependência residual entre orquestrador novo e runtime legado

Evidência: backend/agents/team_planning.py recebe contratos por injeção e não importa agents_runtime.py. backend/agents/team_orchestrator.py ainda importa símbolos do runtime legado.

Risco: o domínio de orquestração ainda não é completamente isolado da fachada antiga.

Recomendação: identificar cada símbolo importado, mover contratos puros para módulos neutros e manter wrappers até que todos os consumidores estejam migrados. Testar a fronteira de importação.

## P2 — Análise estática parcial

Evidência: Ruff está limitado às regras E4/E7/E9/F. Mypy analisa apenas http_router.py, openai_compat.py, mcp_server.py e artifact_integrity.py, com follow_imports=skip e ignore_missing_imports=true. O workflow compila todas as fontes Python, mas não roda lint/type-check em todos os módulos.

Risco: sintaxe verificada não significa tipos/contratos estáticos verificados em toda a base.

Recomendação: expandir Ruff/Mypy por domínios, medindo o baseline e justificando exclusões antes de impor um gate global.

## P2 — Escopo ambíguo da detecção Rust no manifesto

Evidência: agent/environment-manifest.json marca Rust como not_in_project, scope repository-baseline e afirma que o checkout não contém fontes Rust/Cargo. No mesmo commit existem launcher/Cargo.toml, launcher/Cargo.lock e nove fontes Rust em launcher/src.

Interpretação: se a afirmação é sobre o repositório inteiro, está errada; se descreve apenas o Agent instalável, o scope repository-baseline é ambíguo.

Recomendação: definir o escopo do diagnóstico. Para o Agent, usar um escopo como agent-runtime e explicar que o Launcher é componente separado; para o repositório, reconhecer o toolchain Rust. Não alterar o manifesto nesta PR documental.

## P2/P3 — Versão MCP diferente da versão do Agent

Evidência: ialocal_agent.py e environment-manifest.json anunciam Agent 0.31.96, enquanto mcp_server.py define a versão de serverInfo como 0.31.89.

Risco: clientes MCP podem observar versão diferente da versão do serviço hospedeiro, prejudicando diagnóstico. Pode haver uma política intencional de versão independente, mas ela não está explícita.

Recomendação: confirmar semântica esperada de serverInfo; centralizar versão ou declarar política separada e criar teste para evitar drift acidental.

## P3 — Recursos CDN tornam parte do Chat dependente de rede

Evidência: pages/chat.html carrega markdown-it 14.3.3, Highlight.js 11.12.0 e KaTeX 0.19.1 do jsDelivr.

Risco: a renderização do Chat tem dependência de disponibilidade externa e distribuição CDN. Inferência local não torna a aplicação inteira offline/air-gapped.

Recomendação: decidir política offline/supply chain; se necessário, hospedar os pacotes localmente, conferir licenças e definir integridade dos assets.

## P3 — Shell web compartilhado e CSS global aumentam acoplamento

Evidência: várias páginas carregam assets/app.js e assets/app.css; app.js tem cerca de 11 mil linhas. Já existem módulos especializados para Agents, CodeHub, Engine, Image Studio, Model Studio e avatar.

Risco: mudanças globais podem afetar páginas não relacionadas ao ticket e CSS compartilhado pode produzir regressões transversais.

Recomendação: manter contratos globais pequenos, colocar comportamento específico em módulos próprios, CSS de domínio em folhas dedicadas e testes por página.

## P3 — Contratos da IA Engine não equivalem a serviços implementados

Evidência: engine_contracts.py e docs/architecture/ia-engine-core-v1.md definem contratos e planos. A documentação do Agent já ressalta que Asset Registry/Object Store, Worker Runtime/scheduler, coordenação de recursos, Training Engine e Evaluation workers ainda são etapas de implementação separadas.

Risco: schema ou especificação pode ser interpretado como funcionalidade operacional pronta.

Recomendação: rotular capacidade como implementada/testada, parcial, contrato-only ou planejada. Preservar essas distinções no README e nos docs de produto.

## Pontos fortes constatados

- Agent atende em loopback 127.0.0.1:47653 e há validação explícita de Host/Origin/client header e allowlist de POST.
- Manifesto de ambiente versionado e validado no workflow de instalação.
- Crescente separação entre planejamento, política de paralelismo e orquestração de equipes.
- Admissão de concorrência considera RAM/KV/VRAM e retorna ao modo serial quando a evidência é insuficiente.
- Controles de GPU e telemetria têm fronteiras distintas.
- Vários runtimes usam commits upstream pinados, hashes, limites e publicação atômica.
- Validação estática e execução isolada de artefatos são etapas separadas.
- Build Arch do Launcher é executado no CI como usuário não privilegiado.
- Testes estão organizados entre unitários Python, contratos JS, browser, runtimes e integração de avatar.

## O que não foi alterado

Esta documentação não altera lógica Python/JavaScript/Rust, rotas, permissões, manifesto, versões, contratos, dependências, testes, dados, systemd, parâmetros de GPU, instalação, modelos ou executores. Cada recomendação requer uma proposta de implementação própria com escopo, testes e CI.
