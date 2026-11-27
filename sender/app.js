/* LoveBox — émetteur web (MQTT over WebSocket, aucun serveur à héberger). */
"use strict";

// ---------------------------------------------------------------- config
const CFG_KEY = "lovebox_cfg";
const HIST_KEY = "lovebox_history";
const MAX_IMAGE_B64 = 250_000; // ~250 Ko en base64, passe dans un payload MQTT

const $ = (id) => document.getElementById(id);

function loadCfg() {
  try { return JSON.parse(localStorage.getItem(CFG_KEY)) || {}; }
  catch { return {}; }
}
function saveCfg(cfg) { localStorage.setItem(CFG_KEY, JSON.stringify(cfg)); }

function loadHistory() {
  try { return JSON.parse(localStorage.getItem(HIST_KEY)) || []; }
  catch { return []; }
}
function saveHistory() {
  localStorage.setItem(HIST_KEY, JSON.stringify(history.slice(-50)));
}

let cfg = loadCfg();
let history = loadHistory();
let client = null;
let imageB64 = null;

// ---------------------------------------------------------------- réglages UI
function fillSettings() {
  $("cfgHost").value = cfg.host || "";
  $("cfgPort").value = cfg.port || 8884;
  $("cfgPath").value = cfg.path || "/mqtt";
  $("cfgTls").checked = cfg.tls !== false;
  $("cfgUser").value = cfg.user || "";
  $("cfgPass").value = cfg.pass || "";
  $("cfgBox").value = cfg.box || "notre-lovebox";
  $("cfgSender").value = cfg.sender || "";
}

$("settingsBtn").onclick = () => $("settingsPanel").classList.toggle("hidden");

$("saveSettings").onclick = () => {
  cfg = {
    host: $("cfgHost").value.trim(),
    port: parseInt($("cfgPort").value, 10) || 8884,
    path: $("cfgPath").value.trim() || "/mqtt",
    tls: $("cfgTls").checked,
    user: $("cfgUser").value.trim(),
    pass: $("cfgPass").value,
    box: $("cfgBox").value.trim() || "notre-lovebox",
    sender: $("cfgSender").value.trim() || "Moi",
  };
  saveCfg(cfg);
  $("settingsPanel").classList.add("hidden");
  connect();
};

// ---------------------------------------------------------------- MQTT
function setStatus(cls, text) {
  const el = $("boxStatus");
  el.className = `status ${cls}`;
  $("boxStatusText").textContent = text;
}

function topics() {
  return {
    inbox: `lovebox/${cfg.box}/inbox`,
    ack: `lovebox/${cfg.box}/ack`,
    status: `lovebox/${cfg.box}/status`,
  };
}

function connect() {
  if (client) { client.end(true); client = null; }
  if (!cfg.host) { setStatus("offline", "à configurer ⚙️"); return; }

  const scheme = cfg.tls ? "wss" : "ws";
  const url = `${scheme}://${cfg.host}:${cfg.port}${cfg.path}`;
  setStatus("offline", "connexion…");

  client = mqtt.connect(url, {
    username: cfg.user || undefined,
    password: cfg.pass || undefined,
    clientId: "lovebox-sender-" + Math.random().toString(16).slice(2, 10),
    keepalive: 30,
    reconnectPeriod: 3000,
    clean: true,
  });

  client.on("connect", () => {
    setStatus("offline", "box hors-ligne");
    const t = topics();
    client.subscribe([t.ack, t.status], { qos: 1 });
  });

  client.on("message", (topic, payload) => {
    const t = topics();
    if (topic === t.status) {
      const online = payload.toString() === "online";
      setStatus(online ? "online" : "offline",
                online ? "box en ligne 💚" : "box hors-ligne");
    } else if (topic === t.ack) {
      try { handleAck(JSON.parse(payload.toString())); } catch { /* ignore */ }
    }
  });

  client.on("close", () => setStatus("offline", "déconnecté"));
  client.on("error", (e) => console.warn("MQTT:", e.message));
}

// ---------------------------------------------------------------- ack / historique
function humanDuration(sec) {
  sec = Math.round(sec);
  if (sec < 60) return `${sec} s`;
  const m = Math.floor(sec / 60) % 60;
  const h = Math.floor(sec / 3600);
  if (h > 0) return `${h} h ${String(m).padStart(2, "0")} min`;
  return `${m} min ${String(sec % 60).padStart(2, "0")} s`;
}

function handleAck(ack) {
  const entry = history.find((h) => h.id === ack.message_id);
  if (!entry || entry.ack) return;
  entry.ack = { openedAt: ack.opened_at, spin: ack.spin_seconds };
  saveHistory();
  renderHistory();
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification("LoveBox ouverte ! 💝", {
      body: `Ton message a été découvert après ${humanDuration(ack.spin_seconds)}`,
    });
  }
}

function renderHistory() {
  const ul = $("history");
  ul.innerHTML = "";
  [...history].reverse().forEach((h) => {
    const li = document.createElement("li");
    const msg = document.createElement("span");
    msg.className = "msg";
    msg.textContent = (h.image ? "📷 " : "💌 ") + (h.text || "(photo)");
    const meta = document.createElement("span");
    if (h.ack) {
      meta.className = "meta opened";
      meta.textContent = `✅ Ouvert après ${humanDuration(h.ack.spin)} ❤️`;
    } else {
      meta.className = "meta pending";
      meta.textContent = `⏳ En attente d'ouverture… (envoyé ${h.sentAt})`;
    }
    li.append(msg, meta);
    ul.appendChild(li);
  });
}

// ---------------------------------------------------------------- image
$("imageInput").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  try {
    imageB64 = await compressImage(file);
    $("imagePreview").src = "data:image/jpeg;base64," + imageB64;
    $("imagePreview").classList.remove("hidden");
    $("clearImage").classList.remove("hidden");
    $("imageInfo").textContent = `~${Math.round(imageB64.length * 0.75 / 1024)} Ko`;
  } catch (err) {
    $("imageInfo").textContent = "Image illisible 😢";
  }
};

$("clearImage").onclick = () => {
  imageB64 = null;
  $("imageInput").value = "";
  $("imagePreview").classList.add("hidden");
  $("clearImage").classList.add("hidden");
  $("imageInfo").textContent = "";
};

function compressImage(file) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(img.src);
      const maxSide = 800;
      let { width, height } = img;
      const scale = Math.min(1, maxSide / Math.max(width, height));
      width = Math.round(width * scale);
      height = Math.round(height * scale);
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      canvas.getContext("2d").drawImage(img, 0, 0, width, height);
      // Baisse la qualité jusqu'à tenir dans un payload MQTT raisonnable
      for (let q = 0.75; q >= 0.3; q -= 0.15) {
        const b64 = canvas.toDataURL("image/jpeg", q).split(",")[1];
        if (b64.length <= MAX_IMAGE_B64 || q <= 0.3) return resolve(b64);
      }
    };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

// ---------------------------------------------------------------- envoi
$("sendBtn").onclick = () => {
  const text = $("messageText").value.trim();
  if (!text && !imageB64) {
    $("sendStatus").textContent = "Écris un mot ou joins une photo 😉";
    return;
  }
  if (!client || !client.connected) {
    $("sendStatus").textContent = "Pas connecté au broker — vérifie les réglages ⚙️";
    return;
  }

  const msg = {
    id: crypto.randomUUID(),
    type: imageB64 ? "image" : "text",
    text,
    sender: cfg.sender || "Moi",
    sent_at: new Date().toISOString(),
  };
  if (imageB64) msg.image_b64 = imageB64;

  $("sendBtn").disabled = true;
  client.publish(topics().inbox, JSON.stringify(msg), { qos: 1 }, (err) => {
    $("sendBtn").disabled = false;
    if (err) {
      $("sendStatus").textContent = "Échec de l'envoi 😢 réessaie";
      return;
    }
    history.push({
      id: msg.id,
      text,
      image: !!imageB64,
      sentAt: new Date().toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }),
    });
    saveHistory();
    renderHistory();
    $("messageText").value = "";
    $("clearImage").onclick();
    $("sendStatus").textContent = "Envoyé ! Le petit cœur va tourner… 💘";
    setTimeout(() => ($("sendStatus").textContent = ""), 4000);
  });

  if ("Notification" in window && Notification.permission === "default") {
    Notification.requestPermission();
  }
};

// ---------------------------------------------------------------- init
fillSettings();
renderHistory();
if (cfg.host) connect();
else $("settingsPanel").classList.remove("hidden");
