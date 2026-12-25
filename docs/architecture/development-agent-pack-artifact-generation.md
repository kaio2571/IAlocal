# Geração de artefatos pela equipe de desenvolvimento

**Estado:** implementação endurecida em revisão; testes de CI e homologação física/visual no Zyphon ainda são gates separados.

## Objetivo

Garantir que a seleção **Equipe de Desenvolvimento · 5 especialistas** continue usando os cinco especialistas também quando a mensagem pede arquivos. A entrega não pode ser considerada concluída apenas porque um modelo retornou três objetos JSON não vazios.

## Fluxo

1. O roteador resolve o pipeline antes de entrar no ramo de geração. A seleção `ialocal-pack:development-five` em `/v1/chat/files/stream` é encaminhada para `development_agent_pack.run_pack_files()`; não existe um bloqueio anterior que torne esse ramo inalcançável.
2. A solicitação, o pipeline resolvido, a versão do Agent e o contrato do artefato são registrados em `generation_trace`.
3. Planejamento, lógica, interface e implementação entregam handoffs ao auditor final; os modelos permanecem sequenciais, com no máximo um runner residente.
4. O auditor final é chamado com JSON Schema (`summary` + `files[]`) e orçamento de saída efetivo.
5. Para ferramentas web pequenas, o contrato compartilhado exige exatamente um `index.html`. O nome também é restringido no schema e canonicalizado no backend; não basta o modelo dizer que entregou um único arquivo.
6. O backend normaliza nomes/linguagens, limita quantidade/tamanho e executa o validador estático em modo fail-closed. O relatório precisa conter resultado global, arquivos e contagem de erros coerentes; qualquer erro bloqueia a publicação.
7. Quando o resultado estático é válido e o HTML é interativo, `artifact_runtime_verifier.py` abre a aplicação em Chromium. Os arquivos são escritos em um diretório temporário, servidos somente por loopback, em contexto isolado, com service workers desabilitados e requisições externas bloqueadas. Para calculadoras, a suíte aciona `7 + 8 =` e divisão por zero.
8. Se o validador estático reprovar, o auditor recebe os achados e pode regenerar o pacote completo uma vez. Se o navegador reprovar, seus erros observados são acrescentados ao relatório e o auditor também pode fazer uma única correção. O runtime de navegador indisponível não é tratado como aprovação nem provoca uma falsa alegação de teste concluído.
9. O pacote corrigido repete as validações estática e dinâmica. A rota faz uma última verificação independente imediatamente antes do evento `complete`. Se qualquer gate não passar, o backend emite erro com diagnóstico e não disponibiliza arquivos como conclusão bem-sucedida.

## Política de formato

Para pequenas ferramentas web (por exemplo, calculadoras) e pedidos explícitos de um único HTML, o contrato limita a saída a exatamente um `index.html` autocontido. CSS e JavaScript ficam em `<style>` e `<script>`. Pedidos explícitos de múltiplos arquivos continuam podendo retornar HTML/CSS/JS separados, mas todas as dependências locais devem estar conectadas.

A regra de HTML único não se aplica a pedidos de outros formatos, como um único script Python, nem sobrescreve pedidos explícitos de vários arquivos.

## Validação do bundle

O módulo `agent/artifact_validator.py` mantém os verificadores por arquivo e acrescenta validação cruzada:
- HTML deve conter documento HTML5 com `html`, `head` e `body`.
- JavaScript inline e externo é analisado como ES module no Node, para detectar `return` ilegal no escopo superior de scripts de navegador.
- Arquivos explicitamente `.cjs` mantêm a análise CommonJS do Node, sem aplicar a regra de browser module.
- CSS passa por uma verificação estrutural limitada (comentários/strings, delimitadores, blocos e separação propriedade/valor).
- HTML que referencia um JS/CSS local deve incluir o arquivo correspondente.
- Arquivos JS/CSS entregues ao lado de HTML não podem ficar órfãos sem referência.
- Referências literais a IDs/classes DOM em JavaScript são comparadas com o HTML.
- Instruções para completar código, marcadores de placeholder e reticências de conteúdo são reprovados.

O relatório distingue erros e avisos. Erros bloqueiam; avisos são apresentados sem alegar falha fatal.

## Verificação funcional em Chromium

HTML com JavaScript ou controles interativos requer o runtime de navegador. O instalador principal não baixa Chromium automaticamente; isso mantém instalação e consumo de armazenamento explícitos. Preparar o ambiente isolado no usuário que executa o Agent:

```bash
# Use o caminho do Workspace de IA mostrado pelo instalador do Agent.
AI_ROOT="/caminho/do/Workspace-de-IA"
bash "$AI_ROOT/Agents/ialocal-agent/app/install-artifact-browser-runtime.sh"
```

Execute o comando com o mesmo usuário não-root que executa o serviço Agent (não use `sudo`). O script cria um ambiente virtual em `Agents/ialocal-agent/browser-verifier`, instala `playwright==1.66.1` e baixa Chromium nesse diretório. Não instala pacotes do sistema, não usa sudo e não altera modelos ou arquivos do usuário. Caso as bibliotecas do sistema necessárias ao Chromium estejam ausentes, a instalação termina com erro explicativo. Reiniciar o Agent após a instalação.

O verificador:
- procura primeiro o Python dedicado e depois o Python do Agent/ambiente configurado;
- executa a prova em subprocesso com timeout e limite de tamanho;
- serve apenas os arquivos do pacote em uma origem loopback temporária;
- permite somente essa origem e esquemas locais `data:`, `blob:` e `about:`; bloqueia HTTP/HTTPS externos, WebSockets, popups, service workers, downloads e permissões;
- limita a origem temporária a 200 requisições e encerra o grupo de processos Chromium/Python no timeout;
- inicia o canal `chromium` (novo modo headless, usando o binário Chromium completo) com sandbox explicitamente habilitado (`chromium_sandbox=True`) e recusa execução do verificador como root;
- coleta exceções JavaScript, erros de console e recursos locais que falharam;
- para calculadoras, exige controles acessíveis e testa soma, subtração, multiplicação, divisão normal e divisão por zero;
- remove o diretório temporário ao terminar.

Se o runtime for necessário e não estiver disponível, o artefato interativo é bloqueado com `browser_verifier_unavailable`. Isso é diferente de uma aplicação aprovada. O verificador genérico comprova carregamento e ausência dos erros observados, mas não substitui uma suíte específica de requisitos para cada tipo de aplicação.

## Limites explícitos

A validação estática não executa o programa. Para HTML interativo, o Chromium adiciona uma prova de carregamento, recursos locais, exceções JavaScript e interações específicas de calculadora. Isso não prova:
- correção semântica de todos os algoritmos ou de todos os fluxos possíveis;
- acessibilidade WCAG completa;
- compatibilidade com todos os navegadores, GPUs, drivers ou resoluções;
- segurança de aplicações que dependam de serviços externos ou backends reais;
- fidelidade visual em dispositivos e configurações diferentes do viewport de teste.

Esses critérios continuam exigindo suites de aceitação específicas, revisão humana e homologação no Zyphon. O backend registra separadamente os checks estáticos e de runtime; não declara testes que não executou.

## Testes de regressão

- `agent/tests/test_artifact_bundle_validator.py`: reproduz os três arquivos enviados, inclusive o comentário `Lógica de cálculo...`, e exige reprovação; valida HTML autocontido, contrato de `index.html`, bundles conectados, IDs ausentes, dependências ausentes e CSS estruturalmente inválido.
- `agent/tests/test_artifact_runtime_verifier.py`: verifica detecção de artefatos interativos, runtime ausente, bloqueio fail-closed e incorporação de falhas dinâmicas ao relatório.
- `agent/tests/test_development_agent_pack_files.py`: verifica schema estruturado, nome canônico, HTML único, múltiplos arquivos explícitos, reparo após erro estático/dinâmico, bloqueio de segunda falha e bloqueio quando Chromium não está instalado.
- `agent/tests/test_agent.py`: verifica resolução do modelo `development-five` para o pipeline de arquivos.
- `tests/chat-structured-files.test.cjs`: verifica alcançabilidade do roteamento, release gate final e contratos de versão/manifestações.
- `tests/artifact-runtime-verifier.browser.py`: executa Chromium real; aceita uma calculadora funcional e reprova uma variante que retorna resultado aritmético errado.

## Recursos e ciclo de vida

O pipeline mantém execução sequencial para não tornar residentes cinco modelos na RX 5700 XT de 8 GiB. As chamadas solicitam unload e verificam a liberação por meio do mecanismo existente. A tentativa de reparo também descarrega o modelo, inclusive quando a geração de reparo falha.

## Aceitação

A implementação de software só pode ser considerada aprovada após:
- CI Python 3.10/3.12, Node e testes do Agent aprovados;
- os três arquivos enviados serem reprovados pelo validador estático;
- a rota `development-five` chegar a `run_pack_files()` e registrar o pipeline efetivo;
- uma calculadora HTML válida passar no teste Chromium real e uma calculadora com soma incorreta ser reprovada;
- indisponibilidade de Playwright bloquear a publicação de HTML interativo;
- o evento `complete` ser emitido somente após a última validação independente;
- a aceitação funcional e visual no Zyphon ser concluída separadamente.

A prova Chromium em CI é headless e usa fixtures determinísticas; ela não comprova compatibilidade com toda GPU, driver, resolução ou configuração do Zyphon. Não confundir testes de CI com homologação física no Zyphon.


## HTML5 validation and browser runtime version

When `html-validate` 11.30.0 is installed locally and available in `PATH`, the shared static validator performs an additional offline HTML5 check using the recommended ruleset. This check is optional: a missing executable is reported as skipped, not as a successful check. Node.js remains optional for the base Agent installation.

The isolated browser installer and the browser-quality CI workflow pin Playwright Python 1.66.1. The matching Chromium binary is installed by Playwright itself; do not independently mix browser revisions with the Python package.
