# API OpenAI, Servidor MCP e OpenAPI 3.1 no IAlocal

O **IAlocal Agent** agora expõe uma camada de interoperabilidade padrão de mercado — mantendo a arquitetura 100% local (somente loopback `127.0.0.1:47653`) e baseada exclusivamente na biblioteca padrão do Python 3.10+:

1. **Gateway compatível com OpenAI** (`GET /v1/models`, `POST /v1/chat/completions` com JSON e SSE `stream: true`)
2. **Servidor MCP (Model Context Protocol)** via **stdio** (`--mcp-stdio`) e **HTTP** (`POST /v1/mcp`)
3. **Especificação OpenAPI 3.1.0** gerada dinamicamente em `GET /v1/openapi.json`

---

## Segurança local

- O Agent escuta **somente em loopback** (`127.0.0.1:47653`) e valida o cabeçalho `Host`.
- Todas as rotas da interface web continuam exigindo `Origin` permitido e `X-IAlocal-Client: web-v1`.
- Nas rotas de API/SDK (`/v1/models`, `/v1/chat/completions`, `/v1/mcp`, `/v1/openapi.json`):
  - Se um navegador enviar `Origin` fora da allowlist, a requisição é bloqueada com **403** (proteção contra CSRF).
  - Clientes CLI/SDK locais (sem `Origin`) funcionam direto em loopback.
  - Opcionalmente, defina `IALOCAL_API_KEY` no ambiente do serviço para exigir `Authorization: Bearer <chave>`.

```bash
export IALOCAL_API_KEY="sua-chave-local-secreta"
python3 agent/ialocal_agent.py --serve
```

---

## 1. Usando o SDK da OpenAI (Python e Node.js)

### Python (`openai`)

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:47653/v1",
    api_key="ialocal-local",  # ou o valor de IALOCAL_API_KEY, se configurado
)

# Listar modelos locais (Ollama / llama.cpp)
models = client.models.list()
print([m.id for m in models.data])

# Chat com streaming SSE
stream = client.chat.completions.create(
    model="qwen2.5:7b",
    messages=[{"role": "user", "content": "Explique o que é RAG híbrido em 3 linhas."}],
    stream=True,
)
for chunk in stream:
    delta = chunk.choices[0].delta.content
    if delta:
        print(delta, end="", flush=True)
```

### Teste rápido com `curl`

```bash
# Listar modelos
curl -s http://127.0.0.1:47653/v1/models | jq

# Chat em streaming (SSE)
curl -N http://127.0.0.1:47653/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "model": "qwen2.5:7b",
    "stream": true,
    "messages": [{"role": "user", "content": "Olá!"}]
  }'
```

---

## 2. Conectando via MCP (Cursor, Claude Desktop, Continue)

### Ferramentas MCP expostas
- `ialocal_health` — saúde do Agent, versão e status do Ollama / llama.cpp
- `ialocal_list_models` — inventário de modelos locais (com filtro `ready_only`)
- `ialocal_hardware_diagnostics` — CPU, RAM, GPU, VRAM e telemetria ao vivo
- `ialocal_search_memory` — busca híbrida na memória persistente de conversas
- `ialocal_chat` — executa uma inferência local no modelo escolhido

### Recursos MCP expostos
- `ialocal://status`
- `ialocal://models`
- `ialocal://hardware`

### Configuração stdio (Claude Desktop / Cursor `mcp.json`)

```json
{
  "mcpServers": {
    "ialocal": {
      "command": "python3",
      "args": ["/caminho/para/IAlocal/agent/ialocal_agent.py", "--mcp-stdio"]
    }
  }
}
```

### Uso via HTTP (`POST /v1/mcp`)

```bash
curl -s http://127.0.0.1:47653/v1/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' | jq
```

### Uso no Continue (`config.yaml`)

```yaml
models:
  - name: IAlocal Local
    provider: openai
    apiBase: http://127.0.0.1:47653/v1
    apiKey: ialocal-local
    model: qwen2.5:7b
```

---

## 3. Especificação OpenAPI 3.1

Com o Agent rodando, consulte o contrato completo em:

```bash
curl -s http://127.0.0.1:47653/v1/openapi.json | jq '.openapi, .info, (.paths | keys)'
```
