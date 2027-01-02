# Estrutura do frontend

O frontend é estático, sem bundler: o navegador carrega módulos ES nativos. Cada página baixa a moldura comum e só o código do recurso que usa.

## Como uma página carrega

1. O HTML traz o menu lateral pronto, as folhas de estilo da página e a lista de `modulepreload`.
2. `assets/app.js` aplica as preferências, o título e o menu, e importa o módulo da página em `assets/js/pages/`.
3. O módulo da página exporta `mountPage(payload)` e monta os recursos.

Codehub, IA Engine e Estúdio de Imagem mantêm controladores próprios (`codehub.js`, `engine.js`, `model-studio.js`, `image-studio.js`). Os Agentes usam `agents-runtime.js`.

## Pastas de `assets/js`

| Pasta | Responsabilidade | Pode importar |
|---|---|---|
| `core/` | ícones, configuração, DOM, preferências | só `core/` |
| `shell/` | menu, título, estado do Agent, monitor de recursos | `core/` |
| `inventory/` | coleta, cache e estados do inventário | `core/`, `shell/` |
| `features/` | páginas de inventário, llama.cpp, armazenamento, início | `core/`, `shell/`, `inventory/` |
| `chat/` | conversa, anexos, modelos, imagens, fala, prévia | `core/`, `shell/`, `library/` |
| `library/` | arquivos gerados e página Biblioteca | `core/`, `chat/` (formatos de arquivo) |
| `settings/` | painéis da Configuração | `core/`, `shell/` |
| `store/` | catálogos, cartões, downloads e detalhes | `core/`, `inventory/` |
| `pages/` | montagem de cada página | qualquer recurso |

Ciclos de importação são proibidos, e nenhum módulo importa `pages/`. `tests/frontend-structure.test.cjs` verifica os ciclos, os nomes importados, o isolamento de `core/` e a regra de `pages/`; as demais linhas da tabela são convenção.

## Contexto compartilhado do Chat e da Configuração

`chat/chat-page.js` cria o objeto `chat`, e `settings/settings-page.js` cria o objeto `setup`. Cada recurso é instalado com `installX(contexto)` e publica nele apenas o que outro recurso usa. Estado que só um recurso usa fica em variável local desse recurso.

## Estilos

`app.css` contém a base. Os blocos de recurso ficam em `assets/styles/` ou na folha da página, e cada página liga só o que usa. Ordem: `app.css`, folhas de `styles/`, folha da página.

## Tarefas comuns

- **Mudar o menu:** edite `NAVIGATION` em `scripts/sync-frontend.mjs` e rode `node scripts/sync-frontend.mjs`. Não edite o menu direto no HTML; conteúdo de uma página só vai entre os marcadores `menu:bloco-da-página`.
- **Criar um módulo:** adicione o arquivo, inclua-o em `tests/helpers/frontend-source.cjs` e rode o script acima para atualizar o `modulepreload`.
- **Publicar mudança no `app.js`:** a versão na URL (`app.js?v=`) é a mesma em todas as páginas. Os módulos internos não têm versão na URL e seguem o cache do GitHub Pages.

## Verificação

```bash
node scripts/sync-frontend.mjs --check
for t in tests/*.test.cjs; do node "$t" || break; done
python tests/design-system-visual.browser.py
```

Módulos ES exigem HTTP: para abrir localmente, use `python -m http.server` na raiz em vez de abrir o arquivo com `file://`.
