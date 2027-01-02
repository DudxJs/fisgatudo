"""Estratégias de correção. Todas só planejam; quem altera é o executor."""
import os

from .analise import desired, folder_order, split_prefix, tree
from .metadados import can_write
from .sistema import FAT, forbidden, is_shared_root

REGISTRY = {}


def register(cls):
    REGISTRY[cls.id] = cls()
    return cls


class Strategy:
    """Interface comum. Uma técnica nova é uma subclasse com @register."""
    id = title = risk = ""
    systems = {"windows", "linux", "termux"}
    filesystems = None  # None = qualquer um

    def incompatible(self, ctx) -> str:
        if ctx.system not in self.systems:
            return f"Não suportada em {ctx.system}."
        if self.filesystems and ctx.filesystem not in self.filesystems:
            return f"Exige {'/'.join(sorted(self.filesystems))}; detectado: {ctx.filesystem}."
        return forbidden(ctx.root)

    def plan(self, ctx, options) -> list:
        """Lista de passos: (operação, argumentos...)."""
        raise NotImplementedError


def numbered(position, total, title, ext):
    return f"{position:0{max(2, len(str(total)))}d} - {title or 'faixa'}{ext}"


def rename_steps(pairs):
    """Renomeia em duas fases, para permitir trocas; leva junto letras (.lrc)."""
    moves = []
    for old, new in pairs:
        if old != new:
            moves.append((old, new))
            lyric = os.path.splitext(old)[0] + ".lrc"
            if os.path.exists(lyric):
                moves.append((lyric, os.path.splitext(new)[0] + ".lrc"))
    sources = {os.path.normcase(old) for old, _ in moves}
    targets = set()
    for old, new in moves:
        key = os.path.normcase(new)
        if key in targets or (os.path.exists(new) and key not in sources):
            raise ValueError(f"Conflito de nomes: {os.path.basename(new)}")
        targets.add(key)
    temps = [os.path.join(os.path.dirname(old), f".fisga-{i}.tmp") for i, (old, _) in enumerate(moves)]
    return ([("move", old, tmp) for (old, _), tmp in zip(moves, temps)]
            + [("move", tmp, new) for (_, new), tmp in zip(moves, temps)])


@register
class Rename(Strategy):
    id, title = "renomear", "Renumerar os nomes (01, 02, 03…)"
    risk = "Playlists e apps que apontam para os nomes antigos podem perder os arquivos."

    def plan(self, ctx, options):
        pairs = []
        for folder in ctx.folders:
            tracks = desired(folder, ctx.mode, ctx.extra)
            for i, t in enumerate(tracks, 1):
                name = numbered(i, len(tracks), t.title, os.path.splitext(t.name)[1])
                pairs.append((t.path, os.path.join(folder.path, name)))
        return rename_steps(pairs)


@register
class Tags(Strategy):
    id, title = "metadados", "Corrigir o número de faixa nas tags"
    risk = "Altera os arquivos. Uma cópia de cada um é guardada antes (ocupa espaço)."

    def plan(self, ctx, options):
        steps = []
        for folder in ctx.folders:
            tracks = desired(folder, ctx.mode, ctx.extra)
            for i, t in enumerate(tracks, 1):
                if not can_write(t.path):
                    continue
                values = {"tracknumber": f"{i}/{len(tracks)}"}
                if options.get("album"):
                    values["album"] = options["album"]
                if options.get("titulo"):
                    current = split_prefix(t.tags.get("title", ""))[2].strip()
                    values["title"] = numbered(i, len(tracks), current or t.title, "")
                if any(t.tags.get(k) != v for k, v in values.items()):
                    steps.append(("tags", t.path, values))
        return steps


@register
class Physical(Strategy):
    id, title = "fisica", "Regravar a ordem do diretório (FAT/exFAT)"
    risk = ("Recria a pasta movendo os itens, sem copiar dados. Não desconecte a unidade. "
            "Músicas soltas na raiz vão para uma pasta nova. Nem todo aparelho segue essa ordem.")
    filesystems = FAT

    def incompatible(self, ctx):
        reason = super().incompatible(ctx)
        if not reason and any(is_shared_root(f.path) and not os.path.ismount(f.path) for f in ctx.folders):
            reason = "Não funciona em pastas padrão (Downloads, Music…). Ponha as músicas numa subpasta."
        return reason

    def plan(self, ctx, options):
        steps, recreated = [], set()
        audio = {f.path: f for f in ctx.folders}
        for path, names, dirs in tree(ctx.root):  # filhas primeiro
            folder = audio.get(path)
            current = [t.name for t in folder.tracks] if folder else []
            tracks = [t.name for t in desired(folder, ctx.mode, ctx.extra)] if folder else []
            ordered = folder_order(dirs)
            # recriar uma subpasta muda a posição dela: a pasta mãe também precisa ser refeita
            moved_child = len(dirs) > 1 and any(os.path.join(path, n) in recreated for n in dirs)
            if current == tracks and dirs == ordered and not moved_child:
                continue
            if os.path.ismount(path):  # a raiz não pode ser recriada
                if current == tracks:
                    continue
                target, n = os.path.join(path, "Musicas"), 2
                while os.path.exists(target):
                    target, n = os.path.join(path, f"Musicas ({n})"), n + 1
                steps.append(("mkdir", target))
                for name in tracks:
                    source = os.path.join(path, name)
                    steps.append(("move", source, os.path.join(target, name)))
                    lyric = os.path.splitext(source)[0] + ".lrc"
                    if os.path.exists(lyric):
                        steps.append(("move", lyric, os.path.join(target, os.path.basename(lyric))))
            elif not is_shared_root(path):
                others = [n for n in names if n not in tracks and n not in ordered]
                steps.append(("reorder", path, others + ordered + tracks))
                recreated.add(path)
        return steps


@register
class Flatten(Strategy):
    id, title = "pastas", "Juntar as subpastas numa só lista numerada"
    risk = "Muda a organização. As pastas antigas ficam vazias (nada é apagado)."

    def plan(self, ctx, options):
        items = [(folder, t) for folder in sorted(ctx.folders, key=lambda f: f.path.casefold())
                 for t in desired(folder, ctx.mode, ctx.extra)]
        return rename_steps([
            (t.path, os.path.join(ctx.root, numbered(i, len(items), t.title, os.path.splitext(t.name)[1])))
            for i, (_, t) in enumerate(items, 1)])


@register
class Playlist(Strategy):
    id, title = "playlist", "Criar playlist M3U8"
    risk = "Não altera os áudios. Só funciona se o aparelho ou app aceitar M3U8."

    def plan(self, ctx, options):
        lines = ["#EXTM3U"]
        for folder in sorted(ctx.folders, key=lambda f: f.path.casefold()):
            for t in desired(folder, ctx.mode, ctx.extra):
                lines.append(os.path.relpath(t.path, ctx.root).replace(os.sep, "/"))
        path, n = os.path.join(ctx.root, "ordem.m3u8"), 2
        while os.path.exists(path):
            path, n = os.path.join(ctx.root, f"ordem ({n}).m3u8"), n + 1
        return [("create", path, "\n".join(lines) + "\n")]
