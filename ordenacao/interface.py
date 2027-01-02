"""Telas do serviço, no mesmo padrão visual do FisgaTudo."""
import json
import os

from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.text import Text

from . import execucao, relatorio
from .analise import scan
from .diagnostico import Context, diagnose
from .estrategias import REGISTRY
from .sistema import current_system, filesystem

MODES = {"1": "numero", "2": "titulo", "3": "faixa", "4": "data", "5": "historico", "6": "manual"}
DEVICES = {"1": "aparelho", "2": "app", "3": "playlist", "4": "desconhecido"}
SORTS = {"1": "nome", "2": "tag", "3": "gravacao", "4": "desconhecido"}


def ask(console, question, choices, default):
    console.print(question)
    return Prompt.ask("Escolha", choices=list(choices), default=default)


def load_json(path):
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return []


def relocate_history(history_file, mapping):
    """Atualiza caminhos no histórico, para não baixar de novo o que foi renomeado."""
    history = load_json(history_file)
    if not history or not mapping:
        return
    mapping = {os.path.normcase(os.path.realpath(k)): v for k, v in mapping.items()}
    for item in history:
        key = os.path.normcase(os.path.realpath(item.get("arquivo") or ""))
        item["arquivo"] = mapping.get(key, item.get("arquivo"))
    with open(history_file + ".tmp", "w", encoding="utf-8") as file:
        json.dump(history, file, ensure_ascii=False, indent=2)
    os.replace(history_file + ".tmp", history_file)


def manual_order(console, folders):
    if len(folders) != 1 or len(folders[0].tracks) > 100:
        raise ValueError("A ordem manual aceita uma única pasta com até 100 músicas.")
    names = sorted(t.name for t in folders[0].tracks)
    for i, name in enumerate(names, 1):
        console.print(f"{i:3} {escape(name)}")
    answer = Prompt.ask("Digite os números na ordem desejada (ex.: 3,1,2)")
    picked = [int(x) for x in answer.replace(" ", "").split(",") if x.isdigit()]
    if sorted(picked) != list(range(1, len(names) + 1)):
        raise ValueError("Informe cada número exatamente uma vez.")
    return [names[i - 1] for i in picked]


def resolve_path(typed, default_folder):
    """Um nome solto (ex.: "playlist") é procurado primeiro na pasta padrão."""
    typed = os.path.expanduser(typed.strip().strip("'\""))
    if not typed:
        return ""
    if default_folder and not os.path.isabs(typed):
        inside = os.path.join(default_folder, typed)
        if os.path.exists(inside):
            return os.path.abspath(inside)
    return os.path.abspath(typed)


def recommend(findings, ctx, usable):
    """Só recomenda quando há uma ordem errada que a correção resolve.
    Juntar subpastas nunca é recomendado: muda a organização."""
    ids = {s.id for s in usable}
    found = {name for f in findings if f.confidence != "baixa" for name in f.strategies}
    names_wrong = any("nomes" in f.cause or "zeros" in f.cause for f in findings)
    if names_wrong and "renomear" in ids:
        return "renomear"
    writes_order = ctx.sorts_by == "gravacao" or (ctx.device == "aparelho" and ctx.sorts_by == "desconhecido")
    if writes_order and "fisica" in ids and "fisica" in found:
        return "fisica"
    if ctx.sorts_by == "tag" and "metadados" in ids and "metadados" in found:
        return "metadados"
    if ctx.device == "playlist" and "playlist" in ids:
        return "playlist"
    return ""


def undo_last(console, data_dir, history_file):
    session = execucao.last_session(data_dir)
    if not session:
        console.print("[yellow]Não há correção para desfazer.[/]")
        return
    root = load_json(os.path.join(session, "diario.json"))["root"]
    console.print(Text(f"Pasta: {root}"))
    if Confirm.ask("Desfazer a última correção?", default=False):
        back = {new: old for old, new in execucao.moves(session).items()}
        execucao.undo(session)
        relocate_history(history_file, back)
        console.print("[green]Correção desfeita.[/]")


def run(console, data_dir, history_file, default_folder=""):
    console.print(Panel("Diagnóstico de Ordenação Multimídia", border_style="magenta"))
    if ask(console, "1) Diagnosticar uma pasta   2) Desfazer a última correção", "12", "1") == "2":
        return undo_last(console, data_dir, history_file)
    path = Prompt.ask("Pasta ou arquivo de música (nome ou caminho)", default=default_folder)
    root = resolve_path(path, default_folder)
    if os.path.isfile(root):
        root = os.path.dirname(root)
    if not root or not os.path.isdir(root):
        raise ValueError(f"Pasta não encontrada: {root or path}")
    with console.status("Analisando…", spinner="line"):
        folders = scan(root)
    if not folders:
        raise ValueError("Nenhum arquivo de áudio nesta pasta.")

    device = DEVICES[ask(console, "\nOnde a ordem sai errada?\n1) Som, carro, TV (pendrive)  2) App ou player"
                                  "  3) Playlist ignorada  4) Não sei", "1234", "4")]
    sorts = SORTS[ask(console, "Como ele ordena?\n1) Pelo nome  2) Pela faixa (tag)  3) Ordem de gravação"
                               "  4) Não sei", "1234", "4")]
    mode = MODES[ask(console, "Ordem desejada:\n1) Número no nome  2) Título  3) Faixa (tag)  4) Data"
                              "  5) Histórico de downloads  6) Manual", "123456", "1")]
    extra = []
    if mode == "historico":
        extra = [os.path.basename(i.get("arquivo", "")) for i in load_json(history_file)]
        console.print("[dim]Arquivos fora do histórico vão para o fim.[/]")
    elif mode == "manual":
        extra = manual_order(console, folders)

    ctx = Context(root, folders, filesystem(root), current_system(), mode, extra, device, sorts)
    findings, questions = diagnose(ctx)
    console.print(f"\n[bold]Sistema de arquivos:[/] {ctx.filesystem}")
    for f in findings:
        console.print(f"• [cyan]{f.cause}[/] (confiança {f.confidence})\n  [dim]{f.evidence}[/]")
    for question in questions:
        console.print(f"[yellow]? {question}[/]")

    ids = list(dict.fromkeys(s for f in findings for s in f.strategies))
    ids += [s for s in ("playlist",) if s not in ids]
    usable = []
    console.print("\n[bold]Estratégias:[/]")
    for name in ids:
        strategy = REGISTRY[name]
        reason = strategy.incompatible(ctx)
        if reason:
            console.print(f"  [dim]x {strategy.title}: {reason}[/]")
        else:
            usable.append(strategy)
            console.print(f"  [bold cyan]{len(usable)}[/] {strategy.title}")
    best, default = recommend(findings, ctx, usable), "0"
    for number, strategy in enumerate(usable, 1):
        if strategy.id == best:
            default = str(number)
            console.print(f"\n[green]* Recomendada: {number}. {strategy.title}[/]")
    if not best:
        console.print("\n[green]Nenhuma correção recomendada com o que você informou.[/]")
    answer = ask(console, "  [bold cyan]0[/] Voltar", [str(i) for i in range(len(usable) + 1)], default)
    if answer == "0":
        return
    strategy = usable[int(answer) - 1]
    options = {}
    if strategy.id == "metadados":
        options["album"] = Prompt.ask("Mesmo álbum para todas (vazio = manter)", default="")
        options["titulo"] = Confirm.ask("Numerar também o título?", default=False)
    steps = strategy.plan(ctx, options)
    if not steps:
        console.print("[green]Nada a alterar com essa estratégia.[/]")
        return

    preview(console, root, steps, 8 if ctx.system == "termux" else 30)
    console.print(Panel(strategy.risk, title="! Antes de aplicar", border_style="yellow"))
    if Confirm.ask("Só simular (nada será alterado)?", default=True):
        console.print("[cyan]Simulação concluída. Nenhum arquivo foi alterado.[/]")
        if not Confirm.ask("Aplicar de verdade agora?", default=False):
            return
    elif not Confirm.ask("Confirmar alteração?", default=False):
        return
    with console.status("Aplicando e verificando…", spinner="line"):
        session = execucao.execute(data_dir, root, steps)
    relocate_history(history_file, execucao.moves(session))
    result = relatorio.verify(ctx, strategy.id)
    report = relatorio.write_report(session, ctx, findings, strategy, steps, result)
    console.print(Panel(Text(f"{result}\nRelatório: {report}"), title="Resultado", border_style="green"))


def preview(console, root, steps, limit=30):
    console.print("\n[bold]Prévia:[/]")
    renames, temps, lines = {}, {}, []
    for step in steps:
        rel = lambda p: os.path.relpath(p, root)
        if step[0] == "move":
            if step[2].endswith(".tmp"):
                temps[step[2]] = step[1]
            else:
                lines.append(f"{rel(temps.get(step[1], step[1]))} → {rel(step[2])}")
        elif step[0] == "tags":
            lines.append(f"{rel(step[1])}: " + ", ".join(f"{k}={v}" for k, v in step[2].items()))
        elif step[0] == "create":
            lines.append(f"Novo arquivo: {rel(step[1])}")
            lines += step[2].splitlines()[1:]
        elif step[0] == "mkdir":
            lines.append(f"Nova pasta: {rel(step[1])}")
        else:
            lines += [f"Pasta {rel(step[1])}, nova ordem:"] + step[2]
    for line in lines[:limit]:
        console.print(Text("  " + line))
    if len(lines) > limit:
        console.print(f"  … e mais {len(lines) - limit} linha(s). Total: {len(lines)}")
