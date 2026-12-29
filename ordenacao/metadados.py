"""Leitura e escrita de metadados com mutagen."""
import mutagen

FIELDS = ("tracknumber", "title", "album", "artist")


def _open(path):
    try:
        return mutagen.File(path, easy=True)
    except Exception:  # arquivo danificado não interrompe a análise
        return None


def read_tags(path: str) -> dict:
    audio = _open(path)
    if audio is None or audio.tags is None:
        return {}
    result = {}
    for name in FIELDS:
        try:
            value = audio.tags.get(name)
        except Exception:
            value = None
        if value:
            result[name] = str(value[0])
    return result


def can_write(path: str) -> bool:
    return path.lower().endswith((".mp3", ".m4a", ".flac", ".ogg", ".opus")) and _open(path) is not None


def write_tags(path: str, values: dict) -> None:
    audio = _open(path)
    if audio is None:
        raise ValueError(f"Formato sem suporte a metadados: {path}")
    if audio.tags is None:
        audio.add_tags()
    for name, value in values.items():
        audio[name] = value
    audio.save()
    saved = read_tags(path)
    if any(saved.get(name) != value for name, value in values.items()):
        raise ValueError(f"Os metadados não foram gravados: {path}")
