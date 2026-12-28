#!/usr/bin/env python3
"""FisgaTudo - downloader de vídeos, áudios e playlists (Windows, Termux e Linux)."""

import json
import os
import platform
import shutil
import subprocess
from datetime import datetime

try:
    import yt_dlp
    from rich.console import Console
    from rich.markup import escape
    from rich.panel import Panel
    from rich.progress import (BarColumn, DownloadColumn, Progress, SpinnerColumn,
                               TextColumn, TimeRemainingColumn, TransferSpeedColumn)
    from rich.prompt import Confirm, Prompt
    from rich.table import Table
    from rich.text import Text
except ImportError as exc:
    raise SystemExit(f"Dependência ausente ({exc.name}). Execute o instalador novamente.")

VERSION = "1.0.0"
DATA_DIR = os.path.join(os.path.expanduser("~"), ".fisgatudo")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
QUALITIES = {"1": None, "2": 1080, "3": 720, "4": 480}  # None = melhor disponível

BANNER = r"""
 _____ ___ ____   ____    _
|  ___|_ _/ ___| / ___|  / \
| |_   | |\___ \| |  _  / _ \
|  _|  | | ___) | |_| |/ ___ \
|_|   |___|____/ \____/_/   \_\
 _____ _   _ ____   ___
|_   _| | | |  _ \ / _ \
  | | | | | | | | | | | |
  | | | |_| | |_| | |_| |
  |_|  \___/|____/ \___/
""".strip("\n").strip("\n")

console = Console()


# ---------------------------------------------------------------- Sistema
def detect_system() -> str:
    """Retorna 'termux', 'windows' ou 'linux' (inclui macOS)."""
    if "TERMUX_VERSION" in os.environ or "com.termux" in os.environ.get("PREFIX", ""):
        return "termux"
    return "windows" if platform.system() == "Windows" else "linux"


SYSTEM = detect_system()


def command_output(args: list) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              errors="ignore", timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def windows_downloads() -> str:
    """Lê a pasta Downloads real no registro (ela pode ter sido movida)."""
    output = command_output([
        "reg", "query",
        r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
        "/v", "{374DE290-123F-4565-9164-39C4925E467B}",
    ])
    for line in output.splitlines():
        for kind in ("REG_EXPAND_SZ", "REG_SZ"):
            if kind in line:
                return os.path.expandvars(line.split(kind, 1)[1].strip())
    return ""


def download_dir() -> str:
    """Pasta de destino, ou '' se não houver uma disponível."""
    fallback = os.path.join(os.path.expanduser("~"), "Downloads")
    if SYSTEM == "termux":
        path = os.path.expanduser("~/storage/downloads")
        if not os.path.isdir(path) or not os.access(path, os.W_OK):
            return setup_termux_storage(path)
        return path
    if SYSTEM == "windows":
        path = windows_downloads()
    else:
        path = command_output(["xdg-user-dir", "DOWNLOAD"]) if shutil.which("xdg-user-dir") else ""
    if not path or not os.path.isdir(path) or path == os.path.expanduser("~"):
        path = fallback
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        show_error("Não foi possível criar a pasta de Downloads.")
        return ""
    return path


def setup_termux_storage(path: str) -> str:
    console.print(Panel("O Termux ainda não tem acesso ao armazenamento do Android.",
                        title="Permissão necessária", border_style="yellow"))
    if Confirm.ask("Executar [bold]termux-setup-storage[/] agora?", default=True):
        try:
            subprocess.run(["termux-setup-storage"], check=False)
        except OSError:
            pass
        Prompt.ask("Toque em [bold]Permitir[/] no Android e pressione Enter", default="")
    if os.path.isdir(path) and os.access(path, os.W_OK):
        return path
    show_error("Sem acesso a ~/storage/downloads.\nRode 'termux-setup-storage' e tente novamente.")
    return ""


def has_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def js_runtimes() -> dict:
    """Runtimes JavaScript instalados (o YouTube exige um deles)."""
    found = {"deno": "deno", "node": "node", "quickjs": "qjs"}
    return {name: {} for name, binary in found.items() if shutil.which(binary)}


def check_dependencies() -> None:
    if not has_ffmpeg():
        how = {
            "windows": "winget install Gyan.FFmpeg\n(depois feche e reabra o terminal)",
            "termux": "pkg install ffmpeg",
            "linux": "sudo apt install ffmpeg   (ou o gerenciador da sua distro)",
        }[SYSTEM]
        console.print(Panel(
            f"Sem ele não há MP3 e o vídeo pode ficar limitado em qualidade.\n\n[bold cyan]{how}[/]",
            title="⚠ FFmpeg não encontrado", border_style="yellow"))
    if not js_runtimes():
        how = {"windows": "winget install DenoLand.Deno", "termux": "pkg install nodejs",
               "linux": "instale o Deno ou o Node.js 22+"}[SYSTEM]
        console.print(Panel(
            f"Downloads do YouTube podem falhar.\n\n[bold cyan]{how}[/]",
            title="⚠ Runtime JavaScript não encontrado", border_style="yellow"))


# ---------------------------------------------------------------- Histórico
def load_history() -> list:
    try:
        with open(HISTORY_FILE, encoding="utf-8") as file:
            data = json.load(file)
        return [item for item in data if isinstance(item, dict)] if isinstance(data, list) else []
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        # Preserva o arquivo corrompido antes que seja sobrescrito
        try:
            os.replace(HISTORY_FILE, HISTORY_FILE + ".bak")
        except OSError:
            pass
        return []


def add_history(path: str, url: str, kind: str, quality: str) -> None:
    history = load_history()
    history.append({
        "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "titulo": os.path.splitext(os.path.basename(path))[0],
        "tipo": kind, "qualidade": quality, "url": url, "arquivo": path,
    })
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        temp = HISTORY_FILE + ".tmp"
        with open(temp, "w", encoding="utf-8") as file:
            json.dump(history[-500:], file, ensure_ascii=False, indent=2)
        os.replace(temp, HISTORY_FILE)  # gravação atômica
    except OSError:
        console.print("[yellow]Não foi possível salvar o histórico.[/]")


def show_history() -> None:
    history = load_history()
    if not history:
        console.print(Panel("Nenhum download registrado ainda.", border_style="cyan"))
        return
    table = Table(title="Últimos 20 downloads", border_style="cyan", expand=True)
    for column in ("Data", "Título", "Tipo", "Qualidade"):
        table.add_column(column, overflow="fold", ratio=3 if column == "Título" else 1)
    for item in reversed(history[-20:]):
        table.add_row(*(escape(str(item.get(k, "-"))) for k in ("data", "titulo", "tipo", "qualidade")))
    console.print(table)
    console.print(f"Arquivo completo: {HISTORY_FILE}", style="dim", markup=False)


# ---------------------------------------------------------------- Erros
def friendly_error(message: str) -> str:
    """Traduz mensagens técnicas em orientações curtas."""
    text = message.lower()
    rules = [
        (("private video", "is private", "members-only", "sign in", "login required"),
         "Conteúdo privado ou que exige login."),
        (("unsupported url", "not a valid url"), "Link inválido ou site não suportado."),
        (("getaddrinfo", "name resolution", "failed to resolve", "timed out",
          "network is unreachable", "connection", "incomplete"),
         "Falha de conexão. Verifique a internet e repita: o download será retomado."),
        (("video unavailable", "404", "has been removed", "not available"),
         "Conteúdo indisponível, removido ou bloqueado na sua região."),
        (("429", "403"), "O site recusou o acesso. Aguarde um pouco e atualize o FisgaTudo."),
        (("no space left",), "Sem espaço em disco."),
        (("permission denied",), "Sem permissão para gravar na pasta de destino."),
        (("ffmpeg", "ffprobe", "postprocessing"), "Falha no FFmpeg. Verifique a instalação."),
    ]
    for keys, friendly in rules:
        if any(key in text for key in keys):
            return friendly
    return "Não foi possível baixar. Detalhe: " + message.replace("ERROR:", "").strip()[:200]


def show_error(message: str) -> None:
    console.print(Panel(Text(message), title="Erro", style="red", border_style="red"))


class QuietLogger:
    """Silencia o yt-dlp e guarda os erros para exibição amigável."""

    def __init__(self):
        self.errors = []

    def debug(self, message): pass
    def info(self, message): pass
    def warning(self, message): pass

    def error(self, message):
        self.errors.append(message)


# ---------------------------------------------------------------- Download
def build_options(folder: str, audio: bool, height, playlist: bool) -> dict:
    name = "%(title).120B [%(id)s]"
    if not audio:
        name += f" [{height}p]" if height else " [best]"
    name += ".%(ext)s"
    if playlist:
        name = os.path.join("%(playlist_title|Playlist).80B", "%(playlist_index|0)03d - " + name)

    options = {
        "paths": {"home": folder},
        "outtmpl": name,
        "noplaylist": not playlist,
        "ignoreerrors": playlist,  # um item quebrado não interrompe a playlist
        "windowsfilenames": SYSTEM != "linux",
        "retries": 10,
        "fragment_retries": 10,
        "socket_timeout": 20,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
    }
    if js_runtimes():
        options["js_runtimes"] = js_runtimes()

    if audio:
        options["format"] = "bestaudio/best"
        options["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
            {"key": "FFmpegMetadata"},
        ]
    else:
        options["format"] = "bv*+ba/b" if has_ffmpeg() else "b"
        options["format_sort"] = [f"res:{height}" if height else "res", "ext:mp4:m4a"]
        options["merge_output_format"] = "mp4/mkv"
    return options


def download(url: str, folder: str, audio: bool, height, playlist: bool) -> None:
    logger = QuietLogger()
    saved, tasks = [], {}
    kind = "Áudio" if audio else "Vídeo"
    quality = "MP3" if audio else (f"{height}p" if height else "Melhor")

    progress = Progress(
        SpinnerColumn(), TextColumn("{task.description}"), BarColumn(bar_width=None),
        DownloadColumn(), TransferSpeedColumn(), TimeRemainingColumn(),
        console=console, expand=True)

    def on_progress(data):
        info = data.get("info_dict", {})
        key = data.get("filename", "")
        width = 15 if console.width < 80 else 40
        title = escape(str(info.get("title", "arquivo"))[:width])
        if key not in tasks:
            tasks[key] = progress.add_task(title, total=None)
        done = data.get("downloaded_bytes") or data.get("total_bytes") or 0
        total = data.get("total_bytes") or data.get("total_bytes_estimate")
        if data["status"] == "finished":
            total = done = total or done
        progress.update(tasks[key], completed=done, total=total)

    def on_postprocess(data):
        if data["status"] == "started" and tasks:
            progress.update(list(tasks.values())[-1], description="[magenta]Processando…[/]")

    def on_saved(path):
        saved.append(path)
        add_history(path, url, kind, quality)
        if SYSTEM == "termux" and shutil.which("termux-media-scan"):
            command_output(["termux-media-scan", path])  # aparece na galeria

    options = build_options(folder, audio, height, playlist)
    options.update(logger=logger, progress_hooks=[on_progress],
                   postprocessor_hooks=[on_postprocess], post_hooks=[on_saved])
    try:
        with console.status("[cyan]Analisando o link…"):
            with yt_dlp.YoutubeDL({**options, "extract_flat": "in_playlist"}) as ydl:
                info = ydl.extract_info(url, download=False)
        if not info:
            show_error(friendly_error(logger.errors[-1] if logger.errors else "link sem conteúdo"))
            return
        is_playlist = info.get("_type") == "playlist"
        if is_playlist != playlist:
            show_error("Este link é de uma playlist. Use a opção 3." if is_playlist
                       else "Este link não é uma playlist. Use a opção 1 ou 2.")
            return
        with progress, yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([url])
    except KeyboardInterrupt:
        console.print("\n[yellow]Download cancelado.[/]")
        return
    except Exception as exc:  # fronteira da interface: nunca exibir traceback
        show_error(friendly_error(str(exc)))
        return

    if saved:
        console.print(Panel(Text(f"{len(saved)} arquivo(s) salvo(s) em:\n{folder}"),
                            title="✔ Concluído", border_style="green"))
    if logger.errors:
        show_error(f"{len(logger.errors)} falha(s). " + friendly_error(logger.errors[-1]))
    elif not saved:
        show_error("Nenhum arquivo foi baixado.")


# ---------------------------------------------------------------- Interface
def show_header() -> None:
    console.print(Text(BANNER, style="bold cyan"))
    console.print(f"[dim]v{VERSION} • {SYSTEM} • baixe, converta, organize[/]\n")


def show_menu() -> None:
    table = Table(show_header=False, border_style="magenta", title="Menu principal")
    table.add_column(style="bold cyan", justify="right")
    table.add_column()
    for key, label in (("1", "🎬 Baixar vídeo"), ("2", "🎵 Baixar apenas áudio (MP3)"),
                       ("3", "📚 Baixar playlist completa"), ("4", "🕘 Histórico"),
                       ("5", "🚪 Sair")):
        table.add_row(key, label)
    console.print(table)


def ask_quality():
    console.print("\n[bold]Qualidade:[/] 1) Melhor  2) 1080p  3) 720p  4) 480p")
    return QUALITIES[Prompt.ask("Escolha", choices=list(QUALITIES), default="1")]


def handle_download(option: str) -> None:
    playlist = option == "3"
    audio = option == "2"
    if playlist:
        audio = Prompt.ask("Baixar como", choices=["video", "audio"], default="video") == "audio"
    if audio and not has_ffmpeg():
        show_error("A conversão para MP3 exige o FFmpeg (veja as instruções acima).")
        return
    url = Prompt.ask("\n[bold green]Cole o link[/] (Enter para voltar)", default="").strip()
    if not url:
        return
    if not url.lower().startswith(("http://", "https://")) or " " in url:
        show_error("Link inválido. Ele deve começar com http:// ou https://")
        return
    height = None if audio else ask_quality()
    folder = download_dir()
    if folder:
        download(url, folder, audio, height, playlist)


def main() -> None:
    try:
        show_header()
        check_dependencies()
        while True:
            show_menu()
            option = Prompt.ask("Opção", choices=["1", "2", "3", "4", "5"])
            if option == "5":
                break
            if option == "4":
                show_history()
            else:
                handle_download(option)
            console.print()
    except (KeyboardInterrupt, EOFError):
        console.print()
    except Exception as exc:
        show_error(f"Erro inesperado: {exc}")
        raise SystemExit(1)
    console.print("[cyan]Até logo! 👋[/]")


if __name__ == "__main__":
    main()
