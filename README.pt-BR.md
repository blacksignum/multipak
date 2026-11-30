<p align="center"><img src="src/multipak/kirigami/assets/multipak.svg" alt="MultiPak" width="128"></p>

<h1 align="center">MultiPak 1.1.0</h1>

<p align="center"><a href="README.md">English</a> | <strong>Português (Brasil)</strong></p>

<p align="center">O MultiPak é uma ferramenta gráfica para sistemas Linux atômicos que instala pacotes em vários formatos sem alterar o sistema base. Basta abrir um arquivo de pacote e o Assistente de Instalação cuida do resto.</p>

<hr>

<h3 align="center">Recursos</h3>

<hr>

- **Instala automaticamente pacotes de distribuições** e suas dependências em
  contêineres Distrobox. Veja na tabela abaixo quais distribuições são compatíveis.
- **Instala snaps sem snapd** a partir de um arquivo, de um link ou da Snap Store,
  incluindo os serviços em segundo plano.
- **Executa AppImages**, oferecendo instalar as dependências que faltam no seu sistema.
- **Instala aplicativos Android** em contêineres separados com Android 11 ou 13 usando
  o Waydroid.
- **Integra o Android ao seu desktop:** os aplicativos usam o seu idioma, fuso horário e
  tema claro ou escuro, e os arquivos vão do Android para o Linux e vice-versa. Em cada
  aplicativo, escolha se o mouse funciona como toque e se as setas funcionam como gestos.
- **Gerencia seus contêineres num só lugar:** veja os aplicativos de cada um, atualize,
  pare, reinicie ou remova os contêineres Distrobox, e crie ou remova os contêineres Android.
- **Sempre atualizado.** Novas versões das distribuições aparecem automaticamente, sem
  precisar atualizar o MultiPak (exceto Slackware, Pisi Linux e Android).
- **Mostra tudo antes de instalar.** Você vê o aplicativo, o contêiner e o grau de
  confiança do MultiPak na escolha.
- **Procura uma alternativa em Flatpak** na sua loja de aplicativos (Bazaar, GNOME
  Software ou KDE Discover).

<hr>

<h3 align="center">Pacotes suportados</h3>

<hr>

<div align="center">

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

</div>

\* Pacotes do Alpine e aplicativos Android usam a mesma extensão `.apk`; o MultiPak os
diferencia pelo conteúdo.

<hr>

<h3 align="center">Capturas de tela</h3>

<hr>

<p align="center"><img src="docs/screenshots/1.1.0/overview.png" alt="Gerenciador de Aplicativos e Assistente de Instalação do MultiPak"></p>

<hr>

<h3 align="center">Instalação</h3>

<hr>

O MultiPak é um único Flatpak, com o Assistente de Instalação e o Gerenciador de Aplicativos.

1. Baixe o arquivo `.flatpak` em [Releases](https://github.com/blacksignum/multipak/releases).
2. Abra-o com um instalador de Flatpak, como Bazaar, Discover, GNOME Software ou Warehouse,
   e clique em **Instalar**.

<hr>

<h3 align="center">Atualizações</h3>

<hr>

As atualizações assinadas chegam pela sua loja de aplicativos, como em qualquer outro
Flatpak. O MultiPak avisa quando sai uma versão nova, e você pode pedir para ser lembrado
depois. Uma atualização de segurança obrigatória bloqueia novas instalações até o MultiPak
ser atualizado; você ainda pode ver e desinstalar seus aplicativos.

<hr>

<h3 align="center">Compatibilidade</h3>

<hr>

O MultiPak é voltado ao Universal Blue (Bazzite, Aurora e Bluefin) e aos Fedora Atomic
Desktops (Silverblue e Kinoite). É desenvolvido no Bazzite e testado em todas essas
distribuições. Também pode funcionar no openSUSE (Kalpa e Aeon), no KDE Linux e em outras
distribuições, inclusive as não atômicas, mas ainda não foi testado nelas.

Alguns formatos precisam de mais do que o próprio Flatpak já oferece:

- **Pacotes de distribuição:** Distrobox 1.8 e Podman 5 ou mais recentes, sem root.
  Em sistemas rpm-ostree sem o Distrobox, o MultiPak oferece instalá-lo; isso pode pedir
  sua senha e exige reiniciar.
- **RPM sem contêiner:** só em sistemas rpm-ostree.
- **Aplicativos Android:** Waydroid e sessão Wayland. Em sistemas rpm-ostree sem o Waydroid,
  o MultiPak oferece instalá-lo; isso pode pedir sua senha e exige reiniciar.
  Criar um contêiner pede sua senha e baixa as imagens do Android.
  [Veja como funciona a integração com o Waydroid.](docs/howwaydroidintegrationworks.pt-BR.md)

<hr>

<h3 align="center">Avisos importantes</h3>

<hr>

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

<hr>

<h3 align="center">Documentação</h3>

<hr>

Estes documentos estão em inglês.

- [Registro de mudanças](CHANGELOG.md)
- [Como contribuir](CONTRIBUTING.md)
- [Desenvolvimento local](docs/development.md)
- [Arquitetura](docs/architecture.md)

<hr>

<h3 align="center">Licença</h3>

<hr>

O MultiPak é licenciado sob a `GPL-3.0-only`. Componentes de terceiros mantêm as próprias licenças.

Veja [LICENSE](LICENSE) e [NOTICE](NOTICE) para a licença e as atribuições.
