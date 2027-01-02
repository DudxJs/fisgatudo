import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ordenacao import analise, execucao, metadados, sistema
from ordenacao.diagnostico import Context, diagnose
from ordenacao.estrategias import REGISTRY, rename_steps
from ordenacao.interface import recommend, resolve_path

FRAME = b"\xff\xfb\x90\x64" + b"\x00" * 413  # quadro MP3 silencioso


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(os.path.realpath(self.tmp.name), "musicas")
        self.data = os.path.join(os.path.realpath(self.tmp.name), "dados")
        os.mkdir(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, *names):
        for i, name in enumerate(names):
            path = os.path.join(self.root, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as file:
                file.write(FRAME * (10 + i))

    def ctx(self, fs="ext4", **kw):
        return Context(self.root, analise.scan(self.root), fs, "linux", **kw)

    def files(self):
        return sorted(os.path.relpath(os.path.join(b, n), self.root).replace(os.sep, "/")
                      for b, _, names in os.walk(self.root) for n in names)

    def run_strategy(self, name, ctx=None, **options):
        return execucao.execute(self.data, self.root, REGISTRY[name].plan(ctx or self.ctx(), options))


class Ordering(Base):
    def test_natural_and_alpha(self):
        names = ["10 - a", "2 - b", "1 - c"]
        self.assertEqual(sorted(names, key=analise.natural_key), ["1 - c", "2 - b", "10 - a"])
        self.assertEqual(sorted(names, key=analise.alpha_key), ["1 - c", "10 - a", "2 - b"])

    def test_unpadded_diagnosis_and_rename(self):
        self.add("1 - Ação.mp3", "2 - Coração #1.mp3", "10 - Zé.mp3")
        findings, _ = diagnose(self.ctx(sorts_by="nome"))
        self.assertEqual(findings[0].confidence, "alta")
        self.run_strategy("renomear")
        self.assertEqual(self.files(), ["01 - Ação.mp3", "02 - Coração #1.mp3", "03 - Zé.mp3"])

    def test_duplicates_and_unnumbered_ask_for_information(self):
        self.add("000 - a.mp3", "000 - b.mp3", "sem numero.mp3")
        findings, questions = diagnose(self.ctx())
        self.assertTrue(any("repetida" in f.cause for f in findings))
        self.assertGreaterEqual(len(questions), 2)

    def test_manual_swap_keeps_contents_and_undo(self):
        self.add("01 - a.mp3", "02 - b.mp3")
        before = execucao.snapshot(self.root)
        session = self.run_strategy("renomear", self.ctx(mode="manual", extra=["02 - b.mp3", "01 - a.mp3"]))
        self.assertEqual(self.files(), ["01 - b.mp3", "02 - a.mp3"])
        self.assertEqual(execucao.snapshot(self.root), before)
        execucao.undo(session)
        self.assertEqual(self.files(), ["01 - a.mp3", "02 - b.mp3"])

    def test_nested_flatten(self):
        self.add("B/x.mp3", "A/y.mp3")
        self.run_strategy("pastas")
        self.assertEqual(self.files(), ["01 - y.mp3", "02 - x.mp3"])

    def test_conflict_is_refused(self):
        self.add("a.mp3", "b.mp3")
        a, b = (os.path.join(self.root, n) for n in ("a.mp3", "b.mp3"))
        with self.assertRaises(ValueError):
            rename_steps([(a, b)])


class TagsAndPlaylist(Base):
    def test_tags_backup_and_undo(self):
        self.add("1 - a.mp3", "2 - b.mp3")
        original = execucao.snapshot(self.root)
        session = self.run_strategy("metadados", album="Coletânea")
        tags = metadados.read_tags(os.path.join(self.root, "2 - b.mp3"))
        self.assertEqual((tags["tracknumber"], tags["album"]), ("2/2", "Coletânea"))
        execucao.undo(session)
        self.assertEqual(execucao.snapshot(self.root), original)

    def test_playlist(self):
        self.add("Á/10 - z.mp3", "Á/2 - é.mp3")
        session = self.run_strategy("playlist")
        with open(os.path.join(self.root, "ordem.m3u8"), encoding="utf-8") as file:
            self.assertEqual(file.read().splitlines(), ["#EXTM3U", "Á/2 - é.mp3", "Á/10 - z.mp3"])
        execucao.undo(session)
        self.assertNotIn("ordem.m3u8", self.files())


class Paths(Base):
    def test_folder_name_is_found_in_default_folder(self):
        parent = os.path.dirname(self.root)
        self.assertEqual(resolve_path("musicas", parent), self.root)
        self.assertEqual(resolve_path(f"'{self.root}'", parent), self.root)
        self.assertEqual(resolve_path("", parent), "")


class Improvements(Base):
    def test_drive_root_moves_in_order_and_undo(self):
        self.add("02.mp3", "01.mp3")
        ctx = self.ctx("fat", device="aparelho")
        ctx.folders[0].tracks.sort(key=lambda t: t.name, reverse=True)  # ordem de gravação errada
        with mock.patch("os.path.ismount", lambda p: p == self.root):
            self.assertEqual(REGISTRY["fisica"].incompatible(ctx), "")
            self.assertEqual(recommend(diagnose(ctx)[0], ctx, [REGISTRY["fisica"]]), "fisica")
            session = execucao.execute(self.data, self.root, REGISTRY["fisica"].plan(ctx, {}))
        self.assertEqual(self.files(), ["Musicas/01.mp3", "Musicas/02.mp3"])
        execucao.undo(session)
        self.assertEqual(self.files(), ["01.mp3", "02.mp3"])

    def test_no_recommendation_when_names_already_match(self):
        self.add("001 - a.mp3", "002 - b.mp3")
        ctx = self.ctx("desconhecido", device="aparelho", sorts_by="nome")
        self.assertEqual(recommend(diagnose(ctx)[0], ctx, [REGISTRY["metadados"]]), "")

    def test_ordered_mixed_structure_recommends_nothing(self):
        self.add("01 - funk/001 - a.mp3", "02 - sertanejo/001 - b.mp3", "001 - solta.mp3")
        ctx = self.ctx("fat", device="aparelho")
        with mock.patch("ordenacao.diagnostico.tree", lambda root: []):
            for folder in ctx.folders:
                folder.tracks.sort(key=lambda track: track.name)
            findings = diagnose(ctx)[0]
        self.assertEqual(recommend(findings, ctx, list(REGISTRY.values())), "")

    def test_existing_title_is_kept(self):
        self.add("1 - arquivo.mp3")
        path = os.path.join(self.root, "1 - arquivo.mp3")
        metadados.write_tags(path, {"title": "Título Original"})
        self.run_strategy("metadados", titulo=True)
        self.assertEqual(metadados.read_tags(path)["title"], "01 - Título Original")


class FolderOrder(Base):
    """Simula a ordem de gravação, que o ext4 não preserva."""

    def plan(self, order):
        real = analise.listing

        def fake(path):
            names, dirs = real(path)
            key = lambda n: order.index(n) if n in order else -1
            return sorted(names, key=key), sorted(dirs, key=key)

        with mock.patch.object(analise, "listing", fake):
            ctx = self.ctx("fat", device="aparelho")
            for folder in ctx.folders:
                folder.tracks.sort(key=lambda t: order.index(t.name))
            return REGISTRY["fisica"].plan(ctx, {}), diagnose(ctx)[0]

    def test_parent_is_rebuilt_to_keep_artist_order(self):
        self.add("01-A/01.mp3", "01-A/02.mp3", "02-B/01x.mp3")
        steps, _ = self.plan(["02.mp3", "01.mp3", "01x.mp3", "01-A", "02-B"])
        self.assertEqual([os.path.basename(s[1]) for s in steps], ["01-A", "musicas"])
        self.assertEqual(steps[-1][2], ["01-A", "02-B"])
        before = self.files()
        execucao.execute(self.data, self.root, steps)
        self.assertEqual(self.files(), before)

    def test_scrambled_folders_are_detected_when_songs_are_right(self):
        self.add("01-A/01.mp3", "02-B/01x.mp3")
        steps, findings = self.plan(["01.mp3", "01x.mp3", "02-B", "01-A"])
        self.assertTrue(any("Pastas" in f.cause for f in findings))
        self.assertEqual(steps, [("reorder", self.root, ["01-A", "02-B"])])


class Safety(Base):
    def test_physical_refused_on_wrong_filesystem(self):
        self.add("a.mp3")
        self.assertTrue(REGISTRY["fisica"].incompatible(self.ctx("ext4")))
        self.assertTrue(REGISTRY["fisica"].incompatible(self.ctx("desconhecido")))
        self.assertEqual(REGISTRY["fisica"].incompatible(self.ctx("fat")), "")

    def test_windows_protects_appdata_but_allows_temp(self):
        base = os.path.dirname(self.root)
        appdata = os.path.join(base, "AppData", "Roaming")
        temp = os.path.join(base, "AppData", "Local", "Temp")
        with mock.patch("platform.system", lambda: "Windows"), \
                mock.patch.dict(os.environ, {"APPDATA": appdata}), \
                mock.patch("tempfile.gettempdir", lambda: temp):
            self.assertTrue(sistema.forbidden(os.path.join(base, "AppData", "Local", "App")))
            self.assertEqual(sistema.forbidden(os.path.join(temp, "musicas")), "")

    def test_reorder_preserves_files_and_undo(self):
        self.add("02.mp3", "01.mp3", "capa/x.txt")
        before = self.files()
        order = ["capa", "01.mp3", "02.mp3"]
        session = execucao.execute(self.data, self.root, [("reorder", self.root, order)])
        self.assertEqual(self.files(), before)
        execucao.undo(session)
        self.assertEqual(self.files(), before)

    def test_failure_rolls_back(self):
        self.add("1.mp3", "2.mp3")
        steps = REGISTRY["renomear"].plan(self.ctx(), {})
        steps.append(("move", os.path.join(self.root, "nao-existe"), os.path.join(self.root, "z")))
        with self.assertRaises(OSError):
            execucao.execute(self.data, self.root, steps)
        self.assertEqual(self.files(), ["1.mp3", "2.mp3"])

    def test_failure_during_reorder_rolls_back(self):
        self.add("b.mp3", "a.mp3")
        real, count = os.rename, []

        def flaky(source, target):
            count.append(1)
            if len(count) == 2:
                raise OSError("unidade removida")
            real(source, target)

        with mock.patch("os.rename", flaky), self.assertRaises(OSError):
            execucao.execute(self.data, self.root, [("reorder", self.root, ["a.mp3", "b.mp3"])])
        self.assertEqual(self.files(), ["a.mp3", "b.mp3"])

    def test_protected_and_mounts(self):
        self.assertTrue(sistema.forbidden(os.path.expanduser("~")))
        mounts = "/dev/a / ext4 rw 0 0\n/dev/b /media/PEN\\040DRIVE vfat rw 0 0\n"
        self.assertEqual(sistema.parse_mounts(mounts, "/media/PEN DRIVE/x"), "fat")
        self.assertEqual(sistema.parse_mounts("x / fuse rw 0 0", "/storage"), "desconhecido")


if __name__ == "__main__":
    unittest.main()
