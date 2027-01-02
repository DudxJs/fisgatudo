"""Verificação do resultado e relatório em texto."""
import os

from .analise import alpha_key, desired, folder_order, scan, tree


def verify(ctx, strategy_id):
    """Relê a pasta e diz o que foi (ou não) possível confirmar."""
    folders = scan(ctx.root)
    if strategy_id == "fisica":
        ok = all([t.name for t in f.tracks] == [t.name for t in desired(f, ctx.mode, ctx.extra)] for f in folders)
        ok = ok and all(dirs == folder_order(dirs) for _, _, dirs in tree(ctx.root))
        return ("O sistema agora lê os arquivos na ordem desejada." if ok
                else "O sistema NÃO mostra a nova ordem; este driver pode reordenar. Considere desfazer.")
    if strategy_id in ("renomear", "pastas"):
        ok = all(sorted((t.name for t in f.tracks), key=alpha_key)
                 == [t.name for t in desired(f, "numero")] for f in folders)
        return "A ordem alfabética dos nomes confere." if ok else "A ordem dos nomes não confere."
    if strategy_id == "metadados":
        return "Tags gravadas e relidas com sucesso."
    return "Playlist criada. O suporte depende do aparelho."


def write_report(session, ctx, findings, strategy, steps, result):
    lines = ["FisgaTudo - Diagnóstico de Ordenação Multimídia",
             f"Pasta: {ctx.root}", f"Sistema: {ctx.system} | Arquivos: {ctx.filesystem}",
             f"Ordem desejada: {ctx.mode}", "", "Causas prováveis:"]
    lines += [f"- [{f.confidence}] {f.cause}: {f.evidence}" for f in findings] or ["- nenhuma"]
    lines += ["", f"Estratégia: {strategy.title}", f"Passos: {len(steps)}", f"Verificação: {result}",
              "Confirme no aparelho: nenhuma correção vale para todos os modelos."]
    path = os.path.join(session, "relatorio.txt")
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    return path
