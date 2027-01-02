"""Análise de arquivos: nomes, numeração e estrutura de pastas."""
import os
import re
import unicodedata
from dataclasses import dataclass, field

from .metadados import read_tags

AUDIO = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wav", ".wma"}
PREFIX = re.compile(r"^\s*(\d{1,5})(?:\s*[-_.)]\s*|\s+)")


def plain(text: str) -> str:
    """Sem acentos e sem diferença de maiúsculas."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def natural_key(text: str):
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.split(r"(\d+)", plain(text)) if p]


def alpha_key(text: str):
    """Como um aparelho simples compara nomes: caractere por caractere."""
    return text.upper()


def split_prefix(name: str):
    match = PREFIX.match(name)
    return (int(match[1]), len(match[1]), name[match.end():]) if match else (None, 0, name)


@dataclass
class Track:
    path: str
    name: str
    number: int = None
    width: int = 0
    title: str = ""
    mtime: float = 0
    tags: dict = field(default_factory=dict)


@dataclass
class Folder:
    path: str
    entries: list   # tudo que há na pasta, na ordem devolvida pelo sistema
    tracks: list    # só os áudios, na mesma ordem


def scan(root: str, limit: int = 5000) -> list:
    """Percorre a árvore sem seguir links. Devolve as pastas que têm áudio."""
    folders, pending, total = [], [os.path.abspath(root)], 0
    while pending:
        path = pending.pop(0)
        try:
            with os.scandir(path) as found:
                entries = list(found)
        except PermissionError:
            if not folders and total == 0 and path == os.path.abspath(root):
                raise
            continue
        tracks = []
        for entry in entries:
            if entry.is_symlink():
                continue
            if entry.is_dir():
                if not entry.name.startswith(".") and entry.name not in ("System Volume Information", "$RECYCLE.BIN"):
                    pending.append(entry.path)
            elif os.path.splitext(entry.name)[1].lower() in AUDIO and not entry.name.startswith("."):
                number, width, rest = split_prefix(entry.name)
                tracks.append(Track(entry.path, entry.name, number, width, os.path.splitext(rest)[0],
                                    entry.stat().st_mtime, read_tags(entry.path)))
        total += len(tracks)
        if total > limit:
            raise ValueError(f"Mais de {limit} áudios. Escolha uma pasta menor.")
        if tracks:
            folders.append(Folder(path, [e.name for e in entries], tracks))
    return folders


SKIP = ("System Volume Information", "$RECYCLE.BIN")


def listing(path):
    """(todos os nomes na ordem de leitura, subpastas visíveis na mesma ordem)."""
    with os.scandir(path) as found:
        entries = list(found)
    dirs = [e.name for e in entries if e.is_dir(follow_symlinks=False)
            and not e.name.startswith(".") and e.name not in SKIP]
    return [e.name for e in entries], dirs


def folder_order(dirs):
    """Pastas numeradas seguem os números; sem número, mantém a ordem atual."""
    if any(split_prefix(name)[0] is not None for name in dirs):
        return sorted(dirs, key=natural_key)
    return list(dirs)


def tree(root):
    """(pasta, nomes, subpastas) de toda a árvore, das mais fundas para a raiz."""
    result, pending = [], [os.path.abspath(root)]
    while pending:
        path = pending.pop(0)
        try:
            names, dirs = listing(path)
        except PermissionError:
            continue
        result.append((path, names, dirs))
        pending += [os.path.join(path, name) for name in dirs]
    return result[::-1]


def desired(folder: Folder, mode: str, extra=None) -> list:
    """Ordem desejada. Modos: numero, titulo, faixa, data, historico, manual."""
    tracks = sorted(folder.tracks, key=lambda t: natural_key(t.name))
    if mode == "titulo":
        return sorted(tracks, key=lambda t: natural_key(t.title))
    if mode == "faixa":
        return sorted(tracks, key=lambda t: track_number(t) or 10 ** 9)
    if mode == "data":
        return sorted(tracks, key=lambda t: t.mtime)
    if mode in ("historico", "manual"):
        position = {os.path.normcase(n): i for i, n in enumerate(extra or [])}
        return sorted(tracks, key=lambda t: position.get(os.path.normcase(t.name), len(position)))
    return tracks


def track_number(track: Track):
    match = re.match(r"\s*(\d+)", track.tags.get("tracknumber", ""))
    return int(match[1]) if match else None
