"""Disques et réseau : réponses de Windows simulées (aucun vrai disque interrogé)."""
import struct
from collections import namedtuple

import pytest

from cachymon import disks
from cachymon.network import CONNECTOR_PRESENT, FILTER_INTERFACE, HARDWARE_INTERFACE, NetReader, is_physical

Io = namedtuple("Io", "read_bytes write_bytes")
Usage = namedtuple("Usage", "total used free")


def _descripteur(vendor, product, serial):
    """STORAGE_DEVICE_DESCRIPTOR minimal : en-tête de 36 octets puis les textes."""
    textes = b""
    offsets = []
    for t in (vendor, product, "", serial):
        if t:
            offsets.append(36 + len(textes))
            textes += t.encode() + b"\0"
        else:
            offsets.append(0)
    head = struct.pack("<II", 1, 36 + len(textes)) + b"\0\0\0\0" + struct.pack("<IIII", *offsets)
    return head + b"\0" * (36 - len(head)) + textes


def test_modele_et_numero_de_serie():
    assert disks.parse_device_descriptor(
        _descripteur("", "SAMSUNG MZVKW1T0HMLH-000H1", "0025_38C7_71B0_1812.")) == \
        ("SAMSUNG MZVKW1T0HMLH-000H1", "002538C771B01812")
    # Le vendeur est ajouté devant s'il n'y est pas déjà ; numéro de série illisible nettoyé.
    assert disks.parse_device_descriptor(_descripteur("JMicron", "PCIe", '"\x03D')) == \
        ("JMicron PCIe", "D")
    assert disks.parse_device_descriptor(None) == ("", "")


def test_taille_affichee_comme_sur_la_boite():
    assert disks.size_text(1024209543168) == "1 TB"
    assert disks.size_text(512110190592) == "512 GB"
    assert disks.size_text(2_000_398_934_016) == "2 TB"
    assert disks.parse_disk_size(b"\0" * 24 + struct.pack("<q", 512110190592)) == 512110190592
    assert disks.parse_disk_size(None) == 0


def test_temperature():
    entete = struct.pack("<IIhhH2x8x", 1, 40, 80, 70, 1)
    assert disks.parse_temperature(entete + struct.pack("<Hh", 0, 24) + b"\0" * 12) == 24.0
    assert disks.parse_temperature(struct.pack("<IIhhH2x8x", 1, 24, 0, 0, 0) + b"\0" * 16) is None
    assert disks.parse_temperature(None) is None


def test_volume_sur_quel_disque():
    buf = struct.pack("<I4x", 2) + struct.pack("<I4xqq", 3, 0, 1) + struct.pack("<I4xqq", 1, 0, 1)
    assert disks.parse_extents(buf) == [3, 1]
    assert disks.parse_extents(None) == []


def test_liste_ecarte_les_lecteurs_vides(monkeypatch):
    tailles = {0: 512110190592, 1: 1024209543168, 2: 1024209543168, 4: 0}
    modeles = {0: ("", "HS-SSD-WAVE(S) 512G", "FQ59"), 1: ("", "Micron 2210", ""),
               2: ("", "Micron 2210", "")}

    def faux_ioctl(path, code, inbuf=b"", outsize=1024):
        n = int(path.rsplit("Drive", 1)[1])
        if code == disks.IOCTL_DISK_GET_DRIVE_GEOMETRY_EX:
            return b"\0" * 24 + struct.pack("<q", tailles[n]) if n in tailles else None
        return _descripteur(*modeles[n])

    monkeypatch.setattr(disks, "_ioctl", faux_ioctl)
    trouves = disks.list_disks()
    assert [d["dev"] for d in trouves] == [0, 1, 2]               # le 4 (vide) est écarté
    assert trouves[0]["name"] == "HS-SSD-WAVE(S) 512G" and trouves[0]["size"] == "512 GB"
    # Deux disques identiques sans numéro de série : deux clés différentes.
    assert len({d["key"] for d in trouves}) == 3
    assert trouves[0]["ident"] == "HS-SSD-WAVE(S) 512G|FQ59"


def test_place_regroupee_par_disque():
    sur = {"C": [1], "D": [2], "E": [2], "F": [], "G": [5]}
    lus = []

    def usage(lettre):
        lus.append(lettre)
        if lettre == "E":
            raise OSError("verrouillé")
        return Usage(100, 40, 60)

    assert disks.space_by_disk({1, 2}, ["C", "D", "E", "F", "G"], sur.get, usage) == \
        {1: (40, 100, ["C"]), 2: (40, 100, ["D"])}
    assert "G" not in lus          # volume d'un disque non affiché : jamais interrogé


def _disque(dev, ident="M|S"):
    return {"dev": dev, "key": f"k{dev}", "name": "M", "size": "1 TB", "ident": ident}


@pytest.fixture
def faux_windows(monkeypatch):
    """Disque 1 branché (M|S), le reste absent ; compte les lectures lentes."""
    etat = {"identites": {1: "M|S"}, "compteurs": {"PhysicalDrive1": Io(1000, 2000)},
            "lectures_lentes": 0}
    monkeypatch.setattr(disks, "identity", lambda n: etat["identites"].get(n, ""))
    monkeypatch.setattr(disks.psutil, "disk_io_counters", lambda perdisk: etat["compteurs"])

    def place(wanted):
        etat["lectures_lentes"] += 1
        return {1: (40, 100, ["C"])} if 1 in wanted else {}
    monkeypatch.setattr(disks, "space_by_disk", place)
    monkeypatch.setattr(disks, "_query", lambda n, prop: None)
    return etat


def test_debits_lecture_ecriture(faux_windows):
    r = disks.DiskReader([_disque(1), _disque(7)])
    premier = r.sample(now=10.0)
    assert premier[1]["read"] is None and premier[1]["used"] == 40
    assert premier[7] == {"present": False}                        # disque débranché
    faux_windows["compteurs"]["PhysicalDrive1"] = Io(5000, 1000)   # compteur remis à 0
    second = r.sample(now=12.0)
    assert (second[1]["read"], second[1]["write"]) == (2000.0, 0.0)


def test_autre_disque_au_meme_numero(faux_windows):
    # Windows a redonné le numéro 1 à une clé USB : la carte ne montre pas ses valeurs.
    r = disks.DiskReader([_disque(1)])
    assert r.sample(now=1.0)[1]["present"]
    faux_windows["identites"][1] = "Clé USB|123"
    assert r.sample(now=2.0)[1] == {"present": False}


def test_pas_de_reponse_garde_le_dernier_etat(faux_windows):
    r = disks.DiskReader([_disque(1)])
    assert r.sample(now=1.0)[1]["present"]
    faux_windows["identites"][1] = None                          # le boîtier USB est occupé
    assert r.sample(now=2.0)[1]["present"]


def test_temperature_seulement_sur_nvme(monkeypatch, faux_windows):
    demandes = []
    monkeypatch.setattr(disks, "_query", lambda n, prop: demandes.append(n))
    faux_windows["identites"][2] = "M|S"
    r = disks.DiskReader([_disque(1), {**_disque(2), "nvme": True}])
    r.sample(now=1.0)
    assert demandes == [2]                                       # le disque dur n'est pas réveillé


def test_un_disque_lent_ne_fige_pas_les_mesures():
    import threading
    import time
    libere = threading.Event()

    class Lent(disks.DiskReader):
        def sample(self, now=None):
            libere.wait(5)
            return {1: {"present": True}}

    r = Lent([_disque(1)])
    debut = time.monotonic()
    assert r.poll() == {} and r.poll() == {}                     # rien n'attend le disque
    assert time.monotonic() - debut < 1
    libere.set()
    r._worker.join(5)
    assert r.poll() == {1: {"present": True}}
    r._worker.join(5)


def test_cles_uniques_meme_si_x_2_existe():
    trois = [disks.make_disk(0, "X", "", 1e12), disks.make_disk(1, "X", "", 1e12),
             disks.make_disk(2, "X", "2", 1e12)]
    assert len({d["key"] for d in disks.unique_keys(trois)}) == 3


def test_place_et_temperature_relues_toutes_les_10_s(faux_windows):
    r = disks.DiskReader([_disque(1)])
    for t in (0.0, 1.0, 2.0, 9.0):
        r.sample(now=t)
    assert faux_windows["lectures_lentes"] == 1
    r.sample(now=10.0)
    assert faux_windows["lectures_lentes"] == 2
    r.disks = [_disque(1), _disque(2)]
    faux_windows["identites"][2] = "M|S"
    r.sample(now=11.0)                                             # disque ajouté : tout de suite
    assert faux_windows["lectures_lentes"] == 3


def test_rien_n_est_lu_sans_disque_affiche(monkeypatch):
    def interdit(*_a, **_k):
        raise AssertionError("disque interrogé alors qu'aucune carte n'est cochée")
    monkeypatch.setattr(disks.psutil, "disk_io_counters", interdit)
    monkeypatch.setattr(disks, "space_by_disk", interdit)
    monkeypatch.setattr(disks, "identity", interdit)
    assert disks.DiskReader([]).sample() == {}


def test_reseau_cartes_physiques_seulement():
    assert is_physical(HARDWARE_INTERFACE | CONNECTOR_PRESENT)
    assert not is_physical(HARDWARE_INTERFACE | CONNECTOR_PRESENT | FILTER_INTERFACE)  # filtre WFP
    assert not is_physical(0)                                      # loopback, VPN, vEthernet


def test_reseau_debit_carte_par_carte():
    cartes = [("Ethernet", True, 1000, 500)]
    r = NetReader(read=lambda: list(cartes))
    assert r.sample(now=1.0)["net_down"] is None
    # Une clé Wi-Fi apparaît avec 9 Go déjà comptés : pas de faux pic.
    cartes[:] = [("Ethernet", True, 3000, 500), ("Wi-Fi", False, 9e9, 9e9)]
    assert r.sample(now=3.0) == {"net_down": 1000.0, "net_up": 0.0, "net_ifaces": ["Ethernet"]}


@pytest.mark.skipif(not hasattr(__import__("ctypes"), "WinDLL"), reason="Windows seulement")
def test_lecture_reelle_ne_plante_pas():
    # Sur la vraie machine : pas d'exception, quel que soit le matériel.
    from cachymon.network import read_interfaces
    assert isinstance(disks.list_disks(), list)
    assert isinstance(read_interfaces(), list)
