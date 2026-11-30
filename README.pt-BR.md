<p align="center"><img src="src/multipak/kirigami/assets/multipak.svg" alt="MultiPak" width="128"></p>

<h1 align="center">MultiPak 1.1.0</h1>

<p align="center"><a href="README.md">English</a> | <strong>Português (Brasil)</strong></p>

<p align="center"><strong>MultiPak</strong></p>

<p align="center">O MultiPak é uma ferramenta gráfica para sistemas Linux atômicos que instala pacotes em vários formatos sem alterar o sistema base. Basta abrir um arquivo de pacote e o Assistente de Instalação cuida do resto.</p>

## Recursos

- **Instala automaticamente pacotes de distribuições** e suas dependências em
  contêineres Distrobox. Veja na tabela abaixo quais distribuições são compatíveis.
- **Instala snaps sem snapd** a partir de um arquivo, de um link ou da Snap Store,
  incluindo os serviços em segundo plano.
- **Executa AppImages**, mesmo quando precisam de bibliotecas que seu sistema não tem.
- **Instala aplicativos Android** em contêineres separados com Android 11 ou 13 usando
  o Waydroid. Gerencie os contêineres no MultiPak e compartilhe arquivos entre Android
  e Linux.
- **Sempre atualizado.** Novas versões das distribuições aparecem automaticamente, sem
  precisar atualizar o MultiPak (exceto Slackware e Pisi Linux).
- **Mostra tudo antes de instalar.** Você vê o aplicativo, o contêiner e o grau de
  confiança do MultiPak na escolha.
- **Procura uma alternativa em Flatpak** na sua loja de aplicativos (Bazaar, GNOME
  Software ou KDE Discover) antes da instalação.

### Pacotes suportados

| Pacote | Extensões | Como funciona |
| :---: | :---: | :---: |
| RPM (Fedora, Mageia, openSUSE, ALT Linux) | `.rpm` | [↗](docs/howrpmcompatibilityworks.pt-BR.md) |
| DEB (Debian, Ubuntu) | `.deb` | [↗](docs/howdebcompatibilityworks.pt-BR.md) |
| Arch Linux | `.pkg.tar`, `.pkg.tar.zst`, `.pkg.tar.xz`, `.pkg.tar.gz`, `.pkg.tar.bz2` | [↗](docs/howarchcompatibilityworks.pt-BR.md) |
| Alpine Linux | `.apk`\* | [↗](docs/howalpinecompatibilityworks.pt-BR.md) |
| Void Linux | `.xbps` | [↗](docs/howvoidcompatibilityworks.pt-BR.md) |
| Solus | `.eopkg` | [↗](docs/howsoluscompatibilityworks.pt-BR.md) |
| Slackware | `.txz`, `.tgz`, `.tar.xz`, `.tar.gz` | [↗](docs/howslackwarecompatibilityworks.pt-BR.md) |
| Gentoo | `.gpkg.tar` | [↗](docs/howgentoocompatibilityworks.pt-BR.md) |
| Pisi Linux | `.pisi` | [↗](docs/howpisicompatibilityworks.pt-BR.md) |
| SliTaz | `.tazpkg` | [↗](docs/howslitazcompatibilityworks.pt-BR.md) |
| Puppy Linux | `.pet` | [↗](docs/howpuppycompatibilityworks.pt-BR.md) |
| Snap | `.snap` | [↗](docs/howsnapcompatibilityworks.pt-BR.md) |
| AppImage (tipos 1 e 2) | `.AppImage` | [↗](docs/howappimagecompatibilityworks.pt-BR.md) |
| Android | `.apk`\*, `.apkm`, `.apks`, `.xapk` | [↗](docs/howandroidcompatibilityworks.pt-BR.md) |

\* Pacotes do Alpine e aplicativos Android usam a mesma extensão `.apk`; o MultiPak os
diferencia pelo conteúdo.

## Capturas de tela

### Gerenciador de Aplicativos
<p align="center"><img src="docs/screenshots/1.1.0/application-manager.png" alt="Gerenciador de Aplicativos"></p>

### Assistente de Instalação
<p align="center"><img src="docs/screenshots/1.1.0/installation-welcome.png" alt="Assistente de Instalação"></p>

### Configurações da instalação
<p align="center"><img src="docs/screenshots/1.1.0/installation-settings.png" alt="Configurações da instalação"></p>

### Resumo da instalação
<p align="center"><img src="docs/screenshots/1.1.0/installation-summary.png" alt="Resumo da instalação"></p>

### Instalação em andamento
<p align="center"><img src="docs/screenshots/1.1.0/installation-progress.png" alt="Instalação em andamento"></p>

### Instalação concluída
<p align="center"><img src="docs/screenshots/1.1.0/installation-completed.png" alt="Instalação concluída"></p>

## Instalação

O MultiPak é um único Flatpak, com o Assistente de Instalação e o Gerenciador de Aplicativos.

1. Baixe o arquivo `.flatpak` em [Releases](https://github.com/blacksignum/multipak/releases).
2. Abra-o com um instalador de Flatpak, como Bazaar, Discover, GNOME Software ou Warehouse,
   e clique em **Instalar**.

Ou, no terminal: `flatpak install --user multipak-1.1.0-x86_64.flatpak`

## Atualizações

As atualizações assinadas chegam pela sua loja de aplicativos, como em qualquer outro
Flatpak. O MultiPak avisa quando sai uma versão nova, e você pode pedir para ser lembrado
depois. Uma atualização de segurança obrigatória bloqueia novas instalações até o MultiPak
ser atualizado; você ainda pode ver e desinstalar seus aplicativos.

## Compatibilidade

O MultiPak é voltado ao Universal Blue (Bazzite, Aurora e Bluefin) e aos Fedora Atomic
Desktops (Silverblue e Kinoite). É desenvolvido no Bazzite e testado em todas essas
distribuições. Também pode funcionar no openSUSE (Kalpa e Aeon) e no KDE Linux, mas
ainda não foi testado nelas.

Outras distribuições Linux, inclusive as não atômicas, podem funcionar se tiverem o Distrobox
1.8 ou mais recente e o Podman sem root. Em sistemas rpm-ostree sem o Distrobox, o MultiPak
oferece instalá-lo; isso pode pedir sua senha e exige reiniciar.

A instalação direta de RPM, sem contêiner, só está disponível em sistemas rpm-ostree.

Os snaps só precisam do bubblewrap, que o Flatpak já exige; o snapd não é usado. Antes de
instalar um snap, o MultiPak informa o que não consegue oferecer a ele.

Os aplicativos Android precisam do Waydroid, de uma sessão Wayland, do systemd e do PolicyKit.
O MultiPak cria os próprios contêineres Android 13 ou Android 11 e não inicializa nem muda as
configurações do Waydroid do sistema; criar um contêiner pede autorização e baixa as imagens do
Android. A tradução ARM opcional está disponível para o Android 13 em x86_64.
[Veja como funciona a integração com o Waydroid](docs/howwaydroidintegrationworks.pt-BR.md).

## Avisos importantes

- Instale pacotes apenas de fontes em que você confia. Os contêineres Distrobox e os snaps
  compartilham sua pasta pessoal, seus dispositivos e sua sessão, então não são uma área
  isolada de segurança.
- Os aplicativos Android mantêm a separação entre aplicativos do próprio Android e não
  enxergam sua pasta pessoal, mas compartilham a rede, a tela, o som e a placa de vídeo, e o
  contêiner deles é iniciado com privilégios de sistema, como no Waydroid.
- A instalação direta de RPM pelo rpm-ostree é o último recurso: pode causar conflitos de
  dependências, afetar as atualizações do sistema e exige reiniciar.
- Quando você desinstala o último aplicativo de um contêiner, o MultiPak oferece apagar o
  contêiner. A pasta pessoal dele é mantida, a menos que você escolha o contrário.
  [Veja como o MultiPak gerencia os contêineres](docs/howcontainermanagementworks.pt-BR.md).

## Documentação

Estes documentos estão em inglês.

- [Registro de mudanças](CHANGELOG.md)
- [Como contribuir](CONTRIBUTING.md)
- [Desenvolvimento local](docs/development.md)
- [Arquitetura](docs/architecture.md)

## Licença

O MultiPak é licenciado sob a `GPL-3.0-only`. Componentes de terceiros mantêm as próprias licenças.

Veja [LICENSE](LICENSE) e [NOTICE](NOTICE) para a licença e as atribuições.
