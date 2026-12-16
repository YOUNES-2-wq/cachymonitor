"""CachyMonitor : module disks (voir cachymonitor.py).

Disques physiques lus auprès de Windows (DeviceIoControl), sans droits
administrateur : modèle, numéro de série et taille au démarrage ; place utilisée,
débits à chaque relevé, place et température (NVMe) toutes les 10 s. Ouvrir un disque ou un volume « sans
accès » (0) suffit pour ces questions : rien n'est jamais lu sur le disque.
"""

import ctypes
import re
import shutil
import string
import struct
import threading
import time
from ctypes import wintypes

from .debug import debug_exc

try:
    import psutil
except ImportError:  # pragma: no cover - psutil fait partie des dépendances
    psutil = None

IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400
IOCTL_DISK_GET_DRIVE_GEOMETRY_EX = 0x700A0
IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x560000
STORAGE_DEVICE_PROPERTY = 0
STORAGE_DEVICE_TEMPERATURE_PROPERTY = 52
BUS_TYPE_NVME = 17
DRIVE_REMOVABLE, DRIVE_FIXED = 2, 3
MAX_DRIVES = 32
_INVALID = wintypes.HANDLE(-1).value


_k32 = None


def _kernel32():
    """Liaison kernel32 de ce module, tous les types déclarés (handles 64 bits)."""
    global _k32
    if _k32 is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = wintypes.HANDLE
        k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                  wintypes.HANDLE]
        k.DeviceIoControl.restype = wintypes.BOOL
        k.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
                                      wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.GetLogicalDrives.restype = wintypes.DWORD
        k.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
        k.GetDriveTypeW.restype = wintypes.UINT
        _k32 = k
    return _k32


def _ioctl(path, code, inbuf=b"", outsize=1024):
    """Pose une question au périphérique `path` ; rend la réponse, None si la
    question échoue, False si le périphérique n'existe pas (disque débranché)."""
    k = _kernel32()
    # Accès 0 : on interroge le pilote sans jamais lire le disque (ni droits admin,
    # ni disque en veille réveillé pour rien). Partage lecture + écriture.
    h = k.CreateFileW(path, 0, 3, None, 3, 0, None)
    if h in (None, _INVALID):
        return False
    try:
        out = ctypes.create_string_buffer(outsize)
        got = wintypes.DWORD()
        inb = ctypes.create_string_buffer(inbuf, len(inbuf)) if inbuf else None
        if not k.DeviceIoControl(h, code, inb, len(inbuf), out, outsize, ctypes.byref(got), None):
            return None
        return out.raw[:got.value]
    finally:
        k.CloseHandle(h)


def _query(n, prop):
    return _ioctl(rf"\\.\PhysicalDrive{n}", IOCTL_STORAGE_QUERY_PROPERTY,
                  struct.pack("<II4x", prop, 0))


def _text_at(buf, offset):
    """Texte ASCII terminé par un zéro à `offset` (0 = absent)."""
    if not offset or offset >= len(buf):
        return ""
    end = buf.find(b"\0", offset)
    return buf[offset:end if end >= 0 else len(buf)].decode("ascii", "replace").strip()


def parse_device_descriptor(buf):
    """(modèle, numéro de série) depuis un STORAGE_DEVICE_DESCRIPTOR."""
    if not buf or len(buf) < 28:
        return "", ""
    vendor_off, product_off, _rev_off, serial_off = struct.unpack_from("<IIII", buf, 12)
    vendor, model = _text_at(buf, vendor_off), _text_at(buf, product_off)
    if vendor and not model.lower().startswith(vendor.lower()):
        model = f"{vendor} {model}"
    model = re.sub(r"\s+", " ", model).strip()
    # Certains boîtiers USB rendent un numéro de série illisible : on ne garde que
    # les lettres et chiffres (il ne sert qu'à distinguer deux disques).
    serial = re.sub(r"[^A-Za-z0-9]+", "", _text_at(buf, serial_off))
    return model, serial


def parse_is_nvme(buf):
    """Le disque est-il un NVMe (BusType du STORAGE_DEVICE_DESCRIPTOR) ?"""
    return bool(buf) and len(buf) >= 32 and struct.unpack_from("<I", buf, 28)[0] == BUS_TYPE_NVME


def parse_disk_size(buf):
    """Taille en octets depuis un DISK_GEOMETRY_EX (après la géométrie, 24 octets)."""
    if not buf or len(buf) < 32:
        return 0
    return struct.unpack_from("<q", buf, 24)[0]


def parse_temperature(buf):
    """Température (°C) du premier capteur d'un STORAGE_TEMPERATURE_DATA_DESCRIPTOR,
    ou None. En-tête de 24 octets, puis Index (2) et Temperature (2, signée)."""
    if not buf or len(buf) < 28:
        return None
    count = struct.unpack_from("<H", buf, 12)[0]
    if not count:
        return None
    temp = struct.unpack_from("<h", buf, 26)[0]
    return float(temp) if -40 < temp < 150 else None


def parse_extents(buf):
    """Numéros des disques physiques d'un volume (VOLUME_DISK_EXTENTS)."""
    if not buf or len(buf) < 8:
        return []
    count = struct.unpack_from("<I", buf, 0)[0]
    out = []
    for i in range(count):
        offset = 8 + 24 * i
        if offset + 4 > len(buf):
            break
        out.append(struct.unpack_from("<I", buf, offset)[0])
    return out


def size_text(size_bytes):
    """Taille marketing (base 1000), comme sur la boîte du disque : « 1 TB », « 512 GB »."""
    gb = size_bytes / 1e9
    if gb >= 1000:
        return f"{gb / 1000:.1f}".rstrip("0").rstrip(".") + " TB"
    return f"{gb:.0f} GB"


def make_disk(n, model, serial, size, nvme=False):
    """Entrée de la liste des disques ; `key` reste la même d'un démarrage à l'autre
    (le numéro PhysicalDriveN, lui, peut changer)."""
    name = model or f"PhysicalDrive{n}"
    key = re.sub(r"[^A-Za-z0-9]+", "_", f"{name}_{serial}").strip("_") or f"disk{n}"
    return {"dev": n, "key": key, "name": name, "size": size_text(size),
            "ident": f"{model}|{serial}", "nvme": nvme}


def unique_keys(disks):
    """Deux disques identiques sans numéro de série : on les distingue quand même."""
    taken = set()
    for d in disks:
        key, n = d["key"], 1
        while key in taken:           # « X_2 » peut déjà être la clé d'un autre disque
            n += 1
            key = f"{d['key']}_{n}"
        d["key"] = key
        taken.add(key)
    return disks


def list_disks():
    """Disques physiques présents au démarrage : [{dev, key, name, size}].

    Écarte ceux de taille nulle ou inconnue (lecteur de cartes vide).
    """
    disks = []
    try:
        for n in range(MAX_DRIVES):
            size = parse_disk_size(_ioctl(rf"\\.\PhysicalDrive{n}",
                                          IOCTL_DISK_GET_DRIVE_GEOMETRY_EX))
            if size <= 0:
                continue
            desc = _query(n, STORAGE_DEVICE_PROPERTY)
            model, serial = parse_device_descriptor(desc)
            disks.append(make_disk(n, model, serial, size, parse_is_nvme(desc)))
    except Exception:
        debug_exc("liste des disques")
    return unique_keys(disks)


def _volumes():
    """Lettres des volumes fixes ou amovibles : ['C', 'D', …]."""
    k = _kernel32()
    mask = k.GetLogicalDrives()
    return [letter for i, letter in enumerate(string.ascii_uppercase)
            if mask & (1 << i) and k.GetDriveTypeW(f"{letter}:\\") in (DRIVE_FIXED, DRIVE_REMOVABLE)]


def space_by_disk(wanted, volumes=None, disks_of=None, usage=None):
    """{disque: (utilisé, total, [lettres])} en octets, pour les disques `wanted`,
    volumes avec une lettre seulement. Les autres paramètres servent aux tests."""
    volumes = _volumes() if volumes is None else volumes
    disks_of = disks_of or (lambda letter: parse_extents(
        _ioctl(rf"\\.\{letter}:", IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS)))
    usage = usage or (lambda letter: shutil.disk_usage(f"{letter}:\\"))
    space = {}
    for letter in volumes:
        disks = disks_of(letter)
        if not disks or disks[0] not in wanted:
            continue          # volume d'un disque non affiché : on ne le touche pas
        try:
            u = usage(letter)
        except OSError:
            continue          # lecteur amovible sans support, volume verrouillé (BitLocker)
        # shortcut: un volume réparti sur plusieurs disques (espaces de stockage) est
        # compté sur le premier, à répartir si un utilisateur le demande.
        used, total, letters = space.get(disks[0], (0, 0, []))
        space[disks[0]] = (used + u.used, total + u.total, letters + [letter])
    return space


def identity(n):
    """« modèle|série » du disque PhysicalDriveN ; "" s'il n'existe plus, None s'il
    n'a pas répondu cette fois. Une question au pilote, qui garde la réponse :
    aucun disque n'est réveillé."""
    buf = _query(n, STORAGE_DEVICE_PROPERTY)
    if buf is False:
        return ""
    return "|".join(parse_device_descriptor(buf)) if buf else None


class DiskReader:
    """Place, débits lecture/écriture et température des disques demandés.

    `disks` (entrées de list_disks) est remplacé par la fenêtre quand on coche ou
    décoche une carte : seuls les disques affichés sont lus. La place n'est relue
    que toutes les SLOW_EVERY secondes, et la température seulement sur les NVMe
    (des SSD : un disque dur ne doit pas être tenu éveillé). Le thread de mesure
    passe par poll(), qui n'attend jamais un disque : la lecture se fait à côté.
    """

    SLOW_EVERY = 10.0

    def __init__(self, disks=()):
        self.disks = list(disks)
        self._prev = {}          # disque -> (instant, octets lus, octets écrits)
        self._nvme = set()
        self._slow = None        # (instant, disques concernés, place, températures)
        self._present = {}       # disque -> dernier état connu (branché ou non)
        self._last = {}          # dernier relevé complet, rendu par poll()
        self._worker = None

    def poll(self):
        """Dernier relevé, sans attendre : un disque lent ou bloqué (boîtier USB,
        disque dur qui démarre) ne fige que les cartes disque, jamais les autres
        mesures. Le relevé suivant est lancé dans un thread à part s'il n'y en a
        pas déjà un en cours."""
        if not self.disks:
            self._last = {}
            return {}
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._work, name="disques", daemon=True)
            self._worker.start()
        return self._last

    def _work(self):
        try:
            self._last = self.sample()
        except Exception:
            debug_exc("disques")

    def _rates(self, dev, counters, now):
        c = counters.get(f"PhysicalDrive{dev}")
        if c is None:
            return None, None
        prev = self._prev.get(dev)
        self._prev[dev] = (now, c.read_bytes, c.write_bytes)
        if prev is None or now <= prev[0]:
            return None, None
        dt = now - prev[0]
        # max(0, …) : un compteur remis à zéro ne donne pas un débit négatif.
        return (max(0, c.read_bytes - prev[1]) / dt, max(0, c.write_bytes - prev[2]) / dt)

    def _slow_reads(self, devs, now):
        """Place et température, gardées SLOW_EVERY secondes (relues tout de suite
        si la liste des disques affichés et branchés change)."""
        if self._slow is None or self._slow[1] != devs or now - self._slow[0] >= self.SLOW_EVERY:
            space = space_by_disk(wanted=devs)
            temps = {dev: parse_temperature(_query(dev, STORAGE_DEVICE_TEMPERATURE_PROPERTY))
                     for dev in devs if dev in self._nvme}
            self._slow = (now, devs, space, temps)
        return self._slow[2], self._slow[3]

    def sample(self, now=None):
        disks = list(self.disks)        # copie : la fenêtre peut la remplacer
        now = time.monotonic() if now is None else now
        # Windows redonne le numéro d'un disque débranché au suivant : on vérifie
        # que c'est toujours le même disque (modèle et numéro de série).
        self._nvme = {d["dev"] for d in disks if d.get("nvme")}
        for d in disks:
            ident = identity(d["dev"])
            if ident is not None:        # pas de réponse : on garde le dernier état connu
                self._present[d["dev"]] = ident == d["ident"]
        present = frozenset(d["dev"] for d in disks if self._present.get(d["dev"], True))
        # Disque décoché ou débranché : il repartira sans vieil écart.
        self._prev = {dev: v for dev, v in self._prev.items() if dev in present}
        if not disks:
            return {}
        try:
            counters = psutil.disk_io_counters(perdisk=True) or {}
        except Exception:
            debug_exc("débits des disques")
            counters = {}
        space, temps = self._slow_reads(present, now)
        out = {}
        for d in disks:
            dev = d["dev"]
            if dev not in present:
                out[dev] = {"present": False}
                continue
            try:
                read, write = self._rates(dev, counters, now)
                used, total, letters = space.get(dev, (0, 0, []))
                out[dev] = {"read": read, "write": write, "temp": temps.get(dev),
                            "used": used, "total": total, "mounts": letters,
                            "present": True}
            except Exception:
                debug_exc(f"disque {dev}")   # un disque exotique ne doit rien bloquer
                out[dev] = {"present": False}
        return out
