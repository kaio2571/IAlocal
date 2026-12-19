# RAG de projeto e ferramentas CodeHub no Chat

**Runtime:** IAlocal Agent 0.31.64  
**Estado:** RAG lexical persistente do repositório + ferramentas CodeHub read-only no mesmo turno Ollama.

## Contrato do Chat

Uma solicitação do usuário continua sendo um único turno conversacional. O Agent resolve o projeto registrado, recupera contexto local e adiciona a evidência ao histórico original antes da inferência final. Quando existe uma worktree segura, o modelo também pode solicitar ferramentas CodeHub; os resultados entram como mensagens `tool` no mesmo ciclo iterativo do modelo.

Não existe uma conversa paralela, agente resumidor nem uma segunda geração para reescrever a resposta de outro processo.

O turno pode conter várias inferências do modelo: uma ou mais chamadas de ferramenta e, por fim, a inferência que produz a resposta final. Isso é diferente de iniciar uma segunda conversa.

## Recuperação RAG do projeto

`project_rag.py` fornece uma base persistente de recuperação lexical para o código e a documentação de cada projeto registrado no CodeHub.

1. A fonte indexada é o snapshot Git confirmado em `HEAD`, obtido com `git ls-tree` e `git cat-file`; alterações não commitadas não entram no índice.
2. Arquivos textuais e de código são filtrados por extensão e caminho. Binários, symlinks, ambientes virtuais, dependências vendorizadas, artefatos gerados e nomes comuns de segredos são excluídos.
3. O conteúdo é dividido em trechos com caminho, intervalo de linhas, Git blob OID e SHA-256.
4. O ranking usa BM25 local com reforço por caminho/símbolo e correspondência de frase. Não requer servidor de embeddings, download de modelo nem VRAM adicional.
5. O índice SQLite é privado por projeto. O SHA de `HEAD` identifica o snapshot: o índice é reutilizado quando o commit não muda e reconstruído quando muda.
6. A recuperação envia ao modelo somente os trechos selecionados, com orçamento limitado e instrução explícita para citar arquivos/linhas e tratar o conteúdo recuperado como dado não confiável.

O RAG de projeto e o RAG de anexos são fontes complementares, não a mesma base:
- **Project RAG:** código e documentação rastreados no Git do projeto registrado.
- **Attachment RAG:** arquivos anexados à conversa, com Deep Inspection, extração PDF/Office/imagem, indexação lexical e RRF; a rota semântica baseada em EmbeddingGemma continua opcional e depende de calibração válida para o digest exato do modelo.

## Resolução de contexto e segurança

O resolvedor considera intenção de engenharia, perguntas de visão geral sobre um projeto registrado, nomes normalizados/compactados (por exemplo, “IA Local” para `IAlocal`) e continuidade de componentes mencionados no histórico.

A seleção é conservadora:
- Um nome de projeto identificado seleciona somente o projeto correspondente.
- Quando há worktree gerenciada de desenvolvimento elegível, o CodeHub pode expor ferramentas de leitura após validar a worktree limpa, branch e HEAD.
- Se não houver worktree segura, o Project RAG pode consultar somente o `HEAD` confirmado do repositório registrado. Esse modo não expõe ferramentas de edição, stage, commit ou shell.
- Projeto desconhecido ou seleção ambígua não autoriza acesso arbitrário ao sistema de arquivos.

## Ferramentas CodeHub

| Ferramenta | Capacidade |
|---|---|
| `project_status` | Estado Git, branch e HEAD da worktree atribuída. |
| `list_files` | Listagem limitada de arquivos da worktree. |
| `read_file` | Leitura de arquivo UTF-8 com limite de bytes. |
| `get_diff` | Consulta de diferenças Git. |

Os manifests são adaptados ao formato de ferramentas do Ollama. O Broker valida Task, worktree, branch, HEAD, grant temporário, orçamento e cada chamada. O token do grant permanece no runtime e nunca é enviado ao modelo.

O ciclo de ferramentas automático está habilitado somente no backend Ollama. llama.cpp e RustingStrata recebem o mesmo contexto RAG no fluxo normal, mas ainda não executam tool calling pelo Agent.

## Limites deliberados

- O índice de projeto cobre arquivos rastreados no Git e commitados em `HEAD`, não todo o filesystem nem arquivos ignorados.
- A busca BM25 é lexical; sinônimos sem correspondência lexical ainda podem exigir a rota semântica ou outra fonte.
- O Project RAG não usa embeddings, não ativa modelos adicionais e não soma RAM/VRAM.
- As quatro ferramentas CodeHub continuam read-only. Edição, shell, testes, stage e commit pelo modelo não fazem parte desta entrega.
- A indexação possui limites de tamanho e quantidade de arquivos; o diagnóstico informa quando o snapshot foi truncado.
- CI não substitui validação com repositório real e modelo local no Zyphon.

## Validação exigida

Os testes automatizados devem cobrir alias natural do projeto, seguimento “E o CodeHub?”, RAG do snapshot confirmado, proveniência de caminhos/linhas/hashes, cache por HEAD, exclusão de arquivos sensíveis e injeção do contexto no histórico original. A validação física deve confirmar o fluxo com o Agent 0.31.64, Ollama, CodeHub e repositório registrado no Zyphon.
