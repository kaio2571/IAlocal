# IAlocal Launcher — validação no Zyphon

Checklist manual de integração pós-instalação do pacote Arch. Este procedimento é observacional: não inicia, para, reinicia nem modifica o Agent ou os runtimes.

## 1. Verificar o pacote instalado

```bash
pacman -Q ialocal-launcher
pacman -Ql ialocal-launcher
command -v ialocal-launcher
desktop-file-validate /usr/share/applications/io.github.kaio2571.IAlocalLauncher.desktop
```

Critério: o pacote instala o executável, desktop entry, ícone do aplicativo, marca compartilhada, 18 ícones Lucide simbólicos, licença e documentação; não instala Agent, runtimes, modelos nem unidades systemd.

Verifique a identidade visual empacotada:

```bash
pacman -Ql ialocal-launcher | grep -E 'brand-mark.svg|actions/.*-symbolic.svg|io.github.kaio2571.IAlocalLauncher.svg'
rsvg-convert -f png /usr/share/ialocal-launcher/brand-mark.svg > /tmp/ialocal-brand-mark.png
rsvg-convert -f png /usr/share/icons/hicolor/scalable/apps/io.github.kaio2571.IAlocalLauncher.svg > /tmp/ialocal-app-icon.png
```

Critério: a marca renderiza sem erro e os ícones simbólicos estão disponíveis no tema Hicolor.

## 2. Verificar o Agent sem alterá-lo

```bash
systemctl --user show ialocal-agent.service \
  --property=LoadState --property=ActiveState --property=SubState --property=MainPID
curl --fail --silent --show-error \
  -H 'X-IAlocal-Client: native-v1' \
  http://127.0.0.1:47653/health
```

Critério: a unidade é identificável e o endpoint responde com Agent 0.31.58 ou superior. Não usar `systemctl start/stop/restart` como parte deste teste.

## 3. Verificar permissões da Bridge

```bash
RUNTIME_DIR="${XDG_RUNTIME_DIR:?XDG_RUNTIME_DIR ausente}"
stat -c '%a %U:%G %n' \
  "$RUNTIME_DIR/ialocal-agent" \
  "$RUNTIME_DIR/ialocal-agent/launcher.sock"
```

Critério: diretório privado (0700), socket privado (0600), ambos pertencentes ao usuário da sessão. A consulta ao socket deve ser feita pela própria UI Launcher, que valida o protocolo e o peer via SO_PEERCRED.

## 4. Abrir o Launcher na sessão gráfica

```bash
gtk-launch io.github.kaio2571.IAlocalLauncher
```

Caso o desktop shell não localize a entrada, execute `ialocal-launcher` diretamente no terminal da sessão gráfica.

Critérios visuais:
- sidebar recolhida mede 76 px no total e expandida mede 250 px no total;
- sidebar só expande ao passar o ponteiro, receber foco ou ser fixada; grupos e rótulos ocultos não podem reservar largura;
- fundo e superfícies usam os tokens do site (`#080808`, `#0c0c0c`, `#111`, `#151515`, bordas `#2b2b2b`);
- ícones Lucide inativos aparecem em cinza e o item ativo em branco, sem quadrados ou fallback de glifos;
- a mesma marca geométrica aparece na sidebar, splash e ícone desktop;
- primeira abertura exibe estado observado e orientação correspondente;
- botão Atualizar status atualiza serviço, health e Bridge sem travar a thread GTK;
- painel mostra dados reais quando cada fonte está disponível;
- falha de uma seção não oculta as demais;
- Abrir IAlocal abre o navegador padrão somente quando a aplicação considera o ambiente pronto;
- fechar a janela não interrompe Agent, inferências ou runtimes.

## 5. Diagnosticar o ambiente pelo Launcher

Na janela GTK, clique em **Diagnosticar ambiente**.

Critérios:
- o relatório identifica a distribuição e os requisitos obrigatórios/opcionais;
- `IALOCAL_AI_ROOT` corresponde ao caminho configurado pelo Agent;
- o estado da raiz distingue ausente, diretório, somente leitura e acessível para leitura/escrita;
- espaço livre é exibido quando a raiz existe;
- recomendações não executam comandos nem iniciam instalação;
- a interface permanece responsiva durante a coleta.

## 6. Verificar logs e ciclo de vida após fechar

```bash
journalctl --user -u ialocal-agent.service -n 50 --no-pager
systemctl --user show ialocal-agent.service --property=ActiveState --property=MainPID
```

Critério: fechar o Launcher não altera o estado nem o PID do Agent. Não compartilhar logs sem revisar e remover dados sensíveis.

## Registro do teste

Preencher na execução física:
- Data/hora:
- Zyphon / sessão gráfica / ambiente desktop:
- Versão do pacote:
- Versão do Agent:
- Serviço:
- Health:
- Bridge e permissões:
- Atualização do painel:
- Dados observados por seção:
- Abrir WebUI:
- Estado do Agent após fechar Launcher:
- Evidências sanitizadas:
- Resultado: aprovado / reprovado / bloqueado

Não marcar como aprovado com base apenas em build, testes automatizados ou execução em container.