"""Regras de diagnóstico. Cada achado traz evidência, confiança e estratégias."""
import os
from dataclasses import dataclass, field

from .analise import alpha_key, desired, folder_order, track_number, tree
from .sistema import FAT


@dataclass
class Context:
    root: str
    folders: list
    filesystem: str
    system: str
    mode: str = "numero"
    extra: list = field(default_factory=list)
    device: str = "desconhecido"   # aparelho, app, playlist, desconhecido
    sorts_by: str = "desconhecido"  # nome, tag, gravacao, desconhecido


@dataclass
class Finding:
    cause: str
    confidence: str
    evidence: str
    strategies: tuple


LEVELS = ["baixa", "média", "alta"]


def _level(base: str, ctx: Context, reader: str) -> str:
    """Sobe se o usuário confirma como o aparelho ordena; desce se contradiz."""
    if ctx.sorts_by == "desconhecido":
        return base
    step = 1 if ctx.sorts_by == reader else -1
    return LEVELS[max(0, min(2, LEVELS.index(base) + step))]


def diagnose(ctx: Context):
    findings, questions = [], []

    def add(cause, level, reader, evidence, *strategies):
        findings.append(Finding(cause, _level(level, ctx, reader), evidence, strategies))

    unpadded = repeated = unnumbered = bad_tags = bad_names = bad_physical = albums = 0
    for folder in ctx.folders:
        tracks = folder.tracks
        wanted = [t.name for t in desired(folder, ctx.mode, ctx.extra)]
        names = sorted((t.name for t in tracks), key=alpha_key)
        numbers = [t.number for t in tracks if t.number is not None]
        widths = {t.width for t in tracks if t.width}
        unpadded += len(widths) > 1 and names != wanted
        repeated += len(numbers) != len(set(numbers))
        unnumbered += len(numbers) < len(tracks)
        bad_names += names != wanted
        tags = [track_number(t) for t in tracks]
        by_tag = [t.name for t in sorted(tracks, key=lambda t: (track_number(t) or 0, alpha_key(t.name)))]
        bad_tags += len(tracks) > 1 and (None in tags or len(set(tags)) < len(tags) or by_tag != wanted)
        albums += len({t.tags.get("album", "") for t in tracks}) > 1
        bad_physical += [t.name for t in tracks] != wanted

    if unpadded:
        add("Números sem zeros à esquerda (1, 10, 2)", "alta", "nome",
            f"{unpadded} pasta(s) mudam de ordem na comparação por caracteres.", "renomear", "playlist")
    elif bad_names:
        add("Os nomes não refletem a ordem desejada", "média", "nome",
            f"{bad_names} pasta(s) com ordem alfabética diferente da desejada.", "renomear", "playlist")
    if repeated:
        add("Numeração repetida (ex.: todos 000)", "média", "nome",
            f"{repeated} pasta(s) com números iguais.", "renomear")
        if ctx.mode == "numero":
            questions.append("Números repetidos não definem a ordem: use título, data, histórico ou ordem manual.")
    if unnumbered and ctx.mode == "numero":
        questions.append("Há arquivos sem número. Confirme a ordem desejada deles.")
    if bad_tags:
        add("Número de faixa ausente, repetido ou divergente (tags)", "média", "tag",
            f"{bad_tags} pasta(s) afetadas.", "metadados")
    if albums:
        add("Álbuns diferentes na mesma pasta podem agrupar as faixas", "baixa", "tag",
            f"{albums} pasta(s) com mais de um valor de álbum.", "metadados")
    if bad_physical and ctx.device != "app":
        base = "média" if ctx.device == "aparelho" else "baixa"
        if ctx.filesystem in FAT:
            add("Aparelho pode seguir a ordem de gravação no diretório", base, "gravacao",
                f"A leitura atual difere da desejada em {bad_physical} pasta(s) ({ctx.filesystem}).", "fisica")
        elif ctx.filesystem == "desconhecido":
            questions.append("Sistema de arquivos não identificado. Para corrigir a ordem de gravação, "
                             "conecte o pendrive a um PC (FAT32 ou exFAT).")
    if ctx.filesystem in FAT and ctx.device != "app":
        wrong = sum(dirs != folder_order(dirs) for _, _, dirs in tree(ctx.root))
        if wrong:
            add("Pastas gravadas fora da ordem dos números", "média", "gravacao",
                f"{wrong} pasta(s) com subpastas fora de ordem.", "fisica")
    if len(ctx.folders) > 1:
        add("Músicas espalhadas em subpastas", "média" if ctx.device == "aparelho" else "baixa",
            "nome", f"{len(ctx.folders)} pastas com áudio.", "pastas", "playlist")
    if ctx.device == "playlist":
        add("A reprodução depende de uma playlist", "média", "nome",
            "Você informou que usa playlist.", "playlist", "renomear")
    if ctx.sorts_by == "desconhecido":
        questions.append("Como o aparelho ordena: pelo nome, pela tag de faixa ou pela ordem de gravação?")
    if not findings:
        questions.append("Nenhuma causa visível nos arquivos. Informe o modelo ou app e teste outra ordenação nele.")
    findings.sort(key=lambda f: -LEVELS.index(f.confidence))
    return findings, questions
