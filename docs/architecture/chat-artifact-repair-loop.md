# IAlocal — geração, diagnóstico e reparo controlado de artefatos

## Objetivo

Gerar arquivos locais sem publicar saídas incompletas, preservar o artefato original durante o reparo e recuperar defeitos com o menor custo de contexto possível. A geração, a validação e a aprovação são etapas distintas: uma resposta do modelo nunca equivale, por si só, a um artefato aprovado.

## Pipeline

1. **Admissão de contexto:** o Agent seleciona a janela de contexto e a reserva de saída por meio do planejador adaptativo. O orçamento é validado antes da inferência.
2. **Geração estruturada:** o modelo recebe o pedido original e um JSON Schema. A saída precisa satisfazer o contrato de arquivos.
3. **Validação estática independente:** o Agent valida JSON, nomes, tamanhos, estrutura HTML, JavaScript inline/externo, CSS, placeholders e dependências entre arquivos. Node.js verifica sintaxe JavaScript. Quando o executável local `html-validate` está disponível no PATH, o Agent também executa a validação HTML5 offline com a configuração recomendada; sua ausência é registrada como etapa opcional ignorada.
4. **Verificação dinâmica:** quando exigida, o Chromium isolado abre o artefato, coleta exceções JavaScript, erros de console e falhas de recursos locais. A origem de teste é loopback e as requisições externas são bloqueadas.
5. **Reparo com evidência:** falhas reparáveis recebem códigos e diagnósticos delimitados. Para `javascript_syntax_error`, o Agent tenta primeiro um patch localizado usando `ollama_chat_file_edits()` e `artifact_editing.apply_surgical_edits()`. O conteúdo-base é enviado ao editor como dado não confiável; as alterações usam âncoras exatas, únicas e não sobrepostas, conferência de hash e aplicação transacional. Se o patch não puder ser aplicado com segurança ou a revalidação revelar outra falha, pode ocorrer uma regeneração estruturada de fallback.
6. **Revalidação e release gate:** toda alteração passa novamente pela validação de bundle e pelo verificador de runtime exigido. Nenhuma regra é relaxada para obter aprovação.
7. **Entrega:** somente um resultado aprovado é disponibilizado como completo. O arquivo rejeitado permanece preservado e não é substituído por uma tentativa incompleta.

## Orçamento de contexto e saída

O Agent distingue três condições que não devem ser apresentadas como o mesmo erro:

- **Prompt excede o orçamento:** falha de admissão antes da inferência; o contexto de entrada precisa ser reduzido ou reorganizado.
- **Geração termina com `done_reason: length`:** a resposta atingiu o limite de tokens de saída configurado. O Agent registra `num_predict`, `eval_count`, `prompt_eval_count`, janela configurada e estágio. Isso não prova, isoladamente, que o prompt excedeu a janela de contexto.
- **Resposta/JSON incompleto por outra causa:** o contrato de saída é reprovado e o fragmento não é entregue.

O erro `ollama_output_token_limit` substitui a classificação imprecisa de truncamento como `ollama_output_context_limit`. Respostas parciais não são interpretadas como arquivos válidos.

## Política de reparo

- O modelo individual tem no máximo duas tentativas automáticas de reparo por solicitação.
- Quando uma saída estruturada atinge `num_predict`, o fragmento JSON é descartado e o Agent pode fazer uma regeneração compacta, limitada ao mesmo número máximo de reparos. Ele não aumenta automaticamente `num_ctx` nem tenta continuar um JSON parcial.
- Erros de sintaxe JavaScript com fonte disponível preferem patch cirúrgico; reconstruir um HTML inteiro para corrigir um caractere deixa de ser o primeiro recurso.
- Se o patch for ambíguo, a âncora estiver ausente, a versão-base tiver mudado ou a alteração introduzir novos erros estáticos, o patch é rejeitado integralmente.
- A regeneração de fallback usa os diagnósticos atuais e continua sujeita ao mesmo orçamento de contexto/saída.
- Falhas de infraestrutura — runtime Chromium indisponível, timeout de processo, ferramenta local ausente ou falha do backend — não são disfarçadas como defeitos de código nem como aprovação.
- O pacote de cinco especialistas mantém seu coordenador e política próprios; esta alteração do reparo patch-first aplica-se ao caminho de geração estruturada de modelo individual.
- A tentativa de reparo não prova funcionamento. Somente a reexecução independente pode aprovar os checks declarados.

## Ferramentas e versões verificadas

- **Node.js `--check`:** verificação de sintaxe de JavaScript sem executar o artefato.
- **HTML-Validate 11.30.0:** verificador HTML5 offline opcional. É detectado somente quando instalado pelo usuário no PATH; não é baixado silenciosamente nem torna Node.js obrigatório para o runtime.
- **Playwright 1.66.1 + Chromium correspondente:** navegador isolado para verificação dinâmica. O instalador dedicado e o workflow de navegador usam a mesma versão Python.
- **Artifact Editing:** editor já existente do IAlocal, aplicado como patch transacional em memória.

O IAlocal não instala ESLint, HTML-Validate ou Node.js silenciosamente no sistema do usuário. Ferramentas opcionais precisam ser instaladas e disponibilizadas no PATH. A verificação nativa Node continua sendo a base mínima de sintaxe.

## Testes funcionais por categoria

Pedidos explícitos de jogo da velha em português ou inglês ativam um perfil Chromium determinístico. O contrato do artefato exige nove células `data-cell` com `data-mark`, estado `data-game-state`/`data-winner`, mensagem acessível `data-game-status` e reinício `data-game-reset`. O navegador verifica início com X, alternância, célula ocupada, vitória horizontal, bloqueio após vitória, reinício e empate. Uma fixture defeituosa com a lógica de vitória desabilitada precisa ser reprovada. O contrato também é inserido nos prompts da geração individual e da equipe de cinco especialistas.

O perfil só se aplica quando o pedido do usuário identifica explicitamente jogo da velha/tic-tac-toe. Outras aplicações continuam usando a verificação genérica e os perfis existentes; o contrato não é inferido de qualquer página que contenha nove botões.

## Observabilidade

A interface registra a etapa `repairing`, estratégia escolhida, número de tentativas e achados. Métricas de tokens distinguem prompt e saída. Uma resposta truncada informa o orçamento de saída, os tokens observados e a janela configurada; não recomenda aumentar contexto sem evidência.

Os relatórios finais preservam erro inicial, erros de revalidação e histórico dos reparos. O código-fonte rejeitado é mantido apenas no fluxo interno de reparo, não copiado para o payload de erro enviado à interface.

## Fundamentação científica e práticas de mercado

- Madaan et al., **Self-Refine: Iterative Refinement with Self-Feedback**, NeurIPS 2023. DOI: https://doi.org/10.52202/075280-2019 — fundamenta refinamento iterativo por feedback, sem justificar repetição ilimitada.
- Shinn et al., **Reflexion: Language Agents with Verbal Reinforcement Learning**, NeurIPS 2023. DOI: https://doi.org/10.52202/075280-0377 — fundamenta uso de sinais observáveis e memória textual de falhas.
- Zhang et al., **RepoCoder: Repository-Level Code Completion Through Iterative Retrieval and Generation**, EMNLP 2023. DOI: https://doi.org/10.18653/v1/2023.emnlp-main.151 — fundamenta fornecer contexto relevante, em vez de enviar indiscriminadamente todo o repositório.
- Yang et al., **SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering**, NeurIPS 2024. DOI: https://doi.org/10.52202/079017-1601 — sustenta interfaces de agente que inspecionam, editam e executam testes como ferramentas explícitas.
- Xia et al., **Agentless: Demystifying LLM-based Software Engineering Agents**, FSE 2025. https://arxiv.org/abs/2407.01489 — sustenta a sequência interpretável de localização, reparo e validação de patch. A implementação do IAlocal adapta esse padrão ao seu editor transacional existente.

Esses estudos justificam as decisões de arquitetura, não garantem uma taxa específica de sucesso no IAlocal. A eficácia deverá ser medida na suíte de regressão do próprio projeto, com pedidos e defeitos que não sejam apenas cópias de benchmarks conhecidos.

## Validação e gates

Os testes unitários cobrem:
- classificação de limite de saída e preservação das métricas;
- tentativa de reparo cirúrgico em falha JavaScript;
- fallback limitado quando a edição não pode ser aplicada ou falha na revalidação;
- preservação de histórico e causa original após esgotamento;
- skip explícito quando HTML-Validate não está instalado;
- validação estática e dinâmica e bloqueio quando Chromium é obrigatório mas indisponível.

CI não substitui homologação física/visual no Zyphon com os modelos, drivers e hardware efetivamente instalados. Essa etapa continua separada.

## Licença

Este documento e as alterações associadas integram o IAlocal, distribuído sob GPL-3.0. Consulte o arquivo LICENSE do repositório para os termos completos.
