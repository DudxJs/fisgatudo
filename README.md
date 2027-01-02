# 🚀 FisgaTudo

[![Versão](https://img.shields.io/github/v/release/DudxJs/fisgatudo?label=vers%C3%A3o)](https://github.com/DudxJs/fisgatudo/releases)
[![CI](https://github.com/DudxJs/fisgatudo/actions/workflows/ci.yml/badge.svg)](https://github.com/DudxJs/fisgatudo/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Plataformas](https://img.shields.io/badge/Windows%20%7C%20Termux%20%7C%20Linux-suportado-success)
![yt-dlp](https://img.shields.io/badge/motor-yt--dlp-red)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)

Baixe vídeos, áudios em MP3 e playlists direto do terminal, com menus e barras de progresso.

## ✨ Recursos

- Cole o link: aparecem título, criador, duração e as opções disponíveis
- Vídeo em MP4 (melhor, 1080p, 720p, 480p) ou áudio MP3
- Playlists detectadas automaticamente, com nova tentativa para falhas
- Suporte opcional a cookies
- Interface em tela própria, sem acumular texto
- Histórico local em `~/.fisgatudo/history.json`

## 📦 Instalação

### Windows (CMD ou PowerShell)

```bat
winget install Python.Python.3.13
winget install Git.Git
winget install Gyan.FFmpeg
winget install DenoLand.Deno
```

Abra um **novo** terminal:

```bat
git clone https://github.com/DudxJs/fisgatudo.git
cd fisgatudo
.\install.bat
```

### Android (Termux)

Use o Termux do [F-Droid](https://f-droid.org/packages/com.termux/) ou do GitHub.

```sh
pkg update -y && pkg upgrade -y
pkg install -y git
git clone https://github.com/DudxJs/fisgatudo.git
cd fisgatudo
sh install.sh
```

### Linux

```sh
sudo apt install -y git python3 python3-venv ffmpeg
git clone https://github.com/DudxJs/fisgatudo.git
cd fisgatudo
sh install.sh
```

> O YouTube exige um runtime JavaScript: Deno ou Node.js 22+.

## 🎮 Como usar

```text
$ fisgatudo
🔗 Link: https://...

 Título   Meu vídeo
 Criador  Meu canal
 Duração  4:12

  1  🎬 Vídeo: melhor (1080p)
  2  🎬 Vídeo: 720p
  3  🎬 Vídeo: 480p
  4  🎵 Áudio MP3
  0  ↩ Voltar
```

Na tela inicial, `h` abre o histórico e `q` sai.

## 📁 Destino dos arquivos

| Sistema | Pasta |
|---|---|
| Windows | Downloads do usuário |
| Termux | `~/storage/downloads` |
| Linux | Pasta XDG de downloads ou `~/Downloads` |

Playlists ganham uma subpasta própria. Se o site não oferecer a resolução escolhida, é usada a mais próxima.

## 🗂️ Estrutura

```text
fisgatudo/
├── main.py
├── requirements.txt
├── install.sh
├── install.bat
├── README.md
├── LICENSE
├── .gitignore
└── .gitattributes
```

## 🔄 Atualizar

Sites mudam com frequência. Se algo parar de funcionar, rode dentro da pasta do projeto:

```sh
git pull
sh install.sh      # Windows: .\install.bat
```

> Vindo da 1.0.0 e o `git pull` falhou? Rode `git fetch && git reset --hard origin/main` (descarta mudanças locais).

## 🧹 Desinstalar

- **Termux:** `rm -rf ~/.fisgatudo $PREFIX/bin/fisgatudo`
- **Linux:** `rm -rf ~/.fisgatudo ~/.local/bin/fisgatudo`
- **Windows (CMD):** `rmdir /s /q "%LOCALAPPDATA%\FisgaTudo"`

No Termux e no Linux, isso também apaga o histórico.

## 🩺 Problemas comuns

- **`fisgatudo` não é reconhecido:** abra um novo terminal.
- **YouTube falha ou faltam qualidades:** confira `node -v` ou `deno -v` e atualize.
- **Termux sem permissão:** rode `termux-setup-storage`.

## 🍪 Bloqueio do YouTube e cookies (opcional)

Se aparecer o aviso de bloqueio, troque de rede ou espere. Como último recurso, exporte um `cookies.txt` seguindo o [guia do yt-dlp](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies) e salve em `~/.fisgatudo/cookies.txt` (Windows: `%USERPROFILE%\.fisgatudo\cookies.txt`).

> ⚠️ O arquivo dá acesso à sua conta: **nunca o compartilhe**. Use uma conta secundária, pois ela pode ser restringida. Não há garantia de desbloqueio. Para parar de usar, apague o arquivo.

## 🔀 Diagnóstico de Ordenação Multimídia

Na tela inicial, digite `o`. O serviço analisa a pasta, aponta causas prováveis com nível de confiança, mostra uma prévia e só altera com confirmação.

| Estratégia | O que faz | Onde |
|---|---|---|
| Renumerar | `01 - Nome`, `02 - Nome`… | Todos |
| Tags | Número de faixa, álbum e título (com backup) | MP3, M4A, FLAC, OGG, Opus |
| Playlist | Cria `ordem.m3u8` | Todos |
| Juntar pastas | Uma lista numerada única | Todos |
| Ordem de gravação | Recria a pasta movendo os itens na ordem | Apenas FAT/exFAT detectado |

**Limitações**
- Nenhuma correção funciona em todos os aparelhos: teste no seu.
- Na raiz da unidade, as músicas são movidas em ordem para uma pasta `Musicas`. A ordem de gravação não se aplica a pastas padrão, e o resultado depende do driver. No Android o sistema de arquivos costuma ficar oculto: use um PC.
- Não há escrita direta no disco. Pastas numeradas são regravadas na ordem dos números.
- Playlists existentes não são reescritas depois de renomear.
- Selecionar um arquivo analisa a pasta dele.
- A ordem pelo histórico segue a ordem em que os downloads terminaram; na 2.0.0, com downloads paralelos, pode diferir da playlist.
- Pastas de sistema e a pasta inicial são recusadas.
- Backups ficam em `~/.fisgatudo/ordenacao/` e ocupam espaço.
- Se a operação for interrompida, use `o` → **Desfazer a última correção**.

Testes: `python -m unittest discover -s tests`

## ⚖️ Uso responsável

Baixe apenas conteúdo próprio, livre ou autorizado, respeitando os termos de cada site. A ferramenta não contorna DRM.

## 📄 Licença

MIT
