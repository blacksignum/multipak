# Como o MultiPak gerencia contêineres Distrobox

*MultiPak 1.1.0.*

---

## 1. Explicação simples

### 1.1 O que é um contêiner do MultiPak?

O MultiPak instala os pacotes Linux em contêineres do Distrobox (Podman): um por distribuição e
versão, como `MultiPak-Fedora-43` ou `MultiPak-Ubuntu-24.04`. Vários aplicativos da mesma
distribuição dividem o mesmo contêiner. Cada contêiner tem uma pasta pessoal própria, separada da
sua, e os atalhos dos aplicativos vão para o menu do desktop, com o ícone de cada aplicativo. A
exceção é o contêiner dos
AppImages, que usa a sua pasta pessoal, como qualquer AppImage.

O MultiPak só trata como seus os contêineres que **ele mesmo criou**. Um contêiner criado por você,
pelo Distrobox ou por outra ferramenta nunca é escolhido sozinho, não aparece na seção de
contêineres e não é atualizado nem removido pelo MultiPak, mesmo que tenha um nome parecido com os
dele. A única forma de usá-lo é escolhê-lo de propósito nas **Configurações avançadas**, em
**Utilizar um contêiner existente**.

### 1.2 Nomes

- Cada distribuição tem um nome padrão de contêiner. Se esse nome já estiver em uso por um
  contêiner que não é do MultiPak, o MultiPak deixa esse contêiner em paz e cria o seu com o
  próximo nome livre: `C2-MultiPak-Fedora-43`, depois `C3-…`, e assim por diante.
- Nas instalações seguintes, o padrão é o contêiner do MultiPak de menor número para aquela
  distribuição e versão.
- Em **Criar um contêiner personalizado**, você escolhe o nome: até 63 caracteres, letras sem
  acento, números, ponto, hífen e sublinhado, sem começar por ponto, hífen ou sublinhado. Nomes
  que começam por `MultiPak` (ou `C2-MultiPak`…) ficam reservados.
- O contêiner dos AppImages (`MultiPak-AppImages`) segue as mesmas regras de nome, mas nunca é
  usado para instalar pacotes.

### 1.3 A seção Contêineres MultiPak

Fica em **Gerenciador de Aplicativos → Contêineres MultiPak** e reúne os contêineres Distrobox e
os Android. [Veja como gerenciar os contêineres Android](howwaydroidintegrationworks.pt-BR.md#13-a-seção-contêineres-multipak).

- Cada contêiner Distrobox do MultiPak aparece num cartão, com o estado, a distribuição e o uso de
  processador e memória.
- **Iniciar**, **Parar** e **Reiniciar contêiner** ligam e desligam o contêiner.
- **Atualizar contêiner** atualiza todos os pacotes dele, com o comando do próprio Distrobox.
- **Ver aplicativos** lista os aplicativos instalados nele, com **Abrir** e **Recriar atalho**.
- **Remover contêiner** apaga o contêiner (seção 1.4).
- Em **Criar contêiner personalizado → Linux (Distrobox)**, você cria um contêiner vazio com o nome
  e a distribuição que escolher.

### 1.4 Remover

- Quando você desinstala o último aplicativo de um contêiner do MultiPak, o Gerenciador pergunta
  se quer remover o contêiner também.
- **Remover contêiner** mostra os aplicativos registrados nele e pede confirmação. Os atalhos, os
  ícones e os registros desses aplicativos saem junto.
- A pasta pessoal do contêiner fica, a menos que você marque **Excluir também a pasta pessoal do
  contêiner**. Os arquivos fora dela, dentro do contêiner, são apagados. A imagem base da
  distribuição fica, para não ser baixada de novo.
- O MultiPak não vê programas instalados no contêiner por outros meios. Eles saem junto com o
  contêiner.

### 1.5 Quando um contêiner do MultiPak é renomeado ou apagado

Se alguém renomear ou apagar por fora um contêiner do MultiPak:

- os aplicativos dele continuam no Gerenciador, com o aviso **"Contêiner não encontrado: ele foi
  apagado ou renomeado"**;
- o MultiPak **não remove nada sozinho**: você decide o que fazer;
- um contêiner novo que alguém criar com o nome antigo não é do MultiPak e nunca é usado nem
  atualizado por engano.

Você tem duas saídas:

- **Desinstalar** o aplicativo: remove só o atalho e o registro do MultiPak. Nada dentro de nenhum
  contêiner é apagado.
- **Devolver o nome original** ao contêiner (por exemplo, com `podman rename`): o MultiPak o
  reconhece de novo e os aplicativos voltam ao normal.

O contêiner dos AppImages tem uma opção a mais, **Reparar**, explicada no
[how-to dos AppImages](howappimagecompatibilityworks.pt-BR.md) (seção 1.6).

---

## 2. Explicação técnica

Caminhos de código são relativos a `src/multipak`.

### 2.1 Visão geral dos módulos

| Módulo | Papel |
| --- | --- |
| `containers/environments.py` (`discover`, `container_names`) | contêineres existentes e nomes em uso |
| `models.py` (`ExistingEnvironment`, `valid_environment_name`, `reserved_environment_name`) | posse, número `C<n>-` e regras de nome |
| `containers/environment_choices.py` (`default_environment`, `free_container_name`, `custom_name_error`) | escolha do contêiner e do nome |
| `engine.py` (`_create`) | criação, com os rótulos |
| `containers/manager.py` | registro de posse, remoção, `abandoned` e `forget` |
| `containers/dashboard.py` | seção Contêineres MultiPak: lista, ações, criação e atalhos |
| `kirigami/distrobox_containers.py`, `kirigami/DistroboxContainers.qml` | interface da seção |
| `updates.py` (`upgrade_command`) | `distrobox upgrade` |
| `appimage/container.py` (`ensure_container`, `_reclaim`) | contêiner dos AppImages |

### 2.2 Como o MultiPak reconhece os seus contêineres

- `engine._create` cria o contêiner com `distrobox create --home <pasta> --no-entry` e o rótulo
  do Podman `io.github.multipak.transaction=<ID da instalação>`. Contêineres com nome escolhido
  pela pessoa levam também `io.github.multipak.custom-name=1`, os com pasta pessoal do MultiPak
  `io.github.multipak.shared-environment=1` e as variantes completas (como o Slackware completo)
  `io.github.multipak.full-environment=1`.
- `containers/manager.remember_container` grava `environments/<nome>/container.json`, com nome, ID
  (64 caracteres hexadecimais), dono e pasta pessoal. O registro fica separado da instalação, então
  a posse continua depois que o primeiro aplicativo sai.
- `ExistingEnvironment.multipak_number` só dá um número a um contêiner com o rótulo de dono e
  com o nome que o MultiPak deu a ele: o padrão (1) ou `C<n>-` (n ≥ 2). Um nome parecido, sozinho,
  nunca basta.

### 2.3 Nomes

- `container_names()` lista **todos** os nomes em uso no Podman, criados pelo Distrobox ou não.
- `free_container_name()` devolve o nome padrão ou o menor `C<n>-` livre.
- `default_environment()` escolhe, entre os contêineres numerados do MultiPak para aquela
  distribuição e versão, o de menor número. `MultiPak-AppImages` nunca é o padrão.
- Nomes personalizados: `valid_environment_name` (`[A-Za-z0-9][A-Za-z0-9_.-]{0,62}`) e
  `reserved_environment_name` (`^(C<n>-)?MultiPak`, sem diferenciar maiúsculas). Na seção, os
  espaços do nome viram hífens antes da conferência.
- **Utilizar um contêiner existente** oferece os contêineres do Distrobox compatíveis com a
  distribuição e a versão escolhidas (`kirigami/configuration.py`).

### 2.4 A seção Contêineres MultiPak (`containers/dashboard.py`)

- `discover` lê `podman ps --all --filter label=manager=distrobox` e fica só com os contêineres
  cujo rótulo de dono é um ID válido. Se houver `container.json`, o ID e o dono precisam bater
  com ele.
- Antes de cada ação, `verified` confere de novo a identidade e a posse (`manager._inspect`: ID,
  nome, rótulo `manager=distrobox` e dono). Se algo mudou, a ação é recusada e o contêiner fica
  como está.
- Ações: `podman start`, `podman stop --time 10`, `podman restart --time 10` e, para atualizar,
  `distrobox upgrade <nome>`. O uso de processador e memória vem de `podman stats --no-stream`,
  só para os contêineres ligados.
- `create` cria um contêiner vazio pelo mesmo caminho das instalações, com o registro e o
  desfazer em caso de falha.

### 2.5 Atalhos e ícones

- Depois da instalação, `guest.py` lê dentro do contêiner os atalhos do pacote e o ícone que o
  atalho indica, entre os arquivos do próprio pacote (`/usr/share/icons/…/apps/` ou
  `/usr/share/pixmaps/`): um SVG ou o maior PNG até 512 px.
- `desktop.export_icons` copia esse ícone para `~/.local/share/icons/hicolor/<tamanho>/apps/`,
  com o nome que o atalho usa. Um ícone que já exista com esse nome não é substituído.
- O registro guarda os ícones copiados (`exported_icons`). Eles saem com o aplicativo, a não ser
  que outro aplicativo instalado use o mesmo nome.
- O resumo do assistente mostra o ícone lido do arquivo do pacote, em segundo plano e com limite
  (8 s ou 512 MB). Em pacotes grandes, fica o ícone genérico.

### 2.6 Remoção

- Ao desinstalar um aplicativo, `uninstall_application` remove o aplicativo primeiro. Depois
  oferece o contêiner se ele for do MultiPak (registro, criação pela mesma instalação ou atalho do
  contêiner com o mesmo ID), se ainda existir com a mesma identidade e se nenhum outro registro o
  usar.
- `remove_container` exige que a lista de aplicativos confirmada seja a lista atual, roda
  `podman rm --force --time 2 <ID>` e confere que o contêiner sumiu. A pasta pessoal só é apagada
  se foi criada pelo MultiPak, está montada nesse contêiner e não é usada por outro. A imagem base
  não é removida.

### 2.7 Contêiner renomeado ou apagado

- Cada aplicativo instalado num contêiner guarda o ID e o nome dele. `abandoned()` compara esses
  dados com `podman ps --all`. Se o ID não existe mais, ou existe com outro nome, o aplicativo
  recebe o aviso "Contêiner não encontrado".
- Nada é removido nessa hora. O Podman pode responder errado por um instante (armazenamento movido,
  migração com falha), e apagar registros com base só nessa resposta poderia perder registros bons.
  Se o Podman não responde, nada é marcado.
- Nesse caso, desinstalar chama `forget()`, que remove os atalhos e o registro do MultiPak e não
  toca em nenhum contêiner.
- Como o ID não muda quando o contêiner é renomeado, devolver o nome original basta para o
  aplicativo voltar ao normal na próxima verificação.
- O contêiner dos AppImages é tratado à parte, em `appimage/container.py`: renomeado, ele recebe de
  volta (`_reclaim`) o nome padrão ou o menor livre na próxima vez que é usado; apagado, o
  Gerenciador oferece recriá-lo e reinstalar as dependências.

### 2.8 Diferenças em relação ao uso normal

| Assunto | Distrobox de verdade | MultiPak |
| --- | --- | --- |
| Listar | `distrobox list` mostra todos | só os contêineres com o rótulo de dono |
| Nome ocupado | `distrobox create` recusa | usa o próximo `C<n>-` livre |
| Atualizar | `distrobox upgrade` | igual, pelo Gerenciador |
| Remover | `distrobox rm` apaga o que for pedido | confere identidade, posse e aplicativos; mantém a pasta pessoal e a imagem base |
| Pasta pessoal | a sua, por padrão | uma própria por contêiner; o dos AppImages usa a sua |

### 2.9 Onde olhar quando algo dá errado

- `podman ps --all --filter label=io.github.multipak.transaction`: os contêineres do MultiPak.
- `podman inspect <nome>`: os rótulos e o ID.
- `~/.local/share/multipak/installations/environments/<nome>/`: o `container.json` e a pasta
  pessoal (`home`).
- `~/.local/share/multipak/installations/<id>/installation.log`: o log de cada instalação.
- `~/.local/share/icons/hicolor/<tamanho>/apps/`: os ícones copiados. O registro de cada
  instalação lista os seus em `exported_icons`.
