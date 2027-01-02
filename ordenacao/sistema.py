"""Detecção do sistema de arquivos e validação de caminhos."""
import os
import platform
import tempfile

FAT = {"fat", "exfat"}


def current_system() -> str:
    if "TERMUX_VERSION" in os.environ or "com.termux" in os.environ.get("PREFIX", ""):
        return "termux"
    return "windows" if platform.system() == "Windows" else "linux"


def sym(fancy: str, plain: str) -> str:
    """O Prompt de Comando antigo mostra emojis como quadradinhos."""
    legacy = current_system() == "windows" and "WT_SESSION" not in os.environ
    return plain if legacy else fancy


def normalize(fs: str) -> str:
    fs = fs.lower()
    if fs in ("vfat", "msdos", "fat", "fat16", "fat32"):
        return "fat"
    if fs in ("exfat", "ext4", "btrfs", "xfs", "f2fs"):
        return fs
    if fs in ("ntfs", "ntfs3"):
        return "ntfs"
    return "desconhecido"  # FUSE, sdcardfs etc. escondem o sistema real


def parse_mounts(text: str, path: str) -> str:
    best, kind = "", ""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        mount = parts[1].replace("\\040", " ")
        if (path == mount or path.startswith(mount.rstrip("/") + "/")) and len(mount) >= len(best):
            best, kind = mount, parts[2]
    return normalize(kind)


def filesystem(path: str) -> str:
    path = os.path.realpath(path)
    try:
        if platform.system() == "Windows":
            import ctypes
            drive = os.path.splitdrive(path)[0] + "\\"
            name = ctypes.create_unicode_buffer(64)
            ok = ctypes.windll.kernel32.GetVolumeInformationW(drive, None, 0, None, None, None, name, 64)
            return normalize(name.value) if ok else "desconhecido"
        with open("/proc/mounts", encoding="utf-8") as file:
            return parse_mounts(file.read(), path)
    except OSError:
        return "desconhecido"


def _inside(path, base):
    path, base = os.path.normcase(path), os.path.normcase(base)
    return path == base or path.startswith(base.rstrip("\\/") + os.sep)


def forbidden(path: str) -> str:
    """Motivo para recusar qualquer alteração nesta pasta, ou ''."""
    path = os.path.realpath(path)
    home = os.path.realpath(os.path.expanduser("~"))
    root = os.environ.get("SystemDrive", "C:") + os.sep if platform.system() == "Windows" else os.sep
    if path in (home, os.path.realpath(root)):
        return "A pasta inicial e a raiz do sistema não podem ser alteradas. Escolha a pasta das músicas."
    if platform.system() == "Windows":
        system = [os.environ.get(k) for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
        system.append(os.environ.get("APPDATA") and os.path.dirname(os.environ["APPDATA"]))
    else:
        system = ["/system", "/vendor", "/usr", "/etc", "/bin", "/sbin", "/lib", "/boot", "/proc", "/sys",
                  "/dev", os.environ.get("PREFIX") if current_system() == "termux" else None]
    if _inside(path, os.path.realpath(tempfile.gettempdir())):
        return ""  # no Windows, a pasta temporária fica dentro de AppData
    if any(base and _inside(path, os.path.realpath(base)) for base in system):
        return "Pasta de sistema: alterações não são permitidas."
    return ""


def is_shared_root(path: str) -> bool:
    """Raiz de unidade ou pasta padrão, que não deve ser recriada."""
    path = os.path.realpath(path)
    names = ("downloads", "download", "music", "músicas", "documents", "dcim", "desktop", "0", "storage", "sdcard")
    return os.path.ismount(path) or os.path.dirname(path) == path or os.path.basename(path).lower() in names
