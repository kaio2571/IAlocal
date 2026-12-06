# Edição cirúrgica de artefatos gerados no Chat

## Objetivo

Separar a criação inicial de um artefato da edição posterior do mesmo artefato. A criação continua produzindo os arquivos completos. Quando uma mensagem se refere a arquivos já gerados na conversa, o Agent usa um contrato específico de edição incremental: operações literais `find/replace` sobre uma versão-base imutável.

## Fluxo

1. **Identificação do artefato** — o frontend encontra o pacote de arquivos mais recente produzido pelo assistente na conversa ativa. Se o pedido nomear um arquivo, somente esse arquivo é marcado como editável. Sem nome explícito, o modelo pode selecionar os arquivos necessários do pacote, mas não precisa alterar todos.
2. **Captura da versão-base** — cada arquivo é enviado separadamente em `artifact_context`, fora do histórico textual. Se o editor de execução estiver aberto para o mesmo artefato e o conteúdo carregado no editor ainda corresponder à versão selecionada, o buffer atual do editor torna-se a base; buffers de arquivos/versões diferentes não são reutilizados.
3. **Planejamento delimitado** — o modelo recebe uma janela de histórico textual limitada e as fontes como dados não confiáveis. A resposta estruturada contém apenas o nome de um arquivo e uma lista de operações `find`, `replace`, `reason`. Não pode criar, remover ou renomear arquivos por esse caminho.
4. **Validação transacional** — o Agent recalcula SHA-256 da fonte, exige que cada âncora exista exatamente uma vez, rejeita âncoras ausentes, ambíguas ou sobrepostas e aplica as operações em memória. Todas as operações de todos os arquivos são verificadas antes de qualquer resultado ser devolvido.
5. **Verificação independente** — a validação estática compara a quantidade de erros antes e depois. Novos erros estáticos bloqueiam o lote. O frontend recalcula SHA-256 da base e do resultado antes de aceitar a resposta.
6. **Persistência** — o histórico da conversa recebe o pacote completo atualizado e os metadados de edição. A Biblioteca de arquivos recebe somente os arquivos efetivamente modificados, como novas revisões; os arquivos não alterados não são duplicados.

## Contrato de integridade

Cada arquivo editado registra:

- `mode: surgical`;
- `base_sha256` — hash do conteúdo exato usado como fonte;
- `result_sha256` — hash do novo conteúdo;
- `operation_count` — número de substituições aplicadas;
- `changes` — justificativas curtas das operações.

O conjunto-base também recebe um `snapshot_id` calculado a partir dos nomes e hashes dos arquivos de origem. O modelo não escolhe nem declara esses hashes: o Agent os calcula, e o frontend confirma os hashes retornados.

## Regras de recusa

A edição falha de forma fechada quando:
- o pacote-base é inválido ou excede os limites de tamanho/contexto;
- o arquivo alvo não pertence ao pacote ou está marcado como somente leitura;
- uma âncora não existe ou aparece mais de uma vez;
- duas operações se sobrepõem;
- uma operação excede os limites definidos;
- a edição introduz novos erros estáticos;
- o resultado não corresponde exatamente ao pacote e aos hashes esperados.

Nenhuma versão parcial é persistida em caso de falha.

## Limites explícitos

Esta capacidade edita **artefatos gerados e mantidos no histórico/Biblioteca do Chat**. Não é, por si só, uma permissão para modificar arquivos arbitrários do sistema, um repositório externo ou qualquer caminho do disco. O mecanismo não executa o código nem afirma que o comportamento visual/funcional está correto; validações estáticas e testes de runtime continuam sendo etapas distintas.

A validação do Agent é proporcional ao tipo de artefato e pode ser limitada quando uma ferramenta opcional, como Node.js, não estiver instalada. Nesse caso, o relatório deve indicar que a checagem foi ignorada, nunca aprovada.

## Versões

- IAlocal Agent: `0.29.9`
- Environment manifest: `1.0.7`
- Contrato de edição: `surgical` v1

A implementação segue os princípios de snapshot, alteração semântica mínima, precondições por hash, confinamento, atomicidade, preservação da versão anterior e verificação independente definidos no IA Roadmap.
