# Geração de artefatos pela equipe de desenvolvimento

**Estado:** implementação em revisão; homologação física e visual no Zyphon ainda necessária.

## Objetivo

Garantir que a seleção **Equipe de Desenvolvimento · 5 especialistas** continue usando os cinco especialistas também quando a mensagem pede arquivos. A entrega não pode ser considerada concluída apenas porque um modelo retornou três objetos JSON não vazios.

## Fluxo

1. O roteador do Chat identifica a solicitação de arquivos.
2. Se o backend selecionado for `agent-pack`, encaminha para `development_agent_pack.run_pack_files()`; os modelos são executados sequencialmente, preservando o limite de um modelo residente.
3. Planejamento, lógica, interface e implementação entregam handoffs ao auditor final.
4. O auditor final é chamado com JSON Schema (`summary` + `files[]`) e orçamento de saída efetivo.
5. O backend normaliza nomes/linguagens, limita quantidade/tamanho e valida o conjunto como um bundle.
6. Se a validação estática reprovar, o auditor recebe os achados e pode regenerar o pacote completo uma única vez.
7. O segundo resultado é validado novamente. Se ainda houver erro, o backend bloqueia a entrega e retorna diagnóstico; não publica arquivos incompletos como sucesso.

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

## Limites explícitos

Esta validação é estática e não executa código gerado. Ela não prova:
- funcionamento interativo real no navegador;
- correção semântica de todos os algoritmos;
- acessibilidade WCAG completa;
- compatibilidade com todos os navegadores;
- segurança de aplicações com backend, rede ou armazenamento;
- qualidade visual em diferentes resoluções.

Esses critérios continuam exigindo testes de navegador, testes funcionais específicos e revisão humana. O backend não deve declarar que esses testes ocorreram quando apenas a validação estática foi executada.

## Testes de regressão

- `agent/tests/test_artifact_bundle_validator.py`: reproduz os fragmentos da calculadora recebidos, valida HTML autocontido, bundles separados conectados, IDs ausentes, dependências ausentes e CSS estruturalmente inválido.
- `agent/tests/test_development_agent_pack_files.py`: verifica schema estruturado no auditor, escolha de HTML único, respeito a múltiplos arquivos explícitos, uma tentativa de reparo e bloqueio se a segunda validação falhar.
- `tests/chat-structured-files.test.cjs`: verifica que a rota de arquivos do pacote chama o pipeline especializado e que os contratos de versão/manifestações estão sincronizados.

## Recursos e ciclo de vida

O pipeline mantém execução sequencial para não tornar residentes cinco modelos na RX 5700 XT de 8 GiB. As chamadas solicitam unload e verificam a liberação por meio do mecanismo existente. A tentativa de reparo também descarrega o modelo, inclusive quando a geração de reparo falha.

## Aceitação

A implementação de software só pode ser considerada aprovada após:
- CI Python/Node e testes do Agent aprovados;
- os três arquivos de exemplo serem reprovados pelo novo validador;
- uma calculadora HTML válida ser aprovada;
- o modo de arquivos com a equipe devolver `files[]` e `validation.status == "passed"`;
- o navegador abrir o HTML gerado e os testes funcionais específicos passarem no Zyphon.

Não confundir validação estática aprovada com homologação funcional no Zyphon.
