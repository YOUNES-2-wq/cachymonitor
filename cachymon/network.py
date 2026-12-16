"""CachyMonitor : module network (voir cachymonitor.py).

Débit réseau des cartes physiques, lu par GetIfTable2 (iphlpapi), sans droits
administrateur.
"""

import ctypes
import time
from ctypes import wintypes

# Drapeaux InterfaceAndOperStatusFlags de MIB_IF_ROW2.
HARDWARE_INTERFACE = 0x01
FILTER_INTERFACE = 0x02
CONNECTOR_PRESENT = 0x04
IF_OPER_STATUS_UP = 1


class _Guid(ctypes.Structure):
    _fields_ = [("data", ctypes.c_ubyte * 16)]


class MIB_IF_ROW2(ctypes.Structure):
    _fields_ = [
        ("InterfaceLuid", ctypes.c_uint64), ("InterfaceIndex", wintypes.ULONG),
        ("InterfaceGuid", _Guid), ("Alias", wintypes.WCHAR * 257),
        ("Description", wintypes.WCHAR * 257), ("PhysicalAddressLength", wintypes.ULONG),
        ("PhysicalAddress", ctypes.c_ubyte * 32),
        ("PermanentPhysicalAddress", ctypes.c_ubyte * 32),
        ("Mtu", wintypes.ULONG), ("Type", wintypes.ULONG), ("TunnelType", ctypes.c_int),
        ("MediaType", ctypes.c_int), ("PhysicalMediumType", ctypes.c_int),
        ("AccessType", ctypes.c_int), ("DirectionType", ctypes.c_int),
        ("Flags", ctypes.c_ubyte), ("OperStatus", ctypes.c_int),
        ("AdminStatus", ctypes.c_int), ("MediaConnectState", ctypes.c_int),
        ("NetworkGuid", _Guid), ("ConnectionType", ctypes.c_int),
        ("TransmitLinkSpeed", ctypes.c_uint64), ("ReceiveLinkSpeed", ctypes.c_uint64),
        ("InOctets", ctypes.c_uint64), ("InUcastPkts", ctypes.c_uint64),
        ("InNUcastPkts", ctypes.c_uint64), ("InDiscards", ctypes.c_uint64),
        ("InErrors", ctypes.c_uint64), ("InUnknownProtos", ctypes.c_uint64),
        ("InUcastOctets", ctypes.c_uint64), ("InMulticastOctets", ctypes.c_uint64),
        ("InBroadcastOctets", ctypes.c_uint64), ("OutOctets", ctypes.c_uint64),
        ("OutUcastPkts", ctypes.c_uint64), ("OutNUcastPkts", ctypes.c_uint64),
        ("OutDiscards", ctypes.c_uint64), ("OutErrors", ctypes.c_uint64),
        ("OutUcastOctets", ctypes.c_uint64), ("OutMulticastOctets", ctypes.c_uint64),
        ("OutBroadcastOctets", ctypes.c_uint64), ("OutQLen", ctypes.c_uint64),
    ]


class _MibIfTable2(ctypes.Structure):
    _fields_ = [("NumEntries", wintypes.ULONG), ("Table", MIB_IF_ROW2 * 1)]


_iphlp = None


def _iphlpapi():
    global _iphlp
    if _iphlp is None:
        lib = ctypes.WinDLL("iphlpapi")
        lib.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.POINTER(_MibIfTable2))]
        lib.GetIfTable2.restype = wintypes.ULONG
        lib.FreeMibTable.argtypes = [ctypes.c_void_p]
        lib.FreeMibTable.restype = None
        _iphlp = lib
    return _iphlp


def is_physical(flags):
    """Carte physique (Ethernet, Wi-Fi, clé USB) : un connecteur, du matériel, et pas
    un des filtres (WFP, QoS…) que Windows empile dessus avec les mêmes compteurs.
    Écarte loopback, tunnels, VPN, Hyper-V (vEthernet), VMware, VirtualBox : sinon
    un même transfert serait compté plusieurs fois."""
    return (flags & HARDWARE_INTERFACE and flags & CONNECTOR_PRESENT
            and not flags & FILTER_INTERFACE)


def read_interfaces():
    """[(nom, connectée, octets reçus, octets envoyés)] des cartes physiques."""
    lib = _iphlpapi()
    table = ctypes.POINTER(_MibIfTable2)()
    if lib.GetIfTable2(ctypes.byref(table)) != 0:
        return []
    try:
        rows = ctypes.cast(ctypes.addressof(table.contents.Table), ctypes.POINTER(MIB_IF_ROW2))
        out = []
        for i in range(table.contents.NumEntries):
            r = rows[i]
            if is_physical(r.Flags):
                out.append((r.Alias, r.OperStatus == IF_OPER_STATUS_UP,
                            r.InOctets, r.OutOctets))
        return out
    finally:
        lib.FreeMibTable(table)


class NetReader:
    """Débit réseau total (réception / envoi, octets/s) des cartes physiques."""

    def __init__(self, read=read_interfaces):
        self._read = read
        self._prev = None   # (instant, {carte: (octets reçus, octets envoyés)})

    def sample(self, now=None):
        now = time.monotonic() if now is None else now
        cards = self._read()
        counters = {c[0]: (c[2], c[3]) for c in cards}
        names = [c[0] for c in cards if c[1]]       # seulement les cartes connectées
        prev, self._prev = self._prev, (now, counters)
        if prev is None or now <= prev[0]:
            return {"net_down": None, "net_up": None, "net_ifaces": names}
        dt = now - prev[0]
        # Écart carte par carte : une carte branchée en cours de route n'ajoute pas
        # d'un coup tous ses compteurs ; max(0, …) : un compteur remis à zéro ne
        # donne pas un débit négatif.
        down = up = 0
        for name, (rx, tx) in counters.items():
            if name in prev[1]:
                down += max(0, rx - prev[1][name][0])
                up += max(0, tx - prev[1][name][1])
        return {"net_down": down / dt, "net_up": up / dt, "net_ifaces": names}
