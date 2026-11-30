# Como o MultiPak instala pacotes Android (APK, APKM, APKS e XAPK)

*MultiPak 1.1.0.*

---

## 1. Explicação simples

### 1.1 O que é um APK?

APK é o formato dos apps Android. Um app pode vir num APK só ou dividido em vários: um APK
principal e outros com o que muda de um aparelho para outro (o processador, o tamanho da tela e
o idioma). Fora da loja do Google, os APKs divididos costumam vir juntos num único arquivo.
O MultiPak aceita estes formatos:

| Formato | O que é |
| --- | --- |
| `.apk` | o app num APK só |
| `.apkm` | APKs divididos num arquivo, do APKMirror |
| `.apks` | APKs divididos num arquivo, do bundletool (Google) e do SAI |
| `.xapk` | APKs divididos num arquivo, do APKPure; pode trazer dados extras do app (arquivos OBB) |

O MultiPak reconhece o formato pelo conteúdo, não pela extensão. Por isso um `.apk` do Alpine
Linux não é confundido com um app Android.

### 1.2 O que o MultiPak faz?

1. **Lê o pacote** sem instalar nem rodar nada: nome, ícone, versão, a versão mínima do
   Android e os processadores que o app aceita.
2. **Sugere o Android:** a versão mais nova que ele sabe preparar (seção 1.3).
3. **Instala num contêiner Android** feito com o Waydroid (seção 1.4). Num pacote com várias
   partes, escolhe só as que servem para o seu computador.
4. **Prepara a tradução ARM** quando o app precisa dela (seção 1.5).
5. **Atalho no menu**, com o ícone do app.

Os contêineres Android, o que é preciso instalar e a ligação com o desktop estão no
[guia da integração com o Waydroid](howwaydroidintegrationworks.pt-BR.md).

### 1.3 Qual Android?

O MultiPak cria contêineres com **Android 13** e **Android 11**, e sugere o 13. A tela explica a
sugestão, com o grau de confiança:

- **Forte:** o app foi feito para o Android 13.
- **Média:** o app diz qual Android exige, mas não foi feito para o 13.
- **Fraca:** o pacote não diz qual Android exige.

Quando o app exige um Android que o destino não tem:

- **Mais novo que o 13:** o app é recusado logo ao abrir o pacote. O Assistente mostra que o
  MultiPak e o Waydroid funcionam até o Android 13 e que, por isso, o app não pode ser instalado.
- **O 12 ou o 13, com um Android 11 escolhido nas configurações avançadas** (um contêiner novo, um
  existente ou o Waydroid do sistema): um aviso logo abaixo da escolha diz que o contêiner
  escolhido usa o Android 11 e pede uma versão mais nova. **Continuar** fica desativado até lá.

### 1.4 Os contêineres

- Nas **Configurações padrões**, o app vai para o contêiner `MultiPak-Android-13`. Se ele ainda não
  existir, é criado na hora (a primeira vez baixa o Android e pode pedir a senha do sistema).
- Nas **Configurações avançadas**, você pode usar o contêiner padrão, criar um com outro nome
  ou escolher um contêiner existente do MultiPak. Se o Waydroid do sistema estiver preparado,
  a opção **Waydroid (ambiente existente)** instala o app diretamente nele. Nesse caso, vale a
  versão do Android já instalada no ambiente.

A criação e a gestão dos contêineres estão no
[guia da integração com o Waydroid](howwaydroidintegrationworks.pt-BR.md#13-a-seção-contêineres-multipak).

### 1.5 Apps feitos só para ARM

Alguns apps só têm versão para processadores ARM, como os de celular. Ao instalar um deles, o
MultiPak mostra a **camada de tradução ARM** em **Dependências extras** e a configura quando você
confirma a instalação.
Ela é um componente do Google: não vem junto com o MultiPak e só é baixada nessa hora. Se o
contêiner já tiver uma camada que sirva, ela é reaproveitada. Instalar a camada reinicia o
Android.

Funciona no **Android 13** em computadores **x86_64** com SSE4.2.

### 1.6 Remover

- **Desinstalar** remove o app do Android, o atalho e o registro do MultiPak. Os dados do app,
  o contêiner e os outros apps são preservados.
- Se era o último app do contêiner, o Gerenciador oferece remover o contêiner também, com ou sem
  os dados guardados.

---

## 2. Explicação técnica

Caminhos de código são relativos a `src/multipak`.

### 2.1 Visão geral dos módulos

| Módulo | Papel |
| --- | --- |
| `metadata.py` | separa APK Android (ZIP) de APK do Alpine (TAR com gzip) |
| `android/apk.py` (`inspect_apk`) | leitura do XML binário do manifesto e dos recursos |
| `android/bundle.py` (`inspect_android`, `select_parts`, `select_variant`) | APKM, APKS e XAPK: partes, variantes e OBB |
| `android/apks.py` | leitura do `toc.pb` do bundletool |
| `integration/suggestions.py` (`android_suggestion_details`, `android_too_new`, `android_version_mismatch`) | sugestão do Android, confiança e os avisos de versão |
| `kirigami/live.py` (`inspect_installation`) | leitura do pacote no Assistente e recusa logo ao abrir |
| `kirigami/main.py` (`androidSelectionValid`, `androidVersionProblem`), `kirigami/AndroidPage.qml`, `kirigami/AndroidAdvancedPage.qml` | escolha do contêiner, conferência da versão e o aviso nas configurações avançadas |
| `android/backend.py` (`install`, `_finish`, `cleanup`) | instalação, atalhos e remoção |
| `android/instances.py` (`create`, `discover_system`) | contêiner padrão e Waydroid existente |
| `android/translation.py`, `android/translation_helper.py` | tradução ARM |
| `android/expansions.py` | cópia dos OBB |
| `android/containers.py` | oferta de remover o contêiner vazio |

### 2.2 Leitura

- Nada do pacote é executado. O manifesto (`AndroidManifest.xml`) e os recursos são lidos
  direto do XML binário, com limites (4 MB para o manifesto, 32 MB para os recursos, até
  100.000 entradas).
- Um ZIP com `AndroidManifest.xml` é um APK. Com `toc.pb`, é um APKS. Sem os dois, as partes
  são lidas uma por uma: se houver OBB ou `manifest.json`, é XAPK; se não, APKM.
- Limites dos conjuntos: até 512 partes, 2 GiB por parte e 8 GiB no total.
- Todas as partes precisam ser do mesmo app e da mesma versão, com uma única parte principal,
  sem identificadores repetidos e sem dependência faltando. Num APKS, todas as variantes precisam
  ter a mesma identidade.
- Nome e ícone de `info.json` e `icon.png` só são usados quando a parte principal não traz os
  seus. Identidade, versões e compatibilidade vêm sempre dos APKs.
- Os OBB precisam se chamar `main.<n>.<app>.obb` ou `patch.<n>.<app>.obb` e ficar num caminho
  previsto. Cada um tem tamanho e SHA-256 conferidos.
- A leitura das partes segue o `ApkFile.java` do App Manager (GPL-3.0+).
- Logo depois da leitura, `android_too_new` recusa o app se a versão mínima dele for maior que a
  do perfil mais novo (Android 13, SDK 33), e o Assistente mostra o motivo na tela de erro. A
  recusa vale também para o Waydroid do sistema, porque nenhuma imagem do Waydroid passa do
  Android 13.
- Na escolha do contêiner, `androidSelectionValid` só deixa seguir se a versão mínima do app couber
  na versão do Android escolhido: a do perfil, num contêiner do MultiPak, ou a do `build.prop`, no
  Waydroid do sistema. Quando não cabe, `androidVersionProblem` (com `android_version_mismatch`)
  dá o texto do aviso nas configurações avançadas.

### 2.3 Escolha das partes

- **APKM e XAPK** (`select_parts`): ficam a parte principal, os recursos e os idiomas, mais uma
  arquitetura para o app inteiro (sem misturar 32 e 64 bits) e, para cada módulo, a densidade de
  tela mais próxima da do Android (`wm density`).
- **APKS** (`select_variant`): escolhe a variante completa de número mais alto que combina com o
  SDK, as arquiteturas e a densidade do contêiner, sem misturar APKs de variantes diferentes. Se
  nenhuma servir, tenta de novo contando com as arquiteturas ARM.
- Cada parte escolhida é extraída com nome gerado pelo MultiPak e com o SHA-256 conferido de
  novo.

### 2.4 Instalação

1. O pacote é copiado para a pasta da transação e lido de novo. Se a cópia não for igual ao que
   foi revisado, a instalação para. O SHA-256 da cópia fica guardado, e **Tentar novamente** só
   continua se ele não mudou.
2. O contêiner é criado se ainda não existir, e o Android é ligado.
3. Se o app precisar de ARM e a tradução tiver sido aceita na revisão, ela é instalada (seção
   2.5). Depois, `compatible` confere as arquiteturas.
4. Se o app já estiver no Android e não tiver sido instalado por esta transação, nada é mudado.
5. Um APK simples vai por `waydroid app install`. Um conjunto vai numa única sessão do
   instalador do Android (`pm install-create`, `install-write` e `install-commit`), com uma só
   autorização. Antes, se alguma parte escolhida exigir um Android mais novo que o do contêiner, a
   instalação para. Se algo falhar, a sessão é abandonada. Os arquivos passam por uma pasta de troca
   sem privilégios, que também funciona no Flatpak (`android/staging.py`).
6. Os OBB são copiados para `Android/obb/<app>/`.
7. O atalho do menu (`multipak-waydroid.<contêiner>.<app>.desktop`) é criado.

### 2.5 Tradução ARM

- A tradução é o `libndk_translation`, do Google. O MultiPak baixa um arquivo fixo (uma revisão
  do repositório `supremegamers/vendor_google_proprietary_ndk_translation-prebuilt`), até 64 MB,
  e confere a soma SHA-256 antes de usar. Nenhum código baixado é executado.
- A organização das pastas e as propriedades do Android (`ro.dalvik.vm.native.bridge` e as
  listas de arquiteturas) seguem o Waydroid Extras Script (`stuff/ndk.py`, GPL-3.0+).
- Só no Android 13 (SDK 33) em x86_64, com processador que tenha SSE4.2. Uma propriedade que
  anuncia ARM, sozinha, não conta como tradução: é preciso que `ro.dalvik.vm.native.bridge`
  esteja definida. Se o contêiner já tiver outra tradução, ela é preservada. A instalação
  reinicia o Android.
- Na revisão, `inspect_plan` não liga nem inicializa o Android: com ele desligado, a tela só diz
  que a tradução pode ser necessária.

### 2.6 Remoção

- `pm uninstall -k` remove o app e mantém os dados dele. Depois, a lista de pacotes do Android
  é consultada de novo para confirmar.
- Se o contêiner ficou sem apps do usuário (o app auxiliar do MultiPak não conta) e nenhum outro
  registro aponta para ele, o Gerenciador oferece removê-lo (`android/containers.py`).

### 2.7 O Waydroid existente

O Android do Waydroid do sistema só é oferecido nas Configurações avançadas (`discover_system`), e
só quando já foi inicializado. O MultiPak não o inicializa nem muda as configurações dele. A
conferência do Waydroid do sistema antes de preparar um contêiner está no
[guia da integração com o Waydroid](howwaydroidintegrationworks.pt-BR.md#22-o-runtime-e-o-waydroid-do-sistema).
