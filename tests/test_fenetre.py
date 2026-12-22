"""La fenêtre traite un relevé complet, avec et sans jeu (Qt hors écran).

Garde-fou ajouté après la séparation Windows/Linux : un bouton supprimé était encore
appelé par le panneau « EN JEU », qui plantait dès qu'un jeu était détecté (les FPS et
le nom du jeu ne s'affichaient plus, sans aucun message).
"""
import random

import pytest

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def fenetre(tmp_path_factory):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication
    import cachymonitor
    app = QApplication.instance() or QApplication([])
    # Aucun thread de mesure : on envoie nos propres relevés. Le Sampler démarré par la
    # fenêtre faisait quitter Python avec un code d'erreur (la CI échouait malgré « 149
    # passed »), et son stop() lance PresentMon --terminate_existing_session, qui
    # couperait la session de l'appli installée sur le PC de test.
    mp = pytest.MonkeyPatch()
    mp.setattr(cachymonitor.Sampler, "start", lambda self: None)
    # Réglages dans un fichier à part : jamais ceux du registre.
    ini = str(tmp_path_factory.mktemp("reglages") / "test.ini")
    mp.setattr(cachymonitor, "app_settings", lambda: QSettings(ini, QSettings.IniFormat))
    # Deux faux disques : la fenêtre ne dépend pas de ceux du PC de test.
    mp.setattr(cachymonitor, "list_disks", lambda: [
        {"dev": 1, "key": "SSD_A_1", "name": "SSD A", "size": "1 TB", "ident": "SSD A|1"},
        {"dev": 3, "key": "SSD_B", "name": "SSD B", "size": "512 GB", "ident": "SSD B|"}])
    win = cachymonitor.MainWindow()
    yield win
    win.update_bar.cancel()
    app.processEvents()
    mp.undo()


def _releve(jeu):
    return {"cpu_temp": 50.0, "cpu_freq": 4000, "cpu_pct": 40.0, "cpu_power": 55,
            "gpu_name": "NVIDIA X", "gpu_temp": 60.0, "gpu_power": 170, "gpu_pct": 97.0,
            "ram_pct": 70.0, "ram_used": 11.0, "ram_total": 16.0,
            "vram_total": 12000, "vram_used": 4000, "controllers": [], "game": jeu}


def test_releve_sans_jeu(fenetre):
    fenetre.on_sample(_releve(None))
    assert fenetre.started          # le relevé est allé jusqu'au bout (statut posé)


@pytest.mark.parametrize("n", [5, 700])
def test_releve_avec_jeu_affiche_fps_et_nom(fenetre, n):
    from cachymon.game import game_stats
    echantillons = [(i * 0.1, 120.0 + random.random() * 10, 8.0) for i in range(700)]
    jeu = game_stats(echantillons[:n], True, "Dawnwalker", extra={"source": "PresentMon"})
    fenetre.on_sample(_releve(jeu))
    assert fenetre.game.game.text() == "Dawnwalker"
    assert fenetre.game.s_fps.value.text() not in ("", "—")


def test_retour_au_jeu_absent(fenetre):
    fenetre.on_sample(_releve(None))
    assert fenetre.game.game.text() == ""


def _theme(win, mode):
    from cachymon.theme import THEME_MODES
    win.theme.setCurrentIndex(THEME_MODES.index(mode))


def _jeu():
    from cachymon.game import game_stats
    return game_stats([(i * 0.1, 120.0, 8.0) for i in range(50)], True, "Jeu")


def test_chaque_theme_avec_et_sans_jeu(fenetre):
    from cachymon.theme import THEME_MODES
    for mode in THEME_MODES:
        _theme(fenetre, mode)
        for releve in (_releve(_jeu()), _releve(None)):
            fenetre.on_sample(releve)
            assert fenetre.grab().toImage().pixelColor(2, 2).alpha() == 255, mode


def test_choix_des_cartes(fenetre):
    assert not fenetre.game.ft_graph.isHidden() and not fenetre.controllers.isHidden()
    for box in fenetre.card_boxes.values():
        box.setChecked(False)
    fenetre.on_sample(_releve(_jeu()))
    assert fenetre.cpu.isHidden() and fenetre.game.isHidden()
    for box in fenetre.card_boxes.values():
        box.setChecked(True)
    assert not fenetre.cpu.isHidden() and not fenetre.game.isHidden()


def test_dialogues_opaques_avec_le_theme_claude(fenetre):
    from PySide6.QtWidgets import QMessageBox
    _theme(fenetre, "claude")
    box = QMessageBox(fenetre)
    box.setText("test")
    box.show()
    assert box.grab().toImage().pixelColor(6, 6).alpha() == 255
    box.hide()


def test_anneau_suit_les_petits_ecarts(fenetre):
    jauge = fenetre.vram.gauge
    jauge.set(33.0, "33%", "")
    for i in range(1, 200):
        jauge.set(33.0 + i * 0.033, "", "")
    assert abs(jauge.shown - jauge.percent) <= 0.5


def test_la_fenetre_reprend_sa_taille_apres_les_options(fenetre):
    from PySide6.QtWidgets import QApplication

    def attendre():
        for _ in range(5):
            QApplication.processEvents()

    fenetre.opt_button.setChecked(False)
    fenetre.show()
    attendre()
    fenetre.resize(560, fenetre.minimumSizeHint().height() + 10)
    attendre()
    depart = fenetre.height()
    fenetre.opt_button.setChecked(True)
    fenetre.look_button.setChecked(True)
    attendre()
    assert fenetre.height() > depart
    fenetre.look_button.setChecked(False)
    fenetre.opt_button.setChecked(False)
    attendre()
    assert fenetre.height() == depart
    fenetre.hide()


def test_ancien_mode_compact_revient_a_la_taille_normale(fenetre):
    """Mode retiré après la 1.9.0 : sa petite fenêtre enregistrée ne doit pas rester."""
    import cachymonitor
    s = cachymonitor.app_settings()
    fenetre.resize(440, 500)
    s.setValue("geometry", fenetre.saveGeometry())
    s.setValue("base_height", 500)
    s.setValue("compact", True)
    fenetre._load_settings()
    mini = fenetre.minimumSizeHint()      # les polices du mode hors écran peuvent l'élargir
    assert fenetre._base_height == 720 and fenetre.height() >= 720
    assert fenetre.width() == max(560, mini.width())
    zone = fenetre.screen().availableGeometry()      # recentrée : le haut reste visible
    place = fenetre.geometry()       # sans la bordure (2 px de plus en mode hors écran)
    assert place.x() >= zone.x() and place.y() >= zone.y()
    assert not fenetre.game.ft_graph.isHidden() and not fenetre.controllers.isHidden()
    fenetre._save_settings()
    assert not s.contains("compact")


def test_nouvelles_cartes_decochees_par_defaut():
    # La fenêtre d'un utilisateur ne change pas à la mise à jour.
    import cachymonitor
    for key in ("cores", "network", "disk_SSD_A_1", "disk_SSD_B"):
        assert not cachymonitor.card_default(key), key
    assert cachymonitor.card_default("cpu")


def test_cartes_disques_reseau_et_coeurs(fenetre):
    for key in ("cores", "network", "disk_SSD_A_1", "disk_SSD_B"):
        fenetre.card_boxes[key].setChecked(True)
    # Le thread de mesure ne lit que les disques cochés, et le réseau s'il est coché.
    assert [d["dev"] for d in fenetre.sampler.disks.disks] == [1, 3] and fenetre.sampler.read_net
    releve = _releve(None)
    releve.update({
        "cpu_cores": [10.0, 90.0, 99.0, 0.0],
        "net_down": 2_500_000.0, "net_up": 12_000.0, "net_ifaces": ["Ethernet"],
        "disks": {1: {"read": 3e6, "write": None, "temp": 41.0, "used": 400 * 2**30,
                      "total": 1000 * 2**30, "mounts": ["C"], "present": True},
                  3: {"read": None, "write": None, "temp": None, "used": 0, "total": 0,
                      "mounts": [], "present": True}}})
    fenetre.on_sample(releve)
    a = fenetre.disk_cards["disk_SSD_A_1"].gauge
    assert a.big == "40%" and "41°C" in a.sub and "3.0" in a.sub
    assert fenetre.disk_cards["disk_SSD_B"].gauge.big == "—"       # aucune lettre
    assert fenetre.network.down.value.text().startswith("2.5")
    assert fenetre.cores.hw.text().startswith("4")
    assert not fenetre.disk_cards["disk_SSD_A_1"].hw.isHidden()   # toutes titrées « Disque »
    fenetre.on_sample({**releve, "disks": {1: {"present": False}}})
    from cachymon.i18n import tr
    assert fenetre.disk_cards["disk_SSD_A_1"].gauge.sub == tr("Disconnected")
    fenetre.card_boxes["disk_SSD_B"].setChecked(False)
    fenetre.card_boxes["network"].setChecked(False)
    assert [d["dev"] for d in fenetre.sampler.disks.disks] == [1] and not fenetre.sampler.read_net
    assert fenetre.disk_cards["disk_SSD_B"].isHidden()
