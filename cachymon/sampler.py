"""CachyMonitor : module sampler (voir cachymonitor.py)."""

from PySide6.QtCore import QThread, Signal
from .config import DEFAULT_INTERVAL_MS
from .debug import debug_exc
from .controllers import read_controllers
from .disks import DiskReader
from .game_windows import WindowsGameReader
from .network import NetReader
from .sensors import make_cpu_reader, read_gpu, read_ram



# ----------------------------------------------------------------------------- #
#  Thread d'échantillonnage (évite de bloquer l'UI avec nvidia-smi)
# ----------------------------------------------------------------------------- #

class Sampler(QThread):
    sampled = Signal(dict)

    def __init__(self):
        super().__init__()
        self._running = True
        self.interval_ms = DEFAULT_INTERVAL_MS
        self._cpu = make_cpu_reader()
        self._game = WindowsGameReader()
        # Disques à lire : remplacés par la fenêtre selon les cartes cochées.
        self.disks = DiskReader()
        self._net = NetReader()
        self.read_net = False        # carte Réseau cochée

    def run(self):
        self._game.start()
        while self._running:
            data = {}
            data.update(self._cpu.sample())
            data.update(read_ram())
            data.update(read_gpu())
            try:
                data["controllers"] = read_controllers()
            except Exception:
                debug_exc("manettes")
                data["controllers"] = []   # une manette exotique ne doit pas tout bloquer

            # Un disque débranché ou une carte réseau exotique ne doit pas figer les mesures.
            try:
                data["disks"] = self.disks.poll()
            except Exception:
                debug_exc("disques")
                data["disks"] = {}
            if self.read_net:
                try:
                    data.update(self._net.sample())
                except Exception:
                    debug_exc("réseau")
            else:
                self._net = NetReader()   # recochée : repart sans vieil écart
            game = self._game.sample()
            if game is not None:
                # Ni RTSS ni PresentMon ne donnent les charges CPU/GPU : les
                # mesures système du tour en cours situent le goulot d'étranglement.
                if game.get("cpu_load") is None:
                    game["cpu_load"] = data.get("cpu_pct")
                if game.get("gpu_load") is None:
                    game["gpu_load"] = data.get("gpu_pct")
            data["game"] = game

            self.sampled.emit(data)
            # sommeil découpé pour réagir vite à l'arrêt / changement d'intervalle
            slept = 0
            while self._running and slept < self.interval_ms:
                self.msleep(50)
                slept += 50

    def stop(self):
        self._running = False
        self._game.stop()
        self.wait(2000)
