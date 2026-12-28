# Atualizações automáticas do IAlocal Agent

## Objetivo

Após a instalação inicial, o IAlocal Agent não deve exigir a execução recorrente do instalador via `curl`. O instalador registra um timer do `systemd --user`, que consulta a versão do Agent a cada 12 horas (com atraso aleatório para evitar sincronização rígida).

## Fluxo

1. `agent/install.sh` instala e valida o pacote do Agent, verifica o endpoint local de saúde e registra o SHA completo do commit que forneceu os arquivos.
2. O instalador cria `ialocal-agent-update.service` e `ialocal-agent-update.timer` em `$XDG_CONFIG_HOME/systemd/user` (ou `~/.config/systemd/user`).
3. O serviço executa `self_update.py --auto` como o usuário local, sem privilégios administrativos.
4. O verificador lê a versão instalada de `ialocal_agent.py` e compara com `agent_version` no manifesto da branch `main`. Ele não reinstala o Agent para commits que alteram apenas páginas, estilos ou documentação.
5. Se a versão do Agent mudou, o atualizador obtém o SHA atual de `main`, agenda uma unidade transitória, valida novamente o commit, cria backup, baixa o instalador daquele SHA e delega a instalação ao processo já existente.
6. Uma versão nova do Agent deve atualizar em conjunto `VERSION` em `ialocal_agent.py` e `agent_version` em `environment-manifest.json`. A validação de pacote e os testes da CI verificam essa consistência.
7. O instalador valida o manifesto, módulos Python, compilação e endpoint HTTP de saúde antes de concluir. O serviço do Agent é reiniciado; o runtime Ollama e os pesos de modelos não são movidos nem removidos.

## Compatibilidade do manifesto



`agent_python_modules` é mantido como uma lista plana de módulos para que versões antigas do atualizador consigam ler o manifesto e detectar uma versão nova. `agent_python_package_modules` é a lista completa e autoritativa, incluindo caminhos de pacotes aninhados. O instalador, o provisionador e o atualizador atuais preferem a lista completa e continuam aceitando manifestos antigos que só declaram `agent_python_modules`.



Ao adicionar módulos em `backend/` ou em outros pacotes, mantenha a lista legada plana e atualize a lista completa. Não coloque caminhos com diretórios em `agent_python_modules`: versões antigas do verificador rejeitam esses caminhos antes de conseguir agendar a própria atualização.



## Frequência e recursos

- Primeira verificação: aproximadamente 10 minutos após o início do gerenciador de usuário.
- Verificações posteriores: a cada 12 horas, com atraso aleatório de até 15 minutos.
- O timer não mantém um daemon ativo entre as verificações.
- Requer sessão do gerenciador systemd do usuário e conectividade HTTPS com GitHub.
- Falhas transitórias ficam registradas em `Agents/ialocal-agent/state/update-status.json` e são tentadas novamente no próximo ciclo.

## Segurança e recuperação

- O atualizador roda sem `sudo` e não altera a unidade global do Ollama.
- Atualizações usam SHA completo de commit, não executam URLs/comandos enviados pela interface e não instalam componentes administrativos.
- Um backup da pasta ativa do Agent é criado antes da troca.
- Instalações antigas sem `source_commit` não são atualizadas às cegas pelo timer: precisam passar por uma atualização manual única para registrar a revisão de origem e ativar o agendador.
- A interface mantém a opção de verificação e atualização manual. O estado do timer é informado pelo endpoint local de atualização.

## Escopo

O mecanismo atualiza apenas o IAlocal Agent. A interface estática publicada no GitHub Pages continua tendo ciclo de publicação separado. Modelos, dados de memória, arquivos do workspace e runtimes externos não fazem parte do pacote atualizado.
