# Automação adaptativa do runtime llama.cpp — 09/12/2026

## Objetivo

Reduzir a carga operacional do painel **Modelos → Runtime llama.cpp**, mantendo a execução local explícita, a identidade do GGUF, as margens de segurança e o Qwen3-Coder-Next F16 como alvo de homologação.

A automação coordena capacidades já existentes do Agent/runtime. Ela não cria um segundo gerenciador de serviços, não instala pacotes globais, não usa sudo e não carrega modelos ao abrir a página.

## Princípios aplicados do IA Roadmap

- **Baseline primeiro:** preservar o perfil CPU/demand-paged como referência conservadora.
- **Adaptação por evidência:** consultar o pré-flight real do runtime antes de aplicar contexto, camadas ou cache.
- **Margem inviolável:** tentar contextos menores somente quando o pré-flight acusa pressão; bloquear o carregamento se a pressão persistir em 512 tokens.
- **Experimentos isolados:** avaliar Vulkan + 4 camadas GPU + 256 MiB de cache MoE + CPU share 0,0 somente para Qwen3-Next, após o baseline CPU passar e Vulkan/VRAM serem mensuráveis. A aprovação é estimativa, não benchmark.
- **Sem mutação implícita:** não descarregar nem trocar um modelo ou serviço ativo. O usuário precisa descarregar explicitamente o modelo existente.
- **Validação em camadas:** teste unitário/contrato, IA Roadmap V1 estático, Chromium V2 e, separadamente, homologação física no Zyphon.
- **Detalhes avançados recolhidos:** controles manuais começam em “Mostrar detalhes”; o perfil manual requer opt-in explícito.

## Fluxo automatizado

1. O usuário seleciona o GGUF e clica em **Preparar e carregar modelo**.
2. O Agent verifica estado do serviço, inventário e identidade do modelo, binários, patch Qwen3-Next, dependências e estado Vulkan/VRAM.
3. Se necessário, enfileira o build fixado no systemd do usuário e acompanha seu estado. Vulkan é exigido quando o perfil Qwen3-Next ou um offload manual disponível solicita o caminho GPU; sem Vulkan físico, o baseline CPU permanece elegível.
4. O runtime calcula um baseline CPU. Contextos candidatos são avaliados em degraus limitados a partir do contexto inicial (padrão 2.048 tokens) até 1.024 e 512 quando a estimativa acusa pressão. Erros de capacidade recuperáveis permitem tentar um contexto menor; erros de identidade, dependência, integridade ou configuração são propagados.
5. Para Qwen3-Next, se o baseline CPU passar e Vulkan + VRAM livre estiverem disponíveis, o runtime pré-avalia o perfil experimental de 4 camadas GPU, cache MoE de 256 MiB e CPU share 0,0. Se o orçamento GPU não passar, conserva CPU/demand-paged.
6. Se a capacidade ainda indicar pressão, o Agent não inicia o servidor.
7. Caso passe, o Agent inicia o runtime com o perfil aprovado, aguarda a API loopback saudável, executa o smoke test e confirma o resultado persistido antes de anunciar inferência validada.

## Controles e interação

- A ação principal coordena build → recomendação → start → health → smoke test.
- **Descarregar modelo** permanece como ação explícita.
- **Mostrar detalhes** abriga pré-flight, build e smoke test manuais, logs e parâmetros experimentais.
- **Ajustar parâmetros manualmente** desliga a seleção automática do perfil e encaminha os valores informados ao pré-flight. Os gates continuam obrigatórios.
- O modelo GGUF Qwen3-Coder-Next é preferido no seletor quando está no inventário, sem sobrescrever uma escolha anterior do usuário.
- Enquanto uma operação está em curso, o seletor, refresh e controles manuais ficam bloqueados.
- Ao selecionar outro modelo enquanto um runtime gerenciado está ativo, o botão de carregamento fica bloqueado até o descarregamento explícito.

## Gates e evidências

| Gate | Evidência exigida | Estado nesta branch |
|---|---|---|
| Runtime — unitário | Baseline CPU, escolha condicional Vulkan/MoE, contexto adaptativo, pressão persistente e erros não recuperáveis propagados | Implementado; aguarda CI |
| API Agent | `POST /v1/models/gguf/runtime/recommend` usa inventário local e não inicia o runtime | Implementado; aguarda CI |
| UI — contrato estático | Uma ação primária, disclosure recolhido, opt-in manual e proteções contra troca | Implementado; aguarda Node/CI |
| IA Roadmap V1 | Validador estático canônico fixado pelo workflow web | Pendente da CI desta branch |
| IA Roadmap V2 | Chromium real, ordem build → recommend → start → smoke test, disclosure por teclado/toque, responsividade e proteção contra troca | Teste adicionado; pendente da CI |
| Zyphon / Qwen3-Coder-Next F16 | Build real, pre-flight, carregamento, smoke test, marcadores, RSS/PSS, cgroup, CPU/GPU/VRAM, I/O, TTFT, tokens/s e qualidade | **NOT_RUN** |
| V3 acessibilidade ampla | Axe/teclado/leitor de tela e avaliação manual proporcional ao risco | **NOT_RUN** |

## Limites de afirmação

- CI e Chromium mockado validam o contrato da automação; não demonstram que os pesos F16 carregam ou inferem no Zyphon.
- A estimativa de RAM/VRAM não substitui RSS/PSS, `memory.current`, telemetria de VRAM e I/O durante a inferência.
- O perfil Vulkan/MoE é experimental. Nenhum ganho de velocidade ou qualidade é prometido antes de medição A/B no mesmo host.
- Nenhuma opção de automação muda o GGUF, quantiza pesos ou move shards.
- O usuário mantém controle explícito para iniciar e descarregar o runtime.

## Próxima unidade

Concluir V1/V2 no CI do HEAD final; em seguida, executar a homologação D2 no Zyphon com o identificador do Qwen3-Coder-Next F16 já registrado no inventário. Comparar baseline CPU/demand-paged e o perfil Vulkan experimental com o mesmo prompt e medições. Não promover o perfil experimental como padrão de desempenho até evidência física.
