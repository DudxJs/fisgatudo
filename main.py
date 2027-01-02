#!/usr/bin/env python3
"""FisgaTudo - downloader de vídeos, áudios e playlists (Windows, Termux e Linux)."""

import hashlib
import json
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime

try:
    import yt_dlp
    from yt_dlp.utils import sanitize_filename
    from rich.console import Console
    from rich.markup import escape
    from rich.panel import Panel
    from rich.progress import (BarColumn, DownloadColumn, Progress, SpinnerColumn, TaskProgressColumn,
                               TextColumn, TimeRemainingColumn, TransferSpeedColumn)
    from rich.prompt import Confirm, Prompt, PromptBase
    from rich.table import Table
    from rich.text import Text
except ImportError as exc:
    raise SystemExit(f"Dependência ausente ({exc.name}). Execute o instalador novamente.")

from ordenacao.sistema import sym

VERSION = "2.1.1"
DATA_DIR = os.path.join(os.path.expanduser("~"), ".fisgatudo")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
COOKIES_FILE = os.path.join(DATA_DIR, "cookies.txt")  # opcional, nunca compartilhe
PAUSE = (5, 10)  # intervalo (s) sorteado entre itens de playlist, para reduzir o risco de bloqueio
AUDIO_EXTS = {"mp3", "m4a", "aac", "opus", "ogg", "wav", "flac"}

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


def flush_keys() -> None:
    """Descarta o que foi digitado enquanto o programa carregava."""
    try:
        if not sys.stdin.isatty():
            return
        if SYSTEM == "windows":
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        else:
            import termios
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except Exception:  # sem terminal compatível: segue sem descartar
        pass


_read_answer = PromptBase.get_input.__func__


def _read_fresh_answer(cls, *args, **kwargs):
    flush_keys()  # vale para todas as perguntas, inclusive as do diagnóstico
    return _read_answer(cls, *args, **kwargs)


PromptBase.get_input = classmethod(_read_fresh_answer)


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
            title="! FFmpeg não encontrado", border_style="yellow"))
    if not js_runtimes():
        how = {"windows": "winget install DenoLand.Deno", "termux": "pkg install nodejs",
               "linux": "instale o Deno ou o Node.js 22+"}[SYSTEM]
        console.print(Panel(
            f"Downloads do YouTube podem falhar.\n\n[bold cyan]{how}[/]",
            title="! Runtime JavaScript não encontrado", border_style="yellow"))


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


def add_history(path: str, url: str, kind: str, quality: str, key: str) -> None:
    history = load_history()
    history.append({
        "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "titulo": os.path.splitext(os.path.basename(path))[0],
        "tipo": kind, "qualidade": quality, "url": url, "arquivo": path, "chave": key,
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
    if "not a bot" in text:
        advice = ("O YouTube bloqueou temporariamente esta conexão (verificação anti-robô).\n"
                  "O vídeo não é necessariamente privado. Troque de rede ou tente mais tarde.")
        if os.path.isfile(COOKIES_FILE):
            return advice + "\nSeu cookies.txt pode ter expirado."
        return advice + "\nOpcional: usar cookies (veja o README)."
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


# ---------------------------------------------------------------- Análise do link
def base_options(logger: QuietLogger) -> dict:
    options = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": logger,
               "sleep_interval_requests": 1, "retries": 10, "fragment_retries": 10, "socket_timeout": 20}
    if js_runtimes():
        options["js_runtimes"] = js_runtimes()
    if os.path.isfile(COOKIES_FILE):
        options["cookiefile"] = COOKIES_FILE
    return options


def analyze(url: str, single: bool) -> dict:
    """Busca os dados do link sem baixar nada. Levanta exceção se falhar."""
    logger = QuietLogger()
    options = {**base_options(logger), "extract_flat": "in_playlist",
               "noplaylist": single, "format": "bv*+ba/b/ba"}
    with keys_muted(), console.status("[cyan]Fisgando informações…", spinner="line"):
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    if not info:
        raise ValueError(logger.errors[-1] if logger.errors else "link sem conteúdo")
    return info


def video_formats(info: dict) -> list:
    found = []
    for item in info.get("formats") or [info]:
        codec, ext = item.get("vcodec"), item.get("ext")
        if codec == "none" or ext == "mhtml":
            continue
        if codec or item.get("height") or (ext and ext not in AUDIO_EXTS):
            found.append(item)
    return found


def resolutions(info: dict) -> set:
    """Menor lado de cada formato (assim vídeos verticais contam certo)."""
    return {min(f["height"], f.get("width") or f["height"])
            for f in video_formats(info) if f.get("height")}


def creator(info: dict) -> str:
    for key in ("channel", "uploader", "artist", "creator", "uploader_id"):
        if info.get(key):
            return str(info[key])
    return "Não informado"


def duration(seconds) -> str:
    if not seconds:
        return "Não informada"
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


# ---------------------------------------------------------------- Download
def build_options(logger, folder: str, audio: bool, height, playlist=None, number=0) -> dict:
    name = "%(title).120B.%(ext)s"
    if playlist:
        name = f"{number:03d} - {name}"

    options = {**base_options(logger), "paths": {"home": folder}, "outtmpl": name,
               "noplaylist": True, "windowsfilenames": SYSTEM != "linux",
               "concurrent_fragment_downloads": 4}
    if audio:
        options["format"] = "bestaudio/best"
        options["final_ext"] = "mp3"  # não baixa de novo o que já existe
        options["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"},
            {"key": "FFmpegMetadata"},
        ]
    else:
        options["format"] = "bv*+ba/b" if has_ffmpeg() else "b"
        # na mesma resolução, prefere H.264 + AAC, que toca em qualquer aparelho
        options["format_sort"] = [f"res:{height}" if height else "res", "vcodec:h264", "acodec:aac"]
        if has_ffmpeg():
            options["merge_output_format"] = "mp4"
            options["final_ext"] = "mp4"
            options["postprocessors"] = [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}]
    return options


def move_unique(source: str, folder: str) -> str:
    """Move sem sobrescrever: 'Nome.mp4', 'Nome (2).mp4'…"""
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(os.path.basename(source))
    target, count = os.path.join(folder, stem + ext), 2
    while os.path.exists(target):
        target, count = os.path.join(folder, f"{stem} ({count}){ext}"), count + 1
    shutil.move(source, target)
    return target


def download(items: list, folder: str, audio: bool, height, playlist_title=None) -> None:
    """Baixa os itens (número, url, dados) e repete, um a um, os que falharem."""
    kind = "Áudio" if audio else "Vídeo"
    quality = "MP3" if audio else (f"{height}p" if height else "Melhor")
    total, saved, skipped, blocked = len(items), [], [], False
    target = folder
    if playlist_title:
        target = os.path.join(folder, sanitize_filename(playlist_title)[:60] or "Playlist")
    staging = os.path.join(folder, ".fisgatudo-tmp")
    done_before = {item.get("chave"): item.get("arquivo") for item in load_history()}

    columns = [SpinnerColumn("line"), TextColumn("{task.description}"),
               BarColumn(bar_width=None), TaskProgressColumn()]
    if console.width >= 80 and not playlist_title:
        columns += [DownloadColumn(), TransferSpeedColumn(), TimeRemainingColumn()]
    progress = Progress(*columns, console=console, expand=True)
    overall = progress.add_task("Playlist", total=total) if playlist_title else None
    task = progress.add_task("Preparando", total=None)
    current = {"name": ""}

    def run(item) -> str:
        """Baixa um item; devolve '' ou a mensagem de erro."""
        number, url, entry = item
        key = f"{(entry or {}).get('id')}|{url}|{quality}|{playlist_title}"
        if os.path.isfile(done_before.get(key) or ""):
            skipped.append(key)
            return ""
        work = os.path.join(staging, hashlib.md5(key.encode()).hexdigest()[:12])

        title = str((entry or {}).get("title") or (f"Item {number}" if playlist_title else ""))
        width = max(12, console.width // 3)
        current["name"] = escape(title if len(title) <= width else title[:width - 1] + "…")
        if playlist_title:
            progress.update(overall, description=f"Música {number}/{total}" if audio
                            else f"Vídeo {number}/{total}")
        progress.reset(task, total=None, description=current["name"] or "Preparando")

        def on_progress(data):
            size = data.get("total_bytes") or data.get("total_bytes_estimate")
            progress.update(task, completed=data.get("downloaded_bytes") or size or 0,
                            total=size, description=current["name"] or "Baixando")

        def on_postprocess(data):
            if data["status"] == "started":
                converting = "Convertendo" if audio else "Processando"
                progress.update(task, description=f"{converting}: {current['name']}")

        def on_saved(path):
            final = move_unique(path, target)
            saved.append(final)
            add_history(final, url, kind, quality, key)
            if SYSTEM == "termux" and shutil.which("termux-media-scan"):
                command_output(["termux-media-scan", final])

        options = build_options(QuietLogger(), work, audio, height, playlist_title, number)
        options.update(progress_hooks=[on_progress], postprocessor_hooks=[on_postprocess],
                       post_hooks=[on_saved])
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                if entry:
                    ydl.process_ie_result(dict(entry), download=True)
                else:
                    ydl.extract_info(url, download=True)
            shutil.rmtree(work, ignore_errors=True)
            return ""
        except Exception as exc:
            return str(exc)

    failed = []
    try:
        with keys_muted(), progress:
            for position, item in enumerate(items):
                known = len(skipped)
                error = run(item)
                if error:
                    failed.append((item, error))
                if playlist_title:
                    progress.advance(overall)
                if "not a bot" in error.lower():
                    blocked = True  # insistir só piora: para aqui
                    break
                if position + 1 < total and len(skipped) == known:
                    progress.reset(task, total=None, description="Pausa de segurança")
                    time.sleep(random.uniform(*PAUSE))
            if failed and not blocked:  # recusas 403 costumam ser temporárias
                progress.update(task, description="Repetindo falhas")
                time.sleep(8)
                pending, failed = failed, []
                for item, _ in pending:
                    error = run(item)
                    if error:
                        failed.append((item, error))
                    if "not a bot" in error.lower():
                        break
    except KeyboardInterrupt:
        console.print("[yellow]Download cancelado.[/]")
    try:
        os.rmdir(staging)  # só remove se estiver vazia
    except OSError:
        pass

    if saved or skipped:
        where = target.replace(os.path.expanduser("~/storage/downloads"), "Downloads")
        text = f"{len(saved)} de {total} salvo(s) em:\n{where}"
        if skipped:
            text += f"\n{len(skipped)} já baixado(s) antes."
        console.print(Panel(Text(text), title="Concluído", border_style="green"))
    if failed:
        lines = [f"{item[0]}. {(item[2] or {}).get('title') or 'item'}" for item, _ in failed]
        show_error(f"{len(failed)} falha(s):\n" + "\n".join(lines[:10]) + "\n\n"
                   + friendly_error(failed[-1][1]))
    if blocked:
        console.print("[yellow]Parei para não insistir. Repita mais tarde: o que já baixou será pulado.[/]")


# ---------------------------------------------------------------- Telas
@contextmanager
def keys_muted():
    """Ignora teclas e gestos de rolagem durante o download (evita ^[[B e linhas repetidas)."""
    try:
        import termios  # não existe no Windows
        handle = sys.stdin.fileno()
        saved = termios.tcgetattr(handle)
        muted = termios.tcgetattr(handle)
        muted[3] &= ~(termios.ECHO | termios.ICANON)
        termios.tcsetattr(handle, termios.TCSANOW, muted)
    except Exception:
        yield
        return
    try:
        yield
    finally:
        termios.tcsetattr(handle, termios.TCSAFLUSH, saved)  # descarta o que foi digitado


def clear_screen() -> None:
    if not console.is_terminal:
        return
    if SYSTEM == "windows":
        # o console clássico não apaga com o clear do Rich e deixa restos da tela anterior
        subprocess.run("cls", shell=True, check=False)
    else:
        console.clear()
        console.file.write("\033[3J")  # limpa também o que ficou acima
        console.file.flush()


def screen() -> None:
    clear_screen()
    if console.height >= 28 and console.width >= 36:
        console.print(Text(BANNER, style="bold cyan"))
        console.print(f"[dim]v{VERSION} • {SYSTEM}[/]")
    else:
        console.print(Panel(f"[bold cyan]» FisgaTudo[/] [dim]v{VERSION}[/]", border_style="cyan"))


def pause() -> None:
    Prompt.ask("\n[dim]Enter para voltar ao início[/]", default="", show_default=False)


def info_card(rows: list) -> None:
    table = Table.grid(padding=(0, 2))
    table.add_column(style="bold cyan")
    table.add_column(overflow="fold")
    for label, value in rows:
        table.add_row(label, Text(str(value)))
    console.print(Panel(table, border_style="magenta"))


def choose(video: bool, sizes: set):
    """Devolve (audio, altura) ou None para voltar."""
    options = []
    if video:
        best = max(sizes, default=0)
        options.append((f"Vídeo: melhor{f' ({best}p)' if best else ''}", False, None))
        options += [(f"Vídeo: {h}p", False, h) for h in (1080, 720, 480) if h < best]
    else:
        console.print("[yellow]Sem vídeo neste link: disponível apenas em MP3.[/]")
    if has_ffmpeg():
        options.append(("Áudio MP3", True, None))
    else:
        console.print("[yellow]MP3 indisponível: instale o FFmpeg.[/]")
    for number, option in enumerate(options, 1):
        console.print(f"  [bold cyan]{number}[/]  {option[0]}")
    console.print("  [bold cyan]0[/]  Voltar")
    answer = int(Prompt.ask("Escolha", choices=[str(n) for n in range(len(options) + 1)],
                            default="1" if options else "0"))
    return options[answer - 1][1:] if answer else None


def handle_link(url: str) -> None:
    screen()
    single = True
    if "list=" in url and ("v=" in url or "youtu.be/" in url):
        console.print("Este link tem um vídeo [bold]e[/] uma playlist.")
        single = Prompt.ask("1) Só este  2) Playlist", choices=["1", "2"], default="1") == "1"
    try:
        info = analyze(url, single)
        entries, title = None, str(info.get("title") or "Sem título")
        if info.get("_type") == "playlist":
            entries = [e for e in info.get("entries") or [] if e]
            if not entries:
                raise ValueError("video unavailable")
            first = entries[0]
            if not first.get("formats"):
                try:
                    first = analyze(first.get("url") or first.get("webpage_url"), True)
                except Exception:
                    first = {"vcodec": "desconhecido"}
        else:
            first = info
    except Exception as exc:
        show_error(friendly_error(str(exc)))
        return pause()

    screen()
    rows = [("Título", title), ("Criador", creator(info))]
    if entries:
        seconds = sum(e.get("duration") or 0 for e in entries)
        rows += [("Playlist", f"{len(entries)} itens"), ("Duração", duration(seconds))]
    else:
        rows.append(("Duração", duration(info.get("duration"))))
    rows.append(("Site", info.get("extractor_key") or "Não informado"))
    info_card(rows)

    choice = choose(bool(video_formats(first)), resolutions(first))
    if not choice:
        return
    folder = download_dir()
    if folder:
        audio, height = choice
        screen()
        info_card(rows[:2])
        if entries:
            items = [(n, e.get("webpage_url") or e.get("url") or url, e)
                     for n, e in enumerate(entries, 1)]
            download(items, folder, audio, height, title)
        else:
            download([(1, url, None)], folder, audio, height)
    pause()


def home() -> str:
    screen()
    check_dependencies()
    console.print(Panel("Cole um link de vídeo, música ou playlist.\n\n"
                        "[bold cyan]o[/] Diagnóstico de Ordenação Multimídia\n"
                        "[bold cyan]h[/] histórico    [bold cyan]q[/] sair"
                        + ("\n[dim]cookies.txt em uso[/]" if os.path.isfile(COOKIES_FILE) else ""),
                        border_style="magenta"))
    return Prompt.ask("» [bold green]Link[/]", default="", show_default=False).strip()


def sort_service() -> None:
    screen()
    try:
        from ordenacao.interface import run
        music = os.path.expanduser("~/storage/downloads" if SYSTEM == "termux" else "~/Downloads")
        run(console, DATA_DIR, HISTORY_FILE, music if os.path.isdir(music) else "")
    except Exception as exc:
        show_error(f"Não foi possível concluir: {exc}")
    pause()


def main() -> None:
    try:
        while True:
            text = home()
            if text.lower() == "q":
                break
            if text.lower() == "o":
                try:
                    sort_service()
                except KeyboardInterrupt:
                    pass
                continue
            if text.lower() == "h":
                screen()
                show_history()
                pause()
                continue
            if not text:
                continue
            found = re.search(r"https?://\S+", text)  # aceita "texto + link"
            try:
                if found:
                    handle_link(found.group())
                else:
                    show_error("Cole um link que comece com http:// ou https://")
                    pause()
            except KeyboardInterrupt:
                continue
    except (KeyboardInterrupt, EOFError):
        pass
    except Exception as exc:
        show_error(f"Erro inesperado: {exc}")
        raise SystemExit(1)
    console.print("[cyan]Até logo![/]")


if __name__ == "__main__":
    main()
