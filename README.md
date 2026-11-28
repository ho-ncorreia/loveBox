# 💘 LoveBox

Une boîte connectée sur Raspberry Pi : quand votre moitié envoie un message ou
une photo, un petit cœur tourne sur la boîte. À l'ouverture du couvercle, le
cœur s'arrête, le message s'affiche sur l'écran, et l'émetteur reçoit une
confirmation avec le temps d'attente.

![Architecture](./architecture-lovebox.svg)

## 🔑 Principe

La box **n'est pas un serveur** : elle ouvre une connexion **sortante** TLS
vers un broker MQTT cloud et la maintient ouverte. Compatible avec les réseaux
qui n'autorisent que l'accès à internet (NAT, pare-feu, pas de port entrant).

| Topic MQTT | Direction | Contenu |
|---|---|---|
| `lovebox/<box_id>/inbox` | émetteur → box | `{id, type, text, sender, sent_at, image_b64?}` |
| `lovebox/<box_id>/ack` | box → émetteur | `{message_id, opened_at, spin_seconds}` |
| `lovebox/<box_id>/status` | box → émetteur | `online` / `offline` (retained, LWT) |

## 📁 Structure

```
box/      Code Python de la Raspberry (moteur, reed, écran, MQTT)
sender/   Page web émetteur (mqtt.js over WebSocket, aucun serveur requis)
tools/    send_message.py : envoi de test en ligne de commande
```

## ☁️ 1. Créer le broker MQTT (gratuit)

1. Créez un compte sur [HiveMQ Cloud](https://www.hivemq.com/mqtt-cloud-broker/)
   (offre *Serverless* gratuite) ou [EMQX Cloud](https://www.emqx.com/).
2. Notez l'**hôte** (`xxxx.s1.eu.hivemq.cloud`), créez un **utilisateur/mot de
   passe** (Access Management).
3. Ports utiles : **8883** (TLS, pour la box) et **8884** chemin `/mqtt`
   (WebSocket TLS, pour la page web).

## 🔌 2. Câblage (Raspberry Pi Zero 2 W)

Schéma détaillé : **[cablage-lovebox.svg](./cablage-lovebox.svg)**

| Composant | Broche composant | GPIO (BCM) | Broche physique |
|---|---|---|---|
| Driver L298N | +12V | 5V | 2 |
| Driver L298N | GND | GND | 6 |
| Driver L298N | IN1 | GPIO 17 | 11 |
| Driver L298N | IN2 | GPIO 27 | 13 |
| Moteur N20 | sorties OUT1/OUT2 | — | — |
| Capteur reed | fil 1 | GPIO 22 | 15 |
| Capteur reed | fil 2 | GND | 14 |
| Écran | DSI / SPI / HDMI | selon modèle | — |

Sur le L298N : laissez les **jumpers ENA et 5V-EN en place**, n'utilisez que le
canal A (IN1/IN2 → OUT1/OUT2). Mêmes branchements avec un DRV8833
(AIN1/AIN2 → AOUT1/AOUT2, alimentation VM).

Le reed est câblé en *pull-up interne* : aimant présent (boîte **fermée**)
= contact fermé = GPIO à la masse. Collez l'aimant dans le couvercle, le reed
sur le corps de la boîte. Module reed 3 broches (LM393) : **+ sur 3.3V (Pin 1)**,
GND sur Pin 14, **DO** sur GPIO 22 (Pin 15) — jamais le + sur 5V.

### Pas de DRV8833 ? Autres pilotages du moteur (`"motor"` dans config.json)

| Matériel | Config | Câblage |
|---|---|---|
| Driver 2 fils (DRV8833, L298N, L9110…) | `"mode": "dual"` (défaut) | tableau ci-dessus |
| Transistor (TIP120/MOSFET) ou relais | `"mode": "single", "pin": 17` | GPIO 17 → résistance 1 kΩ → base/gate ; moteur entre 5V et collecteur/drain ; diode 1N4007 en roue libre sur le moteur ; émetteur/source → GND |
| Servo à rotation continue (FS90R…) | `"mode": "servo", "pin": 17` | direct : rouge → 5V, marron → GND, orange → GPIO 17 |

⚠️ Ne branchez **jamais** un moteur DC directement sur un GPIO (16 mA max) :
transistor, driver ou servo obligatoire.

## 🍓 3. Installer la box

```bash
sudo apt update && sudo apt install -y python3-venv python3-pygame git
git clone <votre-repo> /home/pi/loveBox
cd /home/pi/loveBox/box
python3 -m venv .venv --system-site-packages
.venv/bin/pip install -r requirements.txt
cp config.example.json config.json
nano config.json        # hôte, utilisateur, mot de passe, box_id
.venv/bin/python lovebox.py   # premier test
```

### Démarrage automatique

```bash
sudo cp lovebox.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lovebox
journalctl -u lovebox -f     # logs
```

## 📱 4. L'émetteur (page web)

Ouvrez simplement `sender/index.html` dans un navigateur (ou hébergez le
dossier sur GitHub Pages / Netlify pour y accéder depuis un téléphone).
Au premier lancement, renseignez dans ⚙️ : hôte du broker, port WebSocket
(8884), utilisateur, mot de passe, ID de la box et votre prénom.

- 💌 message texte et/ou 📷 photo (compressée automatiquement à ~200 Ko)
- ✅ l'historique affiche « Ouvert après X » dès que la boîte est ouverte
- 💚 l'état en ligne / hors-ligne de la box est affiché en direct

## 🧪 Test local avec Mosquitto (sans HiveMQ)

Pour tester sans compte cloud, installez un broker Mosquitto directement sur le
Raspberry :

```bash
sudo apt install -y mosquitto mosquitto-clients
sudo cp box/mosquitto-lovebox.conf /etc/mosquitto/conf.d/lovebox.conf
sudo systemctl restart mosquitto
```

- **Box** : utilisez [box/config.local-mosquitto.json](./box/config.local-mosquitto.json)
  (`cp config.local-mosquitto.json config.json`) — host `localhost`, port 1883,
  sans TLS ni mot de passe.
- **Page web** (depuis un PC/téléphone du même réseau local) : dans ⚙️,
  hôte = **IP du Raspberry**, port **9001**, décochez **TLS (wss)**,
  utilisateur/mot de passe vides.
- Vérification rapide en CLI :
  `mosquitto_sub -t 'lovebox/#' -v` dans un terminal du Pi affiche tout le trafic.

⚠️ Ce mode ne fonctionne que **sur votre réseau local**. Pour envoyer des
messages depuis l'extérieur (4G, autre maison), repassez sur HiveMQ Cloud :
remettez simplement hôte/port/TLS/identifiants HiveMQ dans `config.json` et
dans les réglages de la page web — aucun changement de code.

## 🖥️ 5. Mode simulation (développement sur PC)

Sans Raspberry : mettez `"simulation": true` dans `config.json`. Le moteur est
journalisé, le couvercle se contrôle avec la touche **o** dans la fenêtre
pygame (ou via le fichier `box/data/sim_lid.txt`), **Échap** quitte.
Pour les tests sans écran : `"display": {"headless": true}` — le rendu est
sauvegardé dans `box/data/last_screen.png`.

> Astuce Windows/Python 3.14 : si `pygame` n'a pas encore de wheel pour votre
> version de Python, installez `pygame-ce` à la place (même API).

Envoi de test en CLI :

```bash
python tools/send_message.py --config box/config.json --wait-ack 60 "Coucou !"
```

## ⚙️ Fonctionnement interne

L'écran d'accueil affiche : le cœur, l'heure, une **carte du monde jour/nuit en
temps réel** (terminateur calculé par astronomie, soleil au point subsolaire,
cœur sur Marseille — fond de carte `box/assets/worldmap.png`), la **météo** et
l'**éphéméride** (lever/coucher du soleil, durée du jour) via l'API gratuite
[Open-Meteo](https://open-meteo.com), configurable dans le bloc `"weather"`.

1. Message reçu (QoS 1, session persistante : rien n'est perdu même box
   éteinte) → stocké dans `box/data/messages.json` → **moteur ON**, t₀ mémorisé.
2. Ouverture du couvercle (reed) → **moteur OFF** → affichage du message ou de
   l'image → publication de l'ack avec `spin_seconds = now − t₀`.
3. La durée survit aux redémarrages : t₀ est persisté avec le message.
4. Boîte déjà ouverte à la réception → affichage immédiat, ack avec durée ≈ 0.
