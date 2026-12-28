# 🚀 FisgaTudo

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Plataformas](https://img.shields.io/badge/Windows%20%7C%20Termux%20%7C%20Linux-suportado-success)
![yt-dlp](https://img.shields.io/badge/motor-yt--dlp-red)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)

Baixe vídeos, áudios em MP3 e playlists direto do terminal, com menus e barras de progresso.

## ✨ Recursos

- Vídeo na melhor qualidade, 1080p, 720p ou 480p
- Áudio convertido para MP3 (VBR de alta qualidade)
- Playlists completas; um item com falha não interrompe o restante
- Histórico local em `~/.fisgatudo/history.json`
- Erros explicados em português, sem traceback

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

## 🎮 Demonstração

```text
$ fisgatudo
     Menu principal
┌───┬──────────────────────────────┐
│ 1 │ 🎬 Baixar vídeo              │
│ 2 │ 🎵 Baixar apenas áudio (MP3) │
│ 3 │ 📚 Baixar playlist completa  │
│ 4 │ 🕘 Histórico                 │
│ 5 │ 🚪 Sair                      │
└───┴──────────────────────────────┘
Opção [1/2/3/4/5]: 1

Cole o link (Enter para voltar): https://...
Qualidade: 1) Melhor  2) 1080p  3) 720p  4) 480p
Escolha [1/2/3/4] (1): 3
⠹ Meu vídeo ━━━━━━━━━━╸━━━━ 31.2/48.0 MB 5.1 MB/s 0:00:03
```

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

## 🧹 Desinstalar

- **Termux:** `rm -rf ~/.fisgatudo $PREFIX/bin/fisgatudo`
- **Linux:** `rm -rf ~/.fisgatudo ~/.local/bin/fisgatudo`
- **Windows (CMD):** `rmdir /s /q "%LOCALAPPDATA%\FisgaTudo"`

No Termux e no Linux, isso também apaga o histórico.

## 🩺 Problemas comuns

- **`fisgatudo` não é reconhecido:** abra um novo terminal.
- **YouTube falha ou faltam qualidades:** confira `node -v` ou `deno -v` e atualize.
- **Termux sem permissão:** rode `termux-setup-storage`.

## ⚖️ Uso responsável

Baixe apenas conteúdo próprio, livre ou autorizado, respeitando os termos de cada site. A ferramenta não contorna DRM.

## 📄 Licença

MIT
