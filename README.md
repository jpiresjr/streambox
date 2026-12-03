# Streambox

O Streambox é um aplicativo para Linux que permite assistir a canais de TV, filmes e séries a partir de uma fonte IPTV compatível com **M3U** ou **Xtream Codes**. A interface inclui player integrado, perfis, favoritos e guia de programação, quando essas informações estão disponíveis na fonte.

Este projeto foi criado como forma de estudo e experimentação, com auxílio de inteligência artificial. A ideia também foi desenvolver uma alternativa gratuita para acessar conteúdo sem precisar pagar por um aplicativo de reprodução.

O Streambox **não fornece canais, listas, filmes, séries ou acesso a provedores**. Para usá-lo, você precisa adicionar uma fonte própria. O aplicativo é gratuito, mas a disponibilidade e o eventual custo do conteúdo dependem da fonte escolhida.

## Funcionalidades

- Importação de listas por arquivo M3U, URL M3U ou dados Xtream Codes.
- Navegação por canais, filmes e séries, conforme o conteúdo disponível na lista.
- Reprodução integrada com controles e modo de tela cheia.
- Perfis, favoritos, histórico e retomada de reprodução.
- Guia de programação para fontes compatíveis.
- Armazenamento de credenciais no cofre de senhas do sistema.

Algumas informações, como capas, sinopses, episódios e programação, dependem dos dados fornecidos pela fonte.

## Capturas de tela

As imagens mostram a interface do aplicativo com dados fictícios de demonstração; nenhuma lista ou credencial real é exibida.

**Tela inicial**

![Tela inicial do Streambox com conteúdo de demonstração](docs/screenshots/inicio.png)

**TV ao vivo**

![Tela de TV do Streambox com canais de demonstração](docs/screenshots/tv.png)

## Requisitos

- Linux com ambiente gráfico. O desenvolvimento e os testes locais foram feitos no Ubuntu 24.04.
- Python 3 com suporte a ambientes virtuais (`venv`).
- VLC e a biblioteca libVLC instalados no sistema.
- GNOME Keyring ou outro serviço de cofre de senhas compatível com a biblioteca Python `keyring`, para salvar as fontes.
- Uma fonte IPTV compatível: arquivo M3U, URL M3U ou dados de conexão Xtream Codes.

O pacote Python `python-vlc` faz a comunicação com a libVLC, mas **não instala o VLC do sistema sozinho**.

## Instalação no Ubuntu

Abra o **Terminal** e siga os passos abaixo. Para outras distribuições Linux, os nomes dos pacotes e o gerenciador de pacotes podem ser diferentes.

### 1. Instale os programas necessários

```bash
sudo apt update
sudo apt install git python3 python3-venv vlc libvlc5 gnome-keyring
```

O comando pode solicitar sua senha de usuário. Durante a digitação, o terminal normalmente não mostra os caracteres.

### 2. Baixe o projeto

Clone o repositório e entre na pasta criada:

```bash
git clone https://github.com/jpiresjr/streambox.git
cd streambox
```

Se você já baixou ou extraiu o projeto, abra o terminal dentro da pasta que contém o arquivo `main.py` e continue a partir do próximo passo.

### 3. Crie e ative um ambiente virtual

O ambiente virtual mantém as bibliotecas Python do projeto separadas das demais bibliotecas do computador:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Quando o ambiente estiver ativo, geralmente aparecerá `(.venv)` no começo da linha do terminal.

### 4. Instale as bibliotecas Python

```bash
python -m pip install -r requirements.txt
```

O arquivo `requirements.txt` permite versões compatíveis das bibliotecas principais. Como alternativa, para instalar as versões principais usadas no ambiente de desenvolvimento em dezembro de 2026, execute:

```bash
python -m pip install -r requirements-tested.txt
```

As dependências indiretas continuam sendo escolhidas pelo `pip`; portanto, o segundo arquivo não representa um congelamento completo do ambiente.

### 5. Inicie o aplicativo

Ainda na pasta do projeto e com o ambiente virtual ativo, execute:

```bash
python main.py
```

Para encerrar, feche a janela. Para sair do ambiente virtual no terminal, execute:

```bash
deactivate
```

## Como abrir novamente

Nas próximas vezes, não é necessário repetir toda a instalação. Abra um terminal, entre na pasta do projeto, ative o ambiente e execute o aplicativo:

```bash
cd /caminho/para/streambox
source .venv/bin/activate
python main.py
```

Substitua `/caminho/para/streambox` pelo caminho real no seu computador.

## Primeiro uso

1. Ao abrir o aplicativo, selecione ou crie um perfil.
2. Na tela inicial ou em **Minha Conta**, escolha como adicionar sua fonte:
   - **Login Xtream / Xtream:** informe o endereço base do servidor, o usuário e a senha fornecidos pela fonte.
   - **URL M3U:** cole o endereço completo da playlist.
   - **Arquivo M3U:** selecione uma playlist armazenada no computador.
3. Aguarde o carregamento da lista. Dependendo do tamanho e da conexão, isso pode levar algum tempo.
4. Navegue pelas seções **TV**, **Filmes** ou **Séries** e selecione o conteúdo que deseja reproduzir.
5. Use **Favoritos**, os perfis e as configurações conforme sua preferência.

Para salvar uma fonte e reconectar depois, o cofre de senhas do sistema precisa estar disponível e desbloqueado. Caso contrário, a fonte pode ser carregada, mas suas credenciais não serão salvas.

## Testes

Com o ambiente virtual ativo, execute os testes automatizados dentro da pasta do projeto:

```bash
python -m unittest discover -s tests -v
```

Os testes incluem leitura de playlists, armazenamento, comunicação simulada com provedores e verificações da interface. Os testes gráficos usam o Qt em modo sem tela e simulam o player; eles são ignorados quando as dependências gráficas necessárias não estão instaladas.

Esses testes não substituem a verificação manual da interface, da reprodução com VLC e da conexão com uma fonte real.

## Dados e privacidade

Os dados locais do aplicativo ficam em `~/.local/share/streambox`. As credenciais das fontes são armazenadas no cofre de senhas do sistema. Os arquivos JSON de dados locais são gravados com substituição atômica e permissões privadas quando criados pelo aplicativo.

Prefira fontes HTTPS quando disponíveis, pois HTTP não protege os dados transmitidos. URLs de reprodução Xtream podem conter credenciais, dependendo do formato exigido pelo provedor. Não compartilhe URLs com usuário ou senha, arquivos de memória ou relatórios de falha sem verificar seu conteúdo.

O carregamento de capas rejeita endereços privados explícitos e algumas formas de redirecionamento. Porém, **a verificação de DNS é incompleta**: ela não garante que o endereço obtido para um domínio seja público nem impede que a resolução mude durante a conexão. A reprodução de streams possui regras próprias e não aplica a mesma filtragem das capas.

## Problemas comuns

- **`python: command not found`:** confirme se o ambiente virtual está ativo. Para criá-lo, use `python3 -m venv .venv`; depois ative-o com `source .venv/bin/activate`.
- **Erro ao carregar a libVLC:** confirme se os pacotes VLC e libVLC estão instalados no sistema e execute o aplicativo novamente.
- **Fonte não fica salva:** verifique se o GNOME Keyring ou outro cofre de senhas compatível está instalado e desbloqueado na sessão gráfica.
- **Lista não carrega ou conteúdo não reproduz:** confira os dados da fonte, a conexão com a internet e se o conteúdo está disponível no provedor.
- **Demora ao fechar durante uma consulta:** o aplicativo solicita o cancelamento das próximas consultas e aguarda a requisição atual terminar ou atingir seu tempo limite.

## Organização do projeto

```text
main.py                 Entrada do aplicativo
interface/              Janela, telas e controles
widgets.py              Componentes gráficos reutilizáveis
playlist.py             Modelo de conteúdo e leitura M3U
provider.py             Comunicação com provedores IPTV
workers.py              Tarefas executadas em segundo plano
storage.py              Leitura e gravação dos dados locais
program_data.py         Informações de títulos e programação
tests/                  Testes automatizados
requirements.txt        Dependências Python com versões compatíveis
requirements-tested.txt Versões principais usadas no desenvolvimento
```

Este é um projeto de estudo e continua em evolução.

## Licença

Distribuído sob a licença MIT. Consulte o arquivo [LICENSE](LICENSE) para os termos completos.
