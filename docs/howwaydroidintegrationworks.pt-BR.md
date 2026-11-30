# Como o MultiPak integra os apps Android

*MultiPak 1.1.0.*

---

## 1. Explicação simples

### 1.1 O que o MultiPak acrescenta ao Waydroid?

O MultiPak traz um Waydroid modificado (base 1.6.3) que cria **contêineres Android** próprios. Cada
contêiner é um Android separado, com as suas imagens, apps, dados, rede e atalhos. Você pode ter
quantos quiser, no Android 13 ou no 11: um para trabalho e outro para jogos, ou um no Android 11
para um app que não funciona no 13. O Waydroid do sistema fica separado e não é alterado.

Sobre o Waydroid, o MultiPak acrescenta:

- a seção **Contêineres MultiPak** do Gerenciador, para criar, ligar, atualizar e remover os
  contêineres;
- atalhos com o nome do contêiner e notificações que apontam para o contêiner certo;
- o idioma, o fuso horário e o tema claro ou escuro do desktop no Android (o tema muda na hora,
  também com o Android aberto);
- uma janela de preferências para cada app: mouse como toque e setas como gestos;
- o envio de arquivos entre o Linux e o Android.

### 1.2 O que precisa estar instalado

- **O Waydroid do sistema.** O MultiPak usa as peças dele (LXC, gbinder e as regras de segurança).
  Se o Waydroid faltar, o MultiPak oferece instalá-lo com o `rpm-ostree`, e é preciso reiniciar o
  computador para concluir. Num sistema sem `rpm-ostree`, ou com um Waydroid antigo demais, ele
  explica o que falta e mostra **Ver como**, com o guia oficial de instalação.
- **Uma sessão Wayland.**

### 1.3 A seção Contêineres MultiPak

Fica em **Gerenciador de Aplicativos → Contêineres MultiPak**.

- Em **Criar contêiner personalizado**, selecione **Android (Waydroid)**, a versão do Android e um
  nome. A primeira preparação baixa as imagens e pode pedir autorização do sistema.
- Cada contêiner aparece num cartão, com o estado, o uso de processador e memória e o botão
  **Abrir Android**, que mostra a interface completa do Android.
- Em **⋮ (Mais opções)**, você pode atualizar ou reiniciar o contêiner, ligar ao entrar, mostrar o
  teclado virtual, enviar arquivos, ver detalhes e remover o contêiner. Ao remover, os dados do
  Android ficam guardados, a menos que você marque **Excluir também os dados Android deste
  ambiente**.

### 1.4 Apps Android no desktop

- Cada app tem um atalho no menu com o nome do app e o do contêiner, e o painel mostra o ícone do
  app na barra de tarefas. Cada contêiner também tem um atalho próprio, que abre o Android inteiro.
  Por exemplo, num contêiner chamado "Trabalho", os atalhos são "Calculadora (Trabalho)" e
  "Waydroid (Trabalho)".
- Nas imagens Android 13, as notificações aparecem no desktop com o nome e o ícone do app, ligadas
  ao atalho do contêiner certo.
- Ao abrir um app pelo atalho, abre junto a janela **Configurar aplicativo Android**, com **Usar o
  mouse como toque** e **Usar as setas como gestos**. A mudança do mouse vale depois que o app
  reinicia; o botão **Reiniciar aplicativo…** faz isso.
- **Mostrar teclado virtual** (desligado por padrão) mostra o teclado do Android na tela, mesmo com
  um teclado físico. Vale para o contêiner inteiro.
- **Ligar ao entrar** (desligado por padrão) deixa o Android pronto desde que você entra no
  desktop, então os apps abrem sem esperar. Em troca, ocupa memória o tempo todo.

### 1.5 Envio de arquivos

- **Do Linux para o Android:** pelo Gerenciador (**Enviar arquivos**). O arquivo chega na pasta
  `Download` do Android e aparece nas galerias.
- **Do Android para o Linux:** toque em **Compartilhar** no Android. Se houver uma lista de destinos,
  escolha **Linux**. Quando ele é o único destino compatível, o Android pode enviar o arquivo direto,
  sem mostrar a lista. O arquivo chega à pasta Downloads do Linux, com o aviso "Recebido do Android".

---

## 2. Explicação técnica

Caminhos de código são relativos a `src/multipak` (o app) ou a `third_party/waydroid` (o runtime).

### 2.1 Visão geral dos módulos

| Módulo | Papel |
| --- | --- |
| `android/instances.py` (`ensure_runtime`, `create`, `upgrade`, `remove`, `register_shortcut`, `set_keep_ready`) | contêineres, atalho do contêiner e "Ligar ao entrar" |
| `android/instances_helper.py` | instalação privilegiada do runtime e do serviço root |
| `android/settings.py`, `kirigami/android_settings.py`, `kirigami/AndroidSettings.qml` | janela de preferências de cada app |
| `kirigami/AndroidEnvironmentsPage.qml`, `kirigami/android_environments.py` | contêineres Android na seção Contêineres MultiPak |
| `multipak-waydroid`, `multipak_instance.py` | o comando e o contexto de cada contêiner |
| `multipak_session.py` | sessões autenticadas e sockets de cada contêiner |
| `multipak_desktop.py` | idioma, fuso, tema e `diagnose` |
| `multipak_input.py` | mouse como toque, setas, teclado virtual, volume e o app auxiliar |
| `multipak_files.py`, `multipak_outbox.py` | envio de arquivos nos dois sentidos |
| `data/scripts/waydroid-net.sh` | rede de cada contêiner |
| `tools/services/user_manager.py`, `tools/services/notification_manager.py` | atalhos dos apps e notificações |

As mudanças nos arquivos do Waydroid estão marcadas "MultiPak" no código e listadas em
`third_party/waydroid/MULTIPAK-NOTICE`.

### 2.2 O runtime e o Waydroid do sistema

- O runtime fica em `/usr/local/bin/multipak-waydroid`, e cada contêiner é uma instância dele
  (`--instance <id>`), com a pasta `/var/lib/multipak-waydroid/instances/<id>`. Um serviço root por
  contêiner (`multipak-waydroid@<id>.service`) sobe com o computador. A sessão do usuário roda na
  unidade `multipak-android-session-<id>`.
- Só o dono do contêiner (ou o root) pode iniciar a sessão e chamar o serviço. Cada contêiner tem o
  seu nome no D-Bus (`id.waydro.MultiPak.Container.<id>`) e o seu binderfs.
- Antes de preparar um contêiner, `android/instances.ensure_runtime` confere o Waydroid do
  sistema: o comando `waydroid` precisa existir, o LXC precisa ser 3 ou mais recente
  (`lxc-info --version`) e o módulo `gbinder` precisa abrir no Python do sistema. Se algo faltar, o
  Assistente e a seção Contêineres MultiPak mostram a mesma janela do Distrobox
  (`containers/distrobox_setup.py`): instalar com `rpm-ostree install waydroid`, reiniciar, esperar
  uma atualização em andamento ou, sem `rpm-ostree`, o **Ver como**
  (`https://docs.waydro.id/usage/install-on-desktops`).
- **SELinux e AppArmor:** com o SELinux ligado e a política do Waydroid do Fedora instalada, o
  contêiner usa os contextos dela (`container_runtime_t` e `waydroid_rootfs_t`), sem mudar a
  política do computador. Num LXC compilado sem AppArmor, as opções de AppArmor saem da
  configuração.
- `bugreport` e `first-launch` não estão disponíveis, e o `waydroid-sensord` do computador não é
  iniciado.

### 2.3 A rede de cada contêiner

- Cada contêiner tem uma ponte própria, `mpw<id>`, numa sub-rede própria `10.203.N.0/24` (o
  computador fica com `10.203.N.1`).
- Um `dnsmasq` próprio entrega o endereço (DHCP) e responde ao DNS só nessa ponte.
- O tráfego para fora sai por NAT, com tabelas do nftables com o nome do contêiner.
- **firewalld (Fedora, Bazzite e outros):** uma interface sem zona cai na zona padrão, que bloqueia
  o DHCP (porta 67) e o DNS (porta 53), e o Android fica sem internet. Por isso, enquanto o
  contêiner roda, o MultiPak põe a ponte na zona `trusted` e a tira quando a rede desce. A mudança
  vale só em tempo de execução, não fica gravada na configuração do firewall e não mexe na
  `waydroid0` do Waydroid do sistema. Se o firewalld for recarregado com o contêiner aberto, a ponte
  volta para a zona `trusted` na próxima partida.

### 2.4 O app auxiliar

**MultiPak Android Controller** (`io.github.blacksignum.multipak.controller`, código em
`android/controller`): o app do MultiPak dentro de cada contêiner, chamado de "app auxiliar" no
resto deste texto. Faz as setas como gestos (o serviço de acessibilidade `ArrowService`) e manda
ao Linux os arquivos compartilhados no Android (`ShareActivity`, seção 2.7). Não aparece na
gaveta de apps. A sessão o instala ou atualiza depois de responder à notificação de desbloqueio do
Android, quando ele ainda não está instalado ou quando o SHA-256 do APK mudou. O envio de
arquivos fica disponível assim que essa instalação termina, ainda na primeira sessão.

### 2.5 Integração com o desktop

- **Atalhos dos apps** (`user_manager.py`): `multipak-waydroid.<id>.<pacote>.desktop`, com o nome
  "App (contêiner)", `Exec` que abre o app no contêiner certo e `StartupWMClass=waydroid.<pacote>`,
  o mesmo nome que o compositor dá à janela do app. A ação "App Settings" abre as informações do app
  no mesmo contêiner. Os atalhos acompanham os pacotes instalados e os antigos de cada contêiner
  são apagados.
- **Ícones no Gerenciador:** o atalho aponta para o ícone em
  `/var/lib/multipak-waydroid/instances/<id>/…`, fora da pasta pessoal. O Flatpak do MultiPak só
  tem acesso à pasta pessoal, então o Gerenciador lê esse ícone por um comando no sistema e guarda
  uma cópia (`icon.png`) com o registro do app.
- **Atalho do contêiner** (`register_shortcut`): `multipak-waydroid-<id>.desktop`, "Waydroid
  (contêiner)", que liga o Android e roda `show-full-ui`.
- **Notificações** (`notification_manager.py`): a notificação leva o atalho do contêiner
  correspondente (`multipak-waydroid.<id>.<pacote>`). Só as imagens Android 13 (LineageOS 20)
  encaminham notificações ao desktop.
- **Idioma e fuso** (`multipak_desktop.sync`): quando o Android fica pronto, o MultiPak copia para
  ele o idioma do desktop (`LC_ALL`, `LC_MESSAGES` ou `LANG`) e o fuso (`TZ` ou `/etc/localtime`),
  só quando são diferentes. A mudança vale a partir da próxima partida.
- **Tema claro ou escuro:** a sessão lê a escolha do desktop pelo portal
  (`org.freedesktop.appearance` `color-scheme`: 1 é escuro, 2 é claro; 0, sem preferência, deixa
  o Android como está) e pede ao serviço root `NightMode`, que roda um de
  dois comandos fixos (`cmd uimode night yes` ou `no`). Vale na hora. A sessão também ouve o sinal
  `SettingChanged` do portal e troca o tema do Android quando o do desktop muda.
- **Volume:** na primeira vez que cada contêiner fica pronto, a sessão pede ao serviço root
  `MediaVolumeMax`, que só roda comandos fixos (`cmd media_session volume --stream 3`) para pôr a
  mídia no máximo. O Android 13 informa a escala no `--get`; o Android 11 só a informa quando recusa
  um `--set 999`, que não muda nada. A marca `media_volume_max` em `input-preferences.json` faz isso
  acontecer uma vez; se você mudar o volume no Android depois, a sua escolha fica.
- **Preferências de cada app** (`multipak-waydroid --instance <id> app-config get|set <pacote>
  [--touch on|off] [--arrows on|off]`): o mouse como toque entra na lista
  `persist.waydroid.fake_touch`, que o Android limita a 91 bytes. As setas entram na lista
  `multipak_arrow_packages` das configurações seguras do Android, e o `ArrowService` do app
  auxiliar fica ligado enquanto a lista tiver algum app. Os outros serviços de acessibilidade são
  preservados. A janela de preferências abre ao lado do app (`app launch`; `--no-settings` não a
  abre).
- **Teclado virtual** (`multipak-waydroid --instance <id> keyboard get|on|off`): grava
  `Settings.Secure show_ime_with_hard_keyboard`. A escolha fica nas preferências do contêiner, é
  aplicada na hora se o Android estiver ligado e de novo a cada app aberto; uma mudança feita dentro
  do Android vale só até o próximo app abrir.
- **Ligar ao entrar:** grava `~/.config/autostart/multipak-android-<id>-ready.desktop`, que liga a
  sessão do Android em segundo plano quando o desktop inicia, com a mesma unidade que o
  Gerenciador usa. O serviço root já subiu com o computador, então não há senha. O consumo de
  memória aparece no cartão do contêiner. Desligar só apaga o arquivo; remover o contêiner também o
  apaga.

### 2.6 Propriedades do Android e proteção do disco

- **Propriedades do Android:** o `waydroid_base.prop` de cada contêiner ganha
  `debug.sf.nobootanimation=1` (sem animação de boot), `config.disable_networktime=true` (a hora
  vem do desktop) e `config.disable_otadexopt=true` (sem a otimização de apps das atualizações OTA
  do Android). Um arquivo vazio montado por cima de `/system/etc/init/perfetto.rc` impede os
  serviços de rastreamento de subir. O runtime só gera esses arquivos ao criar ou atualizar o
  contêiner: para um contêiner que já existe, use **Atualizar contêiner**.
- **Proteção do disco do computador** ([issue 2438 do Waydroid](https://github.com/waydroid/waydroid/issues/2438)): o LineageOS 20 manda o ioctl
  `F2FS_IOC_SHUTDOWN` (`0x8004587d`) ao desligar quando `/data` é f2fs. Como o `/data` do
  contêiner é uma pasta do computador montada por bind e o contêiner tem `sys_admin`, num
  computador com f2fs isso desligaria o sistema de arquivos do próprio computador. O `waydroid.seccomp` nega esse ioctl (`EPERM`), com máscara de 32 bits no
  número. Vale para contêineres novos e para os que passam por **Atualizar contêiner**, que copia o
  seccomp de novo.

### 2.7 Envio de arquivos

O MultiPak transfere arquivos individuais entre o Linux e o Android.

**Linux → Android.** O arquivo chega em `Download` do Android e aparece nos apps e nas galerias.

- **Gerenciador:** contêiner → ⋮ → **Enviar arquivos** abre o seletor e depois uma janela com a
  barra ("Enviando para X", "Concluído", que fecha sozinha) e **Cancelar**.
- **Linha de comando:** `multipak-waydroid --instance <id> send ARQUIVO...` (`--progress` troca os
  avisos por linhas `START`/`PROGRESS`/`DONE`/`ERROR`, que o Gerenciador lê).
- Com o Android desligado, o envio só avisa: "O Android está desligado. Inicie uma sessão para
  enviar arquivos." Congelado, ele é descongelado para receber e congelado de novo no fim.
- Só arquivos: pastas são recusadas com aviso. Um nome que já existe em `Download` ganha `(1)`,
  `(2)`…
- **Como funciona** (`multipak_files.py`): o comando, como o usuário, abre o arquivo e um pipe, e
  passa só o pipe ao serviço root (`SendFile`, D-Bus `hst`, só para o dono). O root confere que é
  um pipe legível (nunca o reabre), confere o nome (sem `/`, sem caracteres de controle, até 255
  bytes) e entrega o pipe a um `sh` dentro do Android, como o usuário `shell` (2000) com o grupo
  `media_rw` (1023; sem ele, a visão FUSE recusa a escrita, e o `lxc-attach` não dá grupos extras),
  que grava em `/mnt/user/0/emulated/0/Download/<nome>` pela visão FUSE do MediaProvider. Nome e
  tamanho vão como argumentos, nunca no texto do script. O script não substitui arquivos (`set -C`)
  e apaga o arquivo se o tamanho final não for o anunciado: é assim que **Cancelar** (o comando
  fecha o pipe antes do fim) não deixa metade de arquivo. Um envio por vez.
- O que o usuário `shell` grava não entra sozinho no MediaStore (como no `adb push`), então o root
  pede a varredura só daquele arquivo (`content call --uri content://media/ --method scan_file`,
  comando fixo, até 30 s). Se ela falhar, o arquivo já está lá e o envio vale; só demora a aparecer
  nas galerias.

**Android → Linux.** Ao tocar em **Compartilhar**, o Android pode abrir diretamente o app auxiliar
quando **Linux** for o único destino compatível. Se o seletor aparecer, escolha **Linux**.
O arquivo chega à pasta Downloads do Linux, com o aviso "Recebido do Android".

- O app auxiliar abre cada arquivo compartilhado (só endereços `content://`, para outro app não
  fazê-lo mandar os arquivos privados do próprio auxiliar), copia para `files/<n>.part` e renomeia
  para `files/sent/<ms>-<aleatório>-<nome>` quando termina. Texto compartilhado sem arquivo vira
  `Android.txt`. Até 16 arquivos esperando.
- O serviço root vigia `files/sent` e emite o sinal D-Bus `FilesWaiting`, sem dados; a sessão chama
  `TakeFiles()` (só o dono), que abre cada arquivo sem seguir links, exige arquivo regular com um
  único link e o usuário Android do auxiliar como dono, confere o nome, apaga o arquivo e devolve
  nome e arquivo aberto (D-Bus `a(sh)`). O resto da pasta é apagado.
- A sessão copia para a pasta Downloads do `xdg-user-dirs` com um nome novo (`O_EXCL`, sem seguir
  links; `(1)`, `(2)`… se o nome existir), cada arquivo numa thread, e recusa se sobrar menos de
  1 GiB livre.

### 2.8 Onde olhar quando algo dá errado

- `multipak-waydroid --instance <id> diagnose`: mostra, em JSON, se a imagem e o desktop suportam
  notificações, a versão do gbinder, e o idioma e o fuso do desktop e do Android.
- `journalctl --user -u multipak-android-session-<id>`: a sessão do usuário.
- `journalctl -u multipak-waydroid@<id>`: o serviço root do contêiner.
- `~/.local/share/multipak/android-instances/<id>/input-preferences.json`: as preferências do
  contêiner.
- `~/.local/share/multipak/installations/<id>/installation.log`: o log de cada instalação de app.
