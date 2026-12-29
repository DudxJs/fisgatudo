"""Execução com diário (write-ahead), verificação e desfazer."""
import hashlib
import json
import os
import shutil
from collections import Counter
from datetime import datetime

from .metadados import write_tags


def digest(path):
    result = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            result.update(block)
    return result.hexdigest()


def snapshot(root, skip=()):
    """Conteúdo de cada arquivo, independentemente do nome."""
    return Counter(digest(os.path.join(base, name))
                   for base, _, names in os.walk(root) for name in names
                   if os.path.join(base, name) not in skip)


class Session:
    def __init__(self, data_dir, root):
        self.root = os.path.abspath(root)
        self.folder = os.path.join(data_dir, "ordenacao", datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        os.makedirs(self.folder)
        self.journal = {"root": self.root, "done": [], "orders": {}, "status": "em andamento"}

    def save(self):
        temp = os.path.join(self.folder, "diario.tmp")
        with open(temp, "w", encoding="utf-8") as file:
            json.dump(self.journal, file, ensure_ascii=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, os.path.join(self.folder, "diario.json"))

    def record(self, *step):
        self.journal["done"].append(list(step))  # anotado ANTES de executar
        self.save()

    def move(self, source, target):
        if os.path.exists(target) and not os.path.samefile(source, target):
            raise FileExistsError(target)
        self.record("move", source, target)
        os.rename(source, target)

    def apply(self, step):
        kind = step[0]
        if kind == "move":
            self.move(step[1], step[2])
        elif kind == "mkdir":
            self.record("mkdir", step[1])
            os.mkdir(step[1])
        elif kind == "create":
            self.record("create", step[1])
            with open(step[1], "x", encoding="utf-8") as file:
                file.write(step[2])
        elif kind == "tags":
            copy = os.path.join(self.folder, f"backup-{len(self.journal['done'])}")
            shutil.copy2(step[1], copy)
            if digest(copy) != digest(step[1]):
                raise OSError("Backup não confere.")
            self.record("restore", step[1], copy)
            write_tags(step[1], step[2])
        elif kind == "reorder":
            self.reorder(step[1], step[2])

    def reorder(self, folder, order):
        with os.scandir(folder) as found:
            before = [e.name for e in found]
        if sorted(before) != sorted(order):
            raise OSError("A pasta mudou durante a operação.")
        self.journal["orders"][folder] = before
        temp = folder.rstrip("\\/") + ".fisga-tmp"
        self.record("mkdir", temp)
        os.mkdir(temp)
        for name in order:
            self.move(os.path.join(folder, name), os.path.join(temp, name))
        self.record("rmdir", folder)
        os.rmdir(folder)  # só remove se estiver vazia
        self.move(temp, folder)


def check_space(data_dir, steps):
    need = sum(os.path.getsize(s[1]) for s in steps if s[0] == "tags")
    os.makedirs(data_dir, exist_ok=True)
    if need * 1.1 > shutil.disk_usage(data_dir).free:
        raise OSError("Sem espaço para os backups.")


def execute(data_dir, root, steps):
    """Aplica os passos; em qualquer falha, desfaz tudo e repassa o erro."""
    check_space(data_dir, steps)
    session = Session(data_dir, root)
    tagged = {s[1] for s in steps if s[0] == "tags"}
    created = {s[1] for s in steps if s[0] == "create"}
    before = snapshot(session.root, tagged)
    session.save()
    try:
        for step in steps:
            session.apply(step)
        if snapshot(session.root, tagged | created) != before:
            raise OSError("A verificação de integridade falhou.")
    except BaseException:
        undo(session.folder, keep_order=False)
        raise
    session.journal["status"] = "concluido"
    session.save()
    return session.folder


def undo(folder, keep_order=True):
    """Desfaz uma sessão. Devolve a lista de (caminho atual, caminho restaurado)."""
    with open(os.path.join(folder, "diario.json"), encoding="utf-8") as file:
        journal = json.load(file)
    moved = []
    for kind, *args in reversed(journal["done"]):
        if kind == "move":
            source, target = args
            if os.path.exists(target) and not os.path.exists(source):
                os.rename(target, source)
                moved.append((target, source))
        elif kind == "create" and os.path.isfile(args[0]):
            os.remove(args[0])  # criado por nós nesta sessão
        elif kind == "restore":
            shutil.copy2(args[1], args[0])
        elif kind == "mkdir" and os.path.isdir(args[0]) and not os.listdir(args[0]):
            os.rmdir(args[0])
        elif kind == "rmdir" and not os.path.exists(args[0]):
            os.mkdir(args[0])
    journal["status"] = "desfeito"
    with open(os.path.join(folder, "diario.json"), "w", encoding="utf-8") as file:
        json.dump(journal, file, ensure_ascii=False)
    if keep_order:  # devolve também a ordem de gravação original
        for path, order in journal["orders"].items():
            session = Session(os.path.dirname(os.path.dirname(folder)), journal["root"])
            session.reorder(path, order)
            session.journal["status"] = "restauracao"
            session.save()
    return moved


def moves(folder):
    """Mapa caminho antigo -> novo de uma sessão (para atualizar o histórico)."""
    with open(os.path.join(folder, "diario.json"), encoding="utf-8") as file:
        done = json.load(file)["done"]
    origin = {}
    for kind, *args in done:
        if kind == "move":
            origin[args[1]] = origin.pop(args[0], args[0])
    return {old: new for new, old in origin.items() if old != new}


def last_session(data_dir):
    base = os.path.join(data_dir, "ordenacao")
    for name in sorted(os.listdir(base) if os.path.isdir(base) else [], reverse=True):
        try:
            with open(os.path.join(base, name, "diario.json"), encoding="utf-8") as file:
                if json.load(file)["status"] in ("concluido", "em andamento"):
                    return os.path.join(base, name)
        except (OSError, ValueError, KeyError):
            continue
    return ""
