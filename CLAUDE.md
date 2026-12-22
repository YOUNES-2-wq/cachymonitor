# CachyMonitor Windows — notes pour Claude

Moniteur système gaming (Python + PySide6) pour **Windows 11 uniquement**. Dépôt issu de la
séparation (21/11/2026) du projet CachyMonitor : la version Linux vit dans
https://github.com/YOUNES-2-wq/cachymonitor-linux (dépôt séparé, aucun code Linux ici, et
aucun code Windows là-bas). Ce dépôt ne mentionne Linux que par un lien dans le README.
`APP_VERSION` (dans `cachymonitor.py`) est la seule source du numéro de version (le build
Windows la lit).

## Organisation du code
`cachymonitor.py` ne garde que le point d'entrée : `APP_VERSION`, `MainWindow`, `main()`.
Le reste vit dans `cachymon/` : `config` (constantes, `APP_ROOT`), `i18n` (TRANSLATIONS,
`tr`), `theme`, `sensors` (CPU, RAM, GPU), `controllers` (XInput + HID), `winshm` (mémoire
partagée Afterburner/RTSS), `winapi` (liaisons ctypes), `pawnio`, `elevation`, `game`
(statistiques + goulot), `game_windows` (RTSS, PresentMon), `disks`, `network`, `sampler`, `widgets`, `titlebar`, `debug`, `updater` + `updatebar`
(mise à jour intégrée, voir plus bas).
Pièges : une globale réécrite (`global X`) doit rester dans le module qui la définit, et
`PRESENTMON_STATE` se lit par `presentmon_state()` (dans `game_windows`), jamais par
`from ... import PRESENTMON_STATE`.

## Apparence (1.8.0, portée de la version Linux le 25/11/2026)
- 22 thèmes dans `theme.py`, chaque rôle présent dans chaque palette (`tests/test_themes.py`).
  « windows » suit la couleur d'accent (bleu si grise). Barre de titre teintée (`titlebar.py`).
- Thème Claude en verre : la règle `QWidget { background: transparent }` impose les règles
  opaques `QDialog`, `QMenu`, `QToolTip`. Fenêtre transparente de Linux **non portée** (choix).
- Réglages d'apparence repliés (bouton « Apparence ») pour limiter la hauteur de la fenêtre.
- **Mode compact supprimé** le 22/12/2026 (choix de Younes : il cachait la carte manette et le
  graphe, et on croyait la manette non reconnue). Ne pas le remettre. L'ancien réglage `compact`
  est lu une fois (`_leave_compact_size` : taille normale, recentrée) puis effacé. Limite connue
  (revue du 22/12/2026) : sur un petit écran (1080p à 125 %), la fenêtre par défaut (951 px de
  haut au minimum) dépasse ; il faut décocher des cartes, à résoudre plus tard.
  Release v1.9.1 publiée le 22/12/2026 (SHA256 108A8A46...9F5650), testée installée par Younes
  (eFootball sans Afterburner).
- Reste : fenêtre plus haute que 1080 px avec les Options ouvertes (déjà vrai en 1.7.1) ;
  sans PawnIO ni Afterburner, en administrateur, le repli ACPI peut afficher une température
  CPU fausse (17 °C vu le 25/11/2026).

- Coût du fond animé mesuré sous Windows (25/11/2026, hors jeu, fenêtre visible) : environ
  16 % d'un cœur ; 0 % figé. Mesurer avec un relevé SANS jeu, sinon le mode calme le fige.

## Contrôles avant une release
- `ruff check .` (réglages dans `pyproject.toml`) et `python -m pytest -q` : doivent passer.
  Les tests (`tests/`) couvrent les calculs purs (FPS, lows, batterie Sony, couleurs,
  traductions) et PawnIO/élévation ; la CI GitHub (`.github/workflows/tests.yml`, sous
  Windows) les lance.
- `tests/conftest.py` isole le journal de débogage (fixture `journal_isole`) : aucun test
  n'écrit dans le vrai `%LOCALAPPDATA%\CachyMonitor\debug.log`.
- Option `--debug` (ou `CACHYMONITOR_DEBUG=1`) : écrit les erreurs normalement avalées dans
  `%LOCALAPPDATA%\CachyMonitor\debug.log`. À demander aux testeurs Radeon/Intel avec la
  sortie de `scripts/test_afterburner.py`.

## Avec qui on travaille
Younes (GitHub `YOUNES-2-wq`) : gamer, **pas développeur**. Toujours répondre
**en français**, expliquer simplement, demander avant les actions publiques.

## Distribution
- **winget** `YOUNES-2-wq.CachyMonitor` — **1.7.1 fusionnée** (#485890, 21/11/2026) ; **1.8.0 fusionnée** le
  25/11/2026 : [#489236](https://github.com/microsoft/winget-pkgs/pull/489236) ; **1.9.0 fusionnée** le 16/12/2026 :
  [#508255](https://github.com/microsoft/winget-pkgs/pull/508255) ; **1.9.1 soumise** le 22/12/2026 :
  [#514708](https://github.com/microsoft/winget-pkgs/pull/514708), en attente (deux installateurs,
  `Scope: user` et `Scope: machine` avec `/ALLUSERS`). Manifestes dans `packaging/winget/manifests`,
  procédure dans `packaging/winget/README.md`. Pour la version suivante : PARTIR du manifeste
  publié (`gh api repos/microsoft/winget-pkgs/contents/manifests/y/YOUNES-2-wq/CachyMonitor/<v>/...`),
  changer version/URL/SHA256/ReleaseDate/ReleaseNotes, `winget validate`, puis
  `wingetcreate submit --token "$(gh auth token)" packaging/winget/manifests`.
- **Installateur Windows** : `packaging/windows/build.ps1` (PyInstaller en `--onedir`,
  puis Inno Setup). Le mode `--onefile` a été abandonné en 1.4.1 : son bootloader
  auto-extractible déclenchait des faux positifs antivirus heuristiques.
- La release GitHub v1.4.0 n'est volontairement **pas** marquée « latest » : elle n'a pas
  d'installateur Windows, et le README renvoie vers `releases/latest` pour le `.exe`.

## Matériel de test (le seul vérifié)
Ryzen 5 5600 + RTX 3060 ; Windows 11 Pro 24H2 avec MSI Afterburner + RTSS. Manette : **DualSense (PS5)**, appairée en Bluetooth, câble USB-C possible.

## Manettes sous Windows (fait le 2026-10-02, 1.4.1)
La carte **MANETTE** fonctionne maintenant sur les deux OS. Sous Windows, deux sources :
XInput (`xinput1_4.dll`) pour les manettes Xbox, et HID brut (`setupapi` + `hid.dll`)
pour les manettes Sony, que Windows n'expose pas en XInput.

Trois pièges que seul le matériel a révélés, à ne pas réintroduire :
1. **Le bus ne se déduit pas du rapport.** En Bluetooth, la DualSense n'envoie d'elle-même
   qu'un rapport réduit portant le même identifiant `0x01` qu'en USB, et Windows complète
   toujours la lecture à la taille maximale déclarée : ni l'identifiant ni la longueur ne
   renseignent. Le chemin du périphérique, lui, est sans ambiguïté.
2. **En Bluetooth**, la batterie n'est que dans le rapport complet, qu'il faut *réclamer*
   (`HidD_GetInputReport` 0x31). Lire le rapport de calibration 0x05, l'astuce connue sur
   DualShock 4, ne fait PAS basculer la DualSense.
3. **En USB**, la manette refuse `GET_REPORT` (erreur 31) mais diffuse ses rapports en
   continu : lecture du flux en second recours, en asynchrone pour qu'une manette
   silencieuse ne fige pas le thread de mesure.

Vérifié sur la DualSense : Bluetooth 95 % en décharge, câble 100 % (la manette se déclare
pleine dès que son circuit de charge a fini).
`scripts/test_controllers.py` montre l'énumération, le rapport brut et le décodage.

**Non testé, faute de matériel** : DualShock 4, et les manettes Xbox via XInput. Le README
le dit explicitement — ne jamais le présenter comme testé.

## PresentMon sous Windows (1.5.0, 08/11/2026)
FPS sans Afterburner : `PresentMonGameReader` lance PresentMon 2.6.0 (Intel, MIT) en
sous-processus et lit son CSV sur stdout. `WindowsGameReader` montre PresentMon s'il
mesure en direct, sinon RivaTuner (ordre inversé en 1.6.0 ; 1.5.x : RivaTuner d'abord,
test `tests/test_priorite_windows.py`). Plan complet de sortie d'Afterburner : 1.5.1
fréquence CPU + NVML, 1.6.0 priorité inversée, 1.7.0 PawnIO (fait, voir plus bas),
2.0.0 retrait d'Afterburner — une étape par version, testée sur le PC de Younes.

Pièges vérifiés, à ne pas réintroduire :
1. **Afterburner ne publie « Framerate » que pour la fenêtre au premier plan** (FLT_MAX
   ou 0 sinon) : c'est pour ça que PresentMon prend le relais quand on clique ailleurs.
2. **Choix du jeu** : seulement la fenêtre au premier plan qui couvre tout son écran, hors
   `PRESENTMON_IGNORE`. Le mode de présentation « Hardware » ne suffit pas : un navigateur
   (Zen) y passe parfois et était pris pour un jeu.
3. **Lire le flux jusqu'au bout, même à l'arrêt** : un tuyau qu'on cesse de vider bloque
   PresentMon, qui ne quitte plus (5 s puis arrêt forcé).
4. stderr fusionné dans stdout (un seul tuyau, pas de blocage) ; images de plus d'une
   seconde écartées (jeu en pause, sinon fausse saccade).
5. Sans élévation, le compte doit être dans le groupe S-1-5-32-559 (case « perfgroup »
   de l'installateur), sinon « access denied ».
6. Tester à côté de l'appli installée : changer `PRESENTMON_SESSION`, sinon
   `--stop_existing_session` coupe la session de l'appli.

`build.ps1` télécharge PresentMon et vérifie SHA256 + signature Intel. Sur le PC de
Younes, `python` n'est que l'alias du Microsoft Store : le vrai est `py`. Avant le build :
`function global:python { & py @args }`.

## Fréquence CPU et NVML sous Windows (1.5.1, 14/11/2026)
- Fréquence CPU réelle sans Afterburner : `_PdhCpuFreq` lit le compteur PDH
  « % Processor Performance » (`PdhAddEnglishCounterW`, `PDH_FMT_NOCAP100`) multiplié
  par la fréquence de base. psutil ne donne que la base, figée. Afterburner en secours.
- GPU NVIDIA : NVML d'abord, chargé par chemin complet `System32\nvml.dll` (contre le
  détournement de DLL), `nvidia-smi` en secours. Premier appel ~1,3 s (init), puis ~0 ms.
- VRAM par `nvmlDeviceGetMemoryInfo_v2` (identique à nvidia-smi ; la v1 compte en plus
  la mémoire réservée par le pilote), repli v1..
- Validé sur le PC de Younes, avec et sans Afterburner. Seules la température et la
  conso CPU dépendent encore d'Afterburner (étape 1.7.0).

## Température et conso CPU par PawnIO (1.7.0, 17/11/2026)
- `cachymon/pawnio.py` : pilote PawnIO (namazso, signé Microsoft) + module officiel
  `AMDFamily17.bin` (PawnIO.Modules 0.2.11, LGPL 2.1). Lecture seule : Tctl par SMN
  0x59800, énergie paquet par MSR 0xC001029B (unité 0xC0010299). Mutex `Global\Access_PCI`
  partagé avec Afterburner/HWiNFO/LHM. Prioritaire sur Afterburner dans `WindowsCpuReader`.
- **Le pilote refuse tout process non élevé** (0x80070005). Choix de Younes : l'appli
  entière en admin. `cachymon/elevation.py` relance par ShellExecute « runas » avant Qt,
  seulement si TOUT est réuni (`should_elevate`) : case « Température CPU par PawnIO » des
  Options cochée (`pawnio_admin` dans QSettings, **décochée par défaut** : sinon tout
  possesseur de FanControl/LHM aurait l'UAC après une mise à jour winget), PawnIO + bon
  module + CPU AMD (`elevation_blocker()`, raison affichée en infobulle de la case grisée),
  exe dans **Program Files** (choix de Younes après la revue : depuis un dossier
  modifiable sans droits, un programme ordinaire pourrait remplacer un fichier et
  profiter du « Oui » à l'UAC ; pour la même raison, **jamais de relance depuis les
  sources**), compte admin à jeton restreint (`token_elevation_type()`, jamais sur un
  compte standard : la case est alors grisée avec la raison). Refus de l'UAC =
  comportement 1.6.0. `program_files()` et `elevation_blocker()` ne gardent en cache qu'une réponse définitive
  (registre du processeur, Program Files ou jeton illisibles = échec passager, réessayé :
  jamais gardé comme « pas un Ryzen » ni « driver introuvable »).
  `--elevated` empêche toute boucle ; `CACHYMONITOR_NO_ELEVATE=1` désactive.
- Code élevé : **jamais de variable d'environnement pour un chemin de sécurité** (un
  programme ordinaire peut les redéfinir dans HKCU\Environment). Program Files vient de
  HKLM (`program_files()`, ProgramFilesDir). DLL par chemin complet (InstallLocation, sinon
  Program Files\PawnIO), refusée hors de Program Files, dépendances limitées à son dossier
  + System32 (`winmode`). Module vérifié par SHA256 (`MODULE_AMD_SHA256`) avant l'UAC et
  avant chargement. Changer de version de modules = changer l'empreinte dans `pawnio.py`
  ET dans `build.ps1` (le build compare les deux et s'arrête s'ils divergent).
- Tctl : plage -49 °C par le bit RANGE_SEL **ou** les deux bits TJ_SEL (comme k10temp).
  Verrou `Global\Access_PCI` obligatoire (sinon PawnIO désactivé) ; verrou occupé ou
  lecture ratée = dernière valeur gardée 5 s ; au-delà, Afterburner prend le relais (mais
  pas les replis lents par PowerShell). Conso : même règle (seul le tout premier relevé,
  qui amorce le compteur d'énergie, vient d'Afterburner). Un échec de l'unité d'énergie
  ne coupe jamais la température. Un seul essai d'ouverture par session (voir « Échecs »).
- `CACHYMONITOR_DEBUG` ne passe pas l'UAC : `relaunch_command` le convertit en `--debug`.
- **Arguments de la ligne de commande** : la relance ne transmet que `--debug`
  (`relaunch_command`), et un process durci ne donne aucun argument à Qt
  (`qt_arguments()`) : Qt lit `-platformpluginpath`, `-plugin`... comme des chemins de
  DLL (revue finale du 17/11/2026 : n'importe quel programme pouvait lancer l'appli
  avec ces options et profiter du « Oui » à l'UAC). Tout nouvel argument transmis à la
  copie élevée doit être sur cette liste blanche.
- **Process durci** (`elevation.harden_environment()`, avant Qt, appelé seulement si
  `__name__ == "__main__"` : un import par les tests ne durcit rien) : s'applique si le
  process ouvrira PawnIO (`will_open_pawnio()` : copie relancée `--elevated` ET admin
  = `elevated_copy()`, ou admin lancé par l'utilisateur avec la case cochée, lue sans
  Qt par `pawnio.setting_in_registry()`, **et rien qui l'empêche** :
  `elevation_blocker()` exige aussi, pour l'exe, **le dossier exact où notre
  installateur l'a posé** (`pawnio.installed_here` : `InstallLocation` de la clé
  Uninstall de l'AppId dans HKLM, sous Program Files ; un sous-dossier de Program Files
  laissé modifiable par un autre logiciel ne suffit pas) ; les sources restent
  permises en admin, pour les tests). Admin lancé alors qu'une copie admin tourne
  (`DUPLICATE_ADMIN`, posé par `hold_admin_instance` si `ADMIN_MUTEX` existait déjà) :
  message « déjà lancé », compteur de plantages remis à 0, pas de seconde copie sur PawnIO. Puis `pawnio.mark_env_hardened()`. **PawnIO
  n'est ouvert que si `env_hardened()`** (condition de `_open`) : cocher la case en
  cours de session dans un admin non durci = « au prochain démarrage ». Un admin sans
  la case garde son environnement, comme en 1.6.0. **Exception** : une copie relancée
  (`elevated_copy()`) est toujours nettoyée et ne donne aucun argument à Qt, même si PawnIO
  est finalement refusé (registre illisible...) : elle tourne en administrateur ; seul le
  drapeau `env_hardened()` (condition d'ouverture de PawnIO) reste réservé à `will_open_pawnio()`.
  En administrateur, `find_presentmon()` ignore `CACHYMONITOR_PRESENTMON`.
  Raison : un process élevé hérite des variables de HKCU\Environment, modifiables par
  n'importe quel programme (QT_PLUGIN_PATH ferait charger une DLL en admin).
  `safe_environment()` = **liste blanche** : quelques textes inoffensifs (LANG,
  USERNAME, CACHYMONITOR_DEBUG..., et les réglages de taille d'affichage de Qt :
  QT_SCALE_FACTOR, QT_FONT_DPI...) ; **pas** les variables du lanceur PyInstaller
  (_PYI*, _MEI*). SystemRoot/windir, PATH (dossiers de Windows seulement), PSModulePath,
  ComSpec, USERPROFILE (via userenv, pas l'environnement), ProgramFiles, ProgramData,
  ALLUSERSPROFILE, CommonProgramFiles, ProgramFiles(x86) (lus dans HKLM,
  `_system_folders`) sont recalculés ; **pas** LOCALAPPDATA/APPDATA (dossiers de
  l'utilisateur, piégeables par un lien). TEMP = `Windows\SystemTemp` si on peut y
  écrire (`_writable_dir`), sinon `Windows\Temp`. QT_PLUGIN_PATH, QML2_IMPORT_PATH et
  `_MEIPASS` en tête du PATH (ce que pose le hook `pyi_rth_pyside6`) sont refaits depuis
  le dossier de l'appli. Le **dossier courant devient System32** (un programme lancé par
  son seul nom y est cherché avant le PATH). Vérifié le 17/11/2026 : l'exe ignore
  PYTHONPATH, et le lanceur de PyInstaller 6.22 (onedir) ignore _PYI_APPLICATION_HOME_DIR,
  _MEIPASS2, _PYI_ARCHIVE_FILE, _PYI_PARENT_PROCESS_LEVEL venus de l'extérieur (à
  revérifier si PyInstaller change de version majeure). Tout nouveau code qui lit une
  variable d'environnement doit en tenir compte.
- **Journal de débogage en admin** (tout admin, `debug.log_path`) : jamais de fichier
  (le dossier de l'utilisateur ne doit pas être écrit avec les droits administrateur) ;
  console s'il y en a une. L'exe n'en a pas : message au démarrage, `debug.unavailable()`.
  Sans admin : `%LOCALAPPDATA%`.
- **Plantage de la copie élevée** : `pawnio_relaunch_pending` (+1 avant chaque relance,
  remis à 0 par `confirm_elevated_start()` dès la première tentative d'ouverture de
  PawnIO jouée, sa première lecture comprise : `PAWNIO.tried()` dans `on_sample` ; ou à
  une fermeture normale, `aboutToQuit`, branché avant la fenêtre ; ou si la case est
  décochée avant). À `MAX_PENDING` = 2 : pas de nouvelle UAC, case décochée, message.
  Chaque confirmation retire **une** relance (une fois par process). Fin de session
  Windows (`commitDataRequest`) = pas un plantage non plus.
- **Une seule copie admin à la fois** : `ADMIN_MUTEX`, pris dès l'import par tout process
  durci (`hold_admin_instance()`) et gardé jusqu'à sa fermeture. Un lancement qui le voit
  (`_mutex_exists` : « accès refusé » = il existe, tenu par un process élevé) rend `BUSY`
  **avant** `should_elevate()` (ni seconde UAC, ni compteur touché) et `main()` affiche
  « déjà lancé ». Un double-clic pendant l'invite UAC peut en montrer une seconde ; la
  seconde copie élevée trouve le verrou pris (`DUPLICATE_ADMIN`) et se ferme avec le même
  message. Simplifié le 18/11/2026 : plus de `LAUNCHING_MUTEX`, de liste des process, de
  vérification de session ni d'élévation (les revues y trouvaient toujours des cas limites).
- **Liaisons ctypes de pawnio.py et elevation.py** : une seule par DLL, en cache, tous
  les types déclarés (bug n°3 ; les modules plus anciens, manettes, FPS, Afterburner,
  ont leurs propres liaisons). Elles vivent dans `cachymon/winapi.py` (aucune règle de
  sécurité, n'importe rien de l'appli) :
  `winapi.kernel32_api()` (verrous, dossiers système), `winapi.advapi32_api()`,
  `winapi.shell32_api()` (IsUserAnAdmin, ShellExecuteExW avec `winapi.ShellExecuteInfo`),
  `elevation._userenv_api()`.
  Seul appel à CreateMutexW : `winapi.create_mutex()` (`shared=True` pour
  `Global\Access_PCI` : accès complet à « Tout le monde », comme LibreHardwareMonitor,
  sinon créé en admin il fermerait l'accès aux autres outils). `winapi.hklm()` pour HKLM,
  `winapi.process_token()`, `winapi.cache_known` (garde une valeur lue, None = échec
  passager) et `winapi.cache_final` (la fonction rend `(valeur, définitive)` ;
  `elevation_blocker` l'utilise). Les règles (`is_admin`, `program_files`,
  `protected_folder`, `installed_here`...) restent dans `pawnio.py`. Les tests qui
  simulent ces liaisons patchent `winapi`, pas `pawnio`.
- **Échecs** (simplifié le 18/11/2026, choix de Younes) : **un seul essai d'ouverture par
  session**, aucun nouvel essai, aucun comptage sur plusieurs démarrages, aucune demande
  fenêtre/mesure (cocher ou décocher en cours de session prend effet au prochain
  lancement, la fenêtre le dit). Le pilote n'est touché que par le thread de mesure sous
  `_lock`. Une seule cause, `PawnIoCpu._failure`, posée par `_fail()` **avant** `_state`
  (la fenêtre lit les deux sans verrou) ; `failure_reason()` la rend quand l'ouverture a
  échoué. Durables (la case est décochée avec un message, `PAWNIO_FAILURE_MESSAGES`) :
  `UNSUPPORTED` (module refuse le processeur), `BAD_MODULE` (absent, illisible ou mauvaise
  empreinte), `MISSING_DRIVER` (PawnIOLib.dll introuvable), `DRIVER_REFUSED` (pawnio_load en
  erreur, DLL non chargeable ou sans une fonction : pilote trop ancien). Passagères
  (`PawnIoCpu.TRANSIENT` : la case reste, un message d'information, Afterburner reprend) :
  `PCI_BUSY` (verrou Global\Access_PCI d'un autre logiciel refusé) et `NO_RESPONSE`
  (exception à l'ouverture, pilote pas prêt). Registre du processeur muet : PawnIO
  simplement pas ouvert cette fois, sans message. `MainWindow._check_pawnio_started` juge
  une seule fois, après `PAWNIO.tried()`, et seulement dans un process durci ; la
  décision est testée sans Qt dans `tests/test_pawnio.py`. Message jamais dans `on_sample`
  (`QTimer.singleShot(0)` : boîte modale = relevés traités à rebours).
- **Case PawnIO des Options** : calculée (registre, empreinte du module, jeton) seulement
  Options ouvertes (`_pawnio_retext` ne pose que le texte tant que `options.isHidden()`),
  réévaluée à chaque ouverture. Jeton illisible (type 0) : raison neutre « impossible de
  vérifier », jamais « pas administrateur » ; `token_elevation_type()` et `cpu_is_ryzen()` ne
  gardent en cache qu'un résultat lu (décorateur `winapi.cache_known`, avec
  `cache_clear`). PawnIO n'est ouvert que si la case est cochée, en admin, durci,
  sur un Ryzen (AMD famille 17h à 1Ah, `ryzen_cpu()`, même règle dans le .iss).
- **PawnIO_setup refuse d'installer par-dessus une version existante** (« Please uninstall
  it first », lu dans le binaire 2.2.0 ; options : `-install -uninstall -silent
  -unrestricted -debuginfo`). Pilote trop ancien : message « le désinstaller dans les
  paramètres de Windows puis installer la dernière version depuis pawnio.eu ».
- Tester PawnIO depuis les sources : copier `AMDFamily17.bin` (et `PresentMon.exe`) à la
  racine du dépôt (gitignorés), puis lancer `pyw cachymonitor.py` depuis un **terminal
  administrateur** avec la case cochée (pas de relance automatique depuis les sources).
- Installateur : tâche « pawnio » décochée, seulement sur AMD, en installation « pour tous
  les utilisateurs », sans PawnIO déjà présent (même ancien : on ne désinstalle pas le
  pilote d'un autre logiciel). Installé dans `CurStepChanged(ssPostInstall)` ([Code],
  pas [Run]) : dossier vérifié (`AppInProgramFiles`, sinon message
  `PawnIONotProgramFiles`), `ExtractTemporaryFile` puis `PawnIO_setup.exe -install
  -silent` (2.2.0, SHA256 + signature namazso vérifiées par build.ps1) ; code de sortie
  (0, 3010, 1641 = succès) et présence de la DLL vérifiés, échec = message
  (`PawnIOFailed`, supprimable en silencieux). Fait aussi en silencieux si on le demande
  (`/TASKS=pawnio`). winget (silencieux) ne l'installe pas : README renvoie à
  `winget install namazso.PawnIO` et `--scope machine`.
- Bouton « À propos » dans les Options (1.7.0) : version, auteur, lien GitHub (non
  cliquable en mode admin, pour ne pas ouvrir le navigateur en admin), système, Python,
  Qt, mode admin.
- Validé sur le PC de Younes (build d'avant les revues 13 à 20) : identique à Afterburner
  (0,1 °C, ~1 W), avec et sans Afterburner, eFootball (anti-triche) OK. **Intel non pris
  en charge** (module IntelMSR jamais essayé, pas de matériel).

## Mise à jour intégrée (1.7.1, release GitHub publiée le 21/11/2026)
- `cachymon/updater.py` (sans Qt, testé) : API GitHub `releases/latest`, ignore brouillons et
  préversions ; l'installateur `CachyMonitor-Setup-X.Y.Z.exe` n'est jugé installable que
  s'il vient de https://github.com et que GitHub publie son `digest` sha256 (comparé au
  téléchargement, sinon fichier effacé). Lancement par ShellExecute (UAC possible si
  installé pour tous) avec `/SILENT /SP- /NOCANCEL /CLOSEAPPLICATIONS /RELAUNCH=1` ;
  `CachyMonitor.iss` relance l'appli (`RelaunchRequested`, `runasoriginaluser`).
- `cachymon/updatebar.py` : barre cachée sauf nouveauté, threads `daemon` (jamais de QThread
  qui survit à la fenêtre). **En administrateur** : pas d'installation ni de navigateur sauf
  process durci (`can_install_here`), sinon la barre demande de relancer sans admin ;
  depuis les sources : bouton vers la page de la release.
- Case « Rechercher les mises à jour au démarrage » cochée par défaut (choix de Younes,
  dit dans les deux README). « × » retient la version écartée (`update_skipped`).
- Jamais testé de bout en bout (rien à installer tant que la 1.7.1 n'existe pas) : à faire
  à la première release qui l'inclut, depuis une 1.7.0 installée... qui n'a PAS la barre :
  tester d'abord 1.7.1 -> 1.7.2.

## Cartes Cœurs CPU, Réseau, Disques (1.9.0, portées de la Linux 1.7.0 le 16/12/2026)
- Release v1.9.0 publiée le 16/12/2026 (SHA256 905118E6...65E8C4). **Barre de mise à jour
  testée de bout en bout pour la première fois** : 1.8.0 installée -> 1.9.0, réussi chez Younes.
- Toutes **décochées par défaut** (`OFF_BY_DEFAULT`, `card_default()`, choix de Younes : la
  fenêtre ne change pas à la mise à jour). Cases dans Options > Apparence : ligne Cartes
  (`CARD_LABELS`) et ligne Disques (une case par disque, clé `show_disk_<modèle_série>`).
- `cachymon/disks.py` : DeviceIoControl **sans droits admin**, disque ouvert avec l'accès 0
  (rien n'est lu sur le disque). Liste au démarrage seulement (`list_disks`, disques de
  taille 0 écartés : lecteur de cartes vide). Lettre -> disque par
  IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS ; débits par `psutil.disk_io_counters(perdisk=True)` ;
  température par StorageDeviceTemperatureProperty (NVMe oui ; SATA et boîtier USB JMicron
  non, sans admin, sur le PC de Younes).
- Pièges corrigés après revue : Windows **redonne le numéro PhysicalDriveN** d'un disque
  débranché au suivant -> identité (modèle|série, `identity()`) vérifiée à chaque relevé,
  sinon « Déconnecté » (`_ioctl` rend False = disque introuvable, None = pas de réponse
  cette fois : dernier état gardé). Place relue toutes les 10 s (`SLOW_EVERY`) ;
  température **seulement sur les NVMe** (BusType 17 : un disque dur en veille ne doit
  pas être réveillé). « Non monté » = branché mais sans lettre (le disque Linux de Younes).
- Le Sampler appelle `DiskReader.poll()` : la lecture se fait dans un thread `daemon` à
  part, un disque lent ne fige que les cartes disque (relevé avec un tour de retard).
- Laissé (revue 2, règle d'arrêt) : `list_disks()` tourne au démarrage dans le thread de
  la fenêtre (25 ms chez Younes) ; un disque qui bloquerait retarderait l'ouverture.
- `cachymon/network.py` : `GetIfTable2`, carte gardée si matériel + connecteur et **pas
  filtre** (les filtres WFP/QoS répètent les compteurs de la carte) ; écart calculé carte
  par carte (une clé Wi-Fi branchée en cours de route ne fait pas de faux pic).
- Le Sampler ne lit que les disques et le réseau **cochés** (`MainWindow._sync_sampler`).
- Testé sur le PC de Younes (Ethernet, NVMe + SATA + USB) ; non testé : Wi-Fi, espaces
  de stockage, BitLocker. Toutes les cartes cochées = fenêtre trop haute : accepté par
  Younes pour la 1.9.0, à résoudre à la version suivante.

## Reste à faire
- Faux positifs antivirus : Windows Defender a retiré CachyMonitor de sa liste (confirmé par Younes le 2026-11-14). Le signalement WDSI est clos.
- La batterie des manettes Xbox attend une manette Xbox pour être vérifiée.

## Plan de promotion (en pause, décidé le 04/10/2026)
Faites le 04/10/2026 : description GitHub anglaise + mots-clés ; README principal en
anglais (`README.fr.md` pour le français) ; toutes les releases passées en anglais seul
(Younes ne veut **qu'une langue** par release : l'anglais).
Reste, à reprendre :
1. Post r/pcgaming : appel aux testeurs Radeon/Intel, écrit en français pour sa
   relecture puis traduit. Dire ouvertement que l'appli est faite avec l'aide d'une IA.
2. Fiche AlternativeTo (alternative à MSI Afterburner).
3. GIF ou vidéo de 30 s (jeu + CachyMonitor en double écran, batterie DualSense) en haut
   du README et dans les posts.
Point de départ chiffré (03/10/2026, avant séparation) : 97 téléchargements Windows, 3 étoiles, 12 visiteurs
uniques sur 14 jours, aucune issue.

Pas d'emojis dans les textes rédigés pour Younes ou en son nom.
