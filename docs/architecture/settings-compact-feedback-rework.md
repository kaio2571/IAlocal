# Settings compact rework — decisão e auditoria

**Data:** 29 de dezembro de 2026  
**Base da alteração:** `main` em `ccd16d351ec01969f9f4b02296a1efc2c11101b5`  
**Branch de trabalho:** `feat/settings-compact-feedback-rework`  
**Escopo:** página `pages/setup.html`, estilos exclusivos `assets/settings.css`, feedback no `assets/app.js` e persistência local do avatar em `assets/avatar/avatar-settings.mjs`.

## 1. Objetivo

Reduzir a densidade visual da página Configuração sem remover capacidades, alterar contratos da API local ou modificar os comportamentos dos serviços. O objetivo é facilitar três tarefas do usuário:

1. localizar rapidamente a família de configuração desejada;
2. entender o valor atual e o estado real da operação;
3. distinguir uma escolha ainda não aplicada de uma mudança persistida e confirmada.

A reforma não pretende esconder funções avançadas. Detalhes de armazenamento, comandos de permissão e explicações técnicas continuam disponíveis em disclosures nativos, com teclado e leitor de tela.

## 2. Diagnóstico da interface anterior

A página já estava organizada em cinco destinos (Básicas, Avatar facial, Ambiente, Hardware e Manutenção) e possuía vários contratos de UI, incluindo preferências locais, controle de voz, avatar, diagnóstico de ambiente, provisionador, Ollama, limites AMDGPU, ventoinha, instalador e atualização do Agent.

A principal fricção identificada não era falta de recursos, mas excesso de altura e de elementos concorrentes:

- cartões, ícones e descrições usavam espaçamento maior do que o necessário para controles compactos;
- o caminho de persistência local ficava permanentemente na superfície principal;
- comandos de permissão e diagnósticos de baixo uso ocupavam o mesmo nível visual dos controles diários;
- controles de GPU e Ollama não tinham uma representação única e sucinta que separasse valor selecionado, gravação e confirmação pelo serviço/driver;
- as configurações do avatar eram persistidas em IndexedDB, mas não tinham feedback independente da mensagem de carregamento da prévia.

## 3. Decisões de UX

### 3.1 Hierarquia e densidade

- Reduzir espaçamentos de cabeçalho, navegação, seções, cartões, controles e telemetria apenas no contexto `body[data-page="setup"]`.
- Manter os cinco destinos existentes; em telas menores a navegação continua em duas colunas.
- Usar superfícies neutras, bordas discretas e tipografia compacta. Não introduzir gradientes, brilho ou animação decorativa.
- Manter cartões sem elevação de hover. O foco de teclado ganha contorno visível.
- Respeitar `prefers-reduced-motion`.

Os valores compactos foram aplicados como overrides locais no fim de `assets/settings.css`. Não foram alterados tokens globais nem folhas compartilhadas por outras páginas.

### 3.2 Detalhes recolhíveis

Os elementos técnicos de consulta menos frequente passam a ficar dentro de `<details>` nativo:

- caminho do arquivo local de preferências e ação de copiar;
- diagnóstico e comando de permissão do power cap AMDGPU;
- diagnóstico e comando de permissão PWM da ventoinha.

Os IDs usados pelo Agent e pelos handlers foram preservados. Quando a API informa que a permissão é necessária, o estado resumido continua visível e a seção de detalhes contém o comando fornecido pelo Agent. O rework não cria nem recomenda comandos privilegiados novos.

### 3.3 Estados visuais com semântica explícita

As linhas de feedback usam `role="status"`, `aria-live="polite"` e texto explícito. Cor não é o único indicador.

| Estado | Significado | Uso |
|---|---|---|
| `loading` | ainda consultando | leitura inicial do Agent, driver ou IndexedDB |
| `saving` | operação enviada/em gravação | preferências locais, perfil Ollama, GPU power ou ventoinha |
| `saved` | persistência ou sincronização confirmada | Agent, IndexedDB ou resposta confirmada do controlador |
| `pending` | valor salvo ou editado, mas ainda sem confirmação final | alteração de slider, aplicação pendente no driver ou serviço térmico |
| `error` | ação ou diagnóstico falhou | erro retornado pelo serviço, driver ou armazenamento |
| `unknown` | sem evidência suficiente | configuração ainda não persistida ou estado não confirmado |

As cores são discretas: verde para confirmação, âmbar para pendência, vermelho para erro e cinza/neutro para consulta não concluída. Cada estado mantém uma mensagem legível.

## 4. Fronteiras de persistência e aplicação

Esta distinção é essencial; os diferentes controles não compartilham um único mecanismo de gravação.

### Preferências gerais

`saveLocalPreference()` grava primeiro o espelho local e a fila pendente no navegador. Quando o Agent está disponível, envia o patch para o armazenamento durável do computador. O cartão global agora mostra `saving` durante a escrita, `saved` quando o Agent confirma e `pending/offline` quando a alteração só está no navegador.

O estado offline não é apresentado como gravação durável no computador. A fila continua responsável por sincronizar as alterações quando o Agent voltar.

### Avatar

As configurações do avatar são armazenadas em IndexedDB através de `AvatarStore.saveSettings()`. O novo feedback informa que a gravação foi concluída neste navegador; não afirma que houve escrita no arquivo de preferências do Agent ou sincronização entre dispositivos.

Falhas de IndexedDB são capturadas e exibidas na linha de status do avatar, sem deixar uma rejeição não tratada nos listeners de controles.

### GPU power cap

O número ao lado do slider representa o valor escolhido. O feedback mantém separadas três referências: valor selecionado, preferência persistida e `current_percent` lido do driver. O slider passa para `pending` quando o valor escolhido diverge da referência; a preferência só aparece como confirmada quando o driver informa o mesmo percentual salvo e não há aplicação pendente.

Se o Agent confirmar que salvou, mas o driver não aceitar, ainda não permitir a aplicação ou devolver uma leitura diferente, o estado permanece pendente. Se o driver não disponibilizar o controle, nenhuma alteração física é presumida.

### Ventoinha AMDGPU

A interface compara enabled, perfil e teto de RPM escolhidos com os valores devolvidos pela API. A ausência de um teto salvo explícito usa como baseline o máximo informado pelo driver, evitando deixar uma mudança de RPM sem detecção.

A confirmação de controle adaptativo ativo depende do campo de serviço ativo devolvido pelo Agent. Se as preferências forem salvas, mas o serviço ainda não estiver ativo, a mensagem continua pendente. Falhas de serviço ou permissão permanecem erros, com diagnóstico detalhado recolhível.

### Perfil Ollama

Os valores editados são comparados com as variáveis usadas como baseline pelo diagnóstico retornado. Alterar um seletor exibe pendência. A ação de aplicar mantém a confirmação já existente, incluindo aviso de reinício do serviço do usuário e confirmação do usuário.

Depois do POST bem-sucedido, o texto diferencia perfil persistido de processo efetivamente usando as novas variáveis. O diagnóstico não presume que a gravação do drop-in prove, por si só, o ambiente do processo.

O rework não altera unidades systemd globais, não gerencia serviços externos e não contorna as confirmações existentes.

## 5. Arquivos modificados

| Caminho | Alteração |
|---|---|
| `pages/setup.html` | disclosures de armazenamento/permissão e linhas de feedback acessíveis; versões de cache dos ativos atualizadas |
| `assets/settings.css` | overrides compactos locais, feedback por estado, foco e responsividade |
| `assets/app.js` | estado saving para preferências gerais; feedback de GPU power, ventoinha e perfil Ollama |
| `assets/avatar/avatar-settings.mjs` | confirmação/falha da persistência IndexedDB |
| `tests/settings-layout.test.cjs` | contratos dos novos IDs, estados, disclosures e feedback |
| `docs/architecture/settings-compact-feedback-rework.md` | esta decisão e auditoria |

Nenhuma rota HTTP, schema de API, serviço systemd, configuração de Ollama, política de GPU ou arquivo de modelo foi alterado.

## 6. Preservação de contratos

A suíte estrutural existente exige que os IDs dos controles continuem presentes. O rework preserva esses IDs, handlers e chamadas da API local. Os novos IDs são aditivos:

- `gpuPowerPreviewStatus`
- `gpuFanFeedback`
- `avatarSettingsFeedback`
- `ollamaOptimizationFeedback`

Os alvos de cache foram versionados para que o browser não continue usando CSS/JS anterior.

Os detalhes usam elementos HTML nativos e não dependem de hover para abrir. Ícones de marca não foram adicionados nem redesenhados; os controles novos usam texto e um indicador neutro por CSS, evitando introduzir uma fonte de ícones adicional.

## 7. Plano de validação e auditoria

### Testes automatizados

A suíte `tests/settings-layout.test.cjs` continua validando os contratos existentes da página e agora verifica:

- existência dos novos feedbacks e disclosures;
- semântica `role=status`;
- seletores CSS dos estados, foco e movimento reduzido;
- handlers/estados de gravação do Agent, GPU, ventoinha, Ollama e avatar;
- contratos anteriores da página, provisionador, navegação, responsividade e avatar.

O workflow `agent-tests.yml` executa `node tests/settings-layout.test.cjs`, além das matrizes Python 3.10/3.12, verificações de sintaxe e outros contratos do Agent.

O workflow `chat-composer-web-quality.yml` aplica os gates web/IA Roadmap e Chromium/Playwright para os caminhos web incluídos em seu escopo. Os checks próprios da PR devem ser consultados no SHA final; a presença do teste no arquivo não é prova de execução.

### Revisão estática necessária

Antes do merge, conferir:

1. somente os caminhos desta tabela no diff;
2. ausência de IDs duplicados ou IDs antigos removidos;
3. nenhum evento/handler duplicado em controles de GPU;
4. ausência de alterações nas rotas ou payloads existentes;
5. CSS sempre escopado à página de configuração;
6. cache busting compatível com os ativos alterados;
7. nenhum comando de permissão é construído no navegador; os comandos continuam vindo do Agent;
8. resultados finais dos workflows da PR, todos no mesmo SHA.

### Validação visual manual

CI estrutural e Chromium não substituem uma revisão visual de todos os tamanhos. Conferir a página em:

- desktop amplo (1440 px);
- laptop/tablet (1024 px e 768 px);
- celular (390 px e 360 px);
- tema escuro e claro quando suportado pelo shell;
- navegação por teclado, expansão dos disclosures e `prefers-reduced-motion`.

Validar em especial que os textos de estado quebram linha sem sobrepor botões, os comandos longos podem ser lidos/copied, e os cards não ficam excessivamente estreitos.

## 8. Limitações conhecidas

- O feedback no navegador representa a resposta do Agent/driver disponível naquele momento; não é telemetria contínua de hardware.
- A API de GPU power pode confirmar preferência salva enquanto o driver continua sem permissão ou indisponível; a UI mantém essa diferença explícita.
- A confirmação de serviço ativo para a ventoinha não é garantia de temperatura segura em qualquer carga; as leituras térmicas continuam visíveis.
- O perfil Ollama salvo não prova que cada processo/modelo já herdou as novas variáveis. O diagnóstico continua sendo a fonte para o estado do processo.
- O feedback do avatar confirma IndexedDB no navegador atual; não sincroniza automaticamente com outros navegadores.
- A validação física de GPU/driver requer o Zyphon. Esta PR de UX não altera nem valida overclock, power cap, PWM ou desempenho de inferência.

## 9. Critérios de aceite

A rework estará pronta para integração quando:

- todos os checks obrigatórios da PR estiverem verdes no SHA final;
- os testes existentes de settings, avatar, GPU e Ollama continuarem passando;
- o diff permanecer limitado aos seis arquivos identificados;
- revisão visual confirmar desktop e mobile sem regressões;
- nenhuma mensagem disser “aplicado” quando só há valor selecionado ou persistido;
- a documentação for incluída na mesma PR.

## 10. Correção de regressão Chromium

O workflow 52514340726 detectou três colunas computadas em desktop, em vez de cinco. O override compacto substituía `display: grid` por `display: flex`. A correção restaura grid e preserva os breakpoints originais: cinco colunas acima de 1050 px, três até 1050 px e duas até 560 px. A assertion original do Chromium permanece intacta. A validação final depende da nova execução de CI. O aviso secundário de `clearLivePose` permanece sob investigação e não foi alterado nesta correção.

## 11. Preservação do contrato visual do avatar

O workflow 52514854494 avançou além da navegação e detectou raio de 10 px nos painéis do avatar, abaixo do mínimo de 12 px exigido pelo Chromium. Removido o override compacto para preservar os 14 px originais. Nenhuma assertion foi relaxada. A validação executável permanece pendente.
