# IAlocal Environment Provisioner

**Estado:** primeira versão do provisionador orientado por manifesto, Agent 0.29.3.  
**Escopo:** Linux; diagnóstico local read-only, validação do pacote do Agent e recomendações explícitas por distribuição.

## Objetivo

O instalador do IAlocal não mantém mais uma segunda lista fixa de módulos Python no shell. O arquivo `agent/environment-manifest.json` é a fonte versionada para os módulos e arquivos auxiliares do Agent, as ferramentas verificadas, os perfis de executores e os nomes de pacotes por distribuição.

O manifesto é baixado do mesmo commit imutável que fornece o Agent. Antes da troca atômica da versão ativa, o instalador:

1. valida o schema, a versão do Agent, os nomes dos arquivos e a ausência de caminhos/entradas duplicadas;
2. baixa os módulos declarados e os arquivos auxiliares do mesmo commit;
3. faz parse/compilação de todos os módulos Python;
4. valida os imports internos do entrypoint contra a lista declarada;
5. confirma que todos os arquivos previstos estão presentes e não são symlinks;
6. executa a validação do pacote com `environment_provisioner.py`;
7. só então chama o helper de release atômico já existente.

Se um passo falhar, a release ativa não é substituída.

## Diagnóstico local

O endpoint `GET /v1/environment/status` exige os mesmos controles de Host, Origin e `X-IAlocal-Client` das demais rotas do Agent. O relatório inclui:

- distribuição, arquitetura e package manager reconhecidos;
- requisitos obrigatórios de instalação/execução (Python, venv/ensurepip, Bash, curl e systemd do usuário);
- toolchains opcionais de desenvolvimento (Git, Node.js, C11/C++17, CMake, Make, Ninja e pkg-config);
- SDK Vulkan (headers, loader, `glslc`, SPIR-V, `glslangValidator`, `vulkaninfo`, GPU de hardware e `pkg-config vulkan`);
- `vulkaninfo` é validado por presença do executável, sem invocar uma opção `--version` não suportada. A enumeração real ocorre separadamente com `vulkaninfo --summary`; a GPU física só é marcada como disponível quando o nome do dispositivo não corresponde a llvmpipe/lavapipe/SwiftShader.
- dependências nativas opcionais do Kokoro (`espeak-ng` headers e pkg-config);
- linguagens/fontes e estados de validação;
- estado dos executores locais e dos ambientes isolados;
- sugestões de pacotes específicas para Arch/pacman, Debian/Ubuntu/apt e Fedora/dnf.

O relatório distingue:
- **obrigatório:** impede a prontidão da base se ausente;
- **opcional:** só bloqueia o perfil do executor que depende da ferramenta;
- **validado pela CI:** linguagem/formato verificado pelo pipeline do repositório;
- **não utilizado no checkout:** tecnologia não presente no baseline atual, como Rust/Cargo.

A página Configuração só consulta o endpoint e apresenta os resultados. Não executa comandos de pacote.

## Fronteiras de instalação por executor

| Executor | O que é preparado automaticamente | O que não é feito implicitamente |
|---|---|---|
| Agent | Pacote de módulos e ferramentas auxiliares listados no manifesto | Não altera pacotes do host sem ação manual |
| Ollama | Instalador oficial se o binário estiver ausente; preserva serviços/pesos encontrados | Não move nem apaga modelos |
| Hugging Face downloader | Ambiente virtual isolado com `huggingface_hub` | Não instala bibliotecas de inferência nem executa código de modelos |
| ComfyUI | Detecta checkout/Python/PyTorch e reporta o estado pelo manager específico | Não clona ComfyUI, não escolhe wheel CUDA/ROCm e não instala PyTorch automaticamente |
| stable-diffusion.cpp | Fonte upstream fixada e build Vulkan sob demanda depois do gate de pré-requisitos | Não executa `sudo`, `pacman`, não instala drivers nem baixa checkpoints |
| Piper / Kokoro.cpp | Ambientes e builds isolados quando o usuário seleciona um adapter suportado | Não considera qualquer checkpoint baixado como runtime pronto |

A escolha de wheel PyTorch para AMD depende da combinação de versão do Python, kernel, Mesa/RADV, ROCm ou Vulkan e modelo de GPU. O provisionador não escolhe uma wheel por heurística nem instala frameworks pesados sem uma seleção de backend compatível.

## Toolchain e gates

A CI valida:
- todos os scripts Bash com `bash -n`;
- todos os arquivos `.js`, `.mjs` e `.cjs` com `node --check`;
- todos os arquivos Python em `agent/` e `tests/` com `compileall`;
- JSON do repositório com o parser da biblioteca padrão;
- C11 e C++17 com smoke sources compilados em modo `-fsyntax-only`;
- o pacote real do Agent contra o manifesto;
- Python 3.10 e 3.12, testes unitários e de segurança;
- HTML/CSS pela validação canônica IA Roadmap V1;
- páginas interativas pelo Chromium V2 (Chat, Agents, Estúdio e Configuração).

Rust/Cargo é mostrado como **não utilizado neste checkout**. Ele só deverá se tornar uma dependência se fontes/artefatos Rust forem introduzidos no IAlocal.

## Uso local

No workspace do Agent:

```bash
python environment_provisioner.py --summary
python environment_provisioner.py --json
python environment_provisioner.py --validate-package --package-dir . --manifest environment-manifest.json --agent-version 0.29.3
```

O modo diagnóstico é read-only. `--validate-package` confere os arquivos do pacote sem instalar ou executar os executores. As recomendações retornadas pelo endpoint são textos para revisão e execução manual.

## Limitações e critérios de aceitação

A presença de compiladores, bibliotecas e uma GPU enumerada não prova que um executor consegue inferir. Cada runtime mantém seu gate específico:
- ComfyUI: checkout, flags CLI, Python e importação real de PyTorch no interpretador encontrado;
- stable-diffusion.cpp: pré-requisitos Vulkan, build do commit upstream fixado, enumeração do `sd-server` e geração real;
- TTS: adapter, arquivos de voz, runtime, benchmark e ativação;
- modelos: formato/receita compatível, licença e integridade do download.

A geração real com checkpoint e a medição de VRAM, RAM, temperatura, energia e tempo no hardware de destino permanecem validação física separada dos testes simulados do CI.

**Licença:** o código do IAlocal permanece GPL-3.0; licenças de executores, bibliotecas, pesos, checkpoints, datasets e modelos devem ser verificadas individualmente.

### Diagnóstico do systemd do usuário

A verificação de `systemctl --user show-environment` é executada dentro do serviço do Agent. O provisionador preserva o isolamento dos subprocessos e injeta as variáveis `XDG_RUNTIME_DIR` e `DBUS_SESSION_BUS_ADDRESS` somente neste probe, reconstruindo o caminho padrão do barramento após verificar que o diretório pertence ao UID atual, tem permissões privadas e contém um socket Unix `bus` não simbólico pertencente ao mesmo usuário. Endereços D-Bus herdados não são confiados. A saída de `show-environment` continua redigida para não revelar variáveis de sessão. A ausência do socket continua sendo falha obrigatória, pois o Agent utiliza o gerenciador systemd do usuário para suas unidades e executores transitórios.
