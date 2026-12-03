// Petit serveur de chat en temps réel pour toi et tes potes.
// Lancer : npm start  (puis ouvrir http://localhost:3000)
const http = require("http");
const fs = require("fs");
const path = require("path");
const { WebSocketServer } = require("ws");

const PORT = process.env.PORT || 3000;
// Mot de passe optionnel : si défini, il faut le connaître pour entrer.
const ROOM_PASSWORD = process.env.CHAT_PASSWORD || "";
const HISTORY_SIZE = 200;
const MAX_MSG_LEN = 2000;
const MAX_NAME_LEN = 24;

const PUBLIC_DIR = path.join(__dirname, "public");
const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
};

const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://x");
  if (url.pathname === "/health") {
    res.writeHead(200).end("ok");
    return;
  }
  const file = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
  const full = path.normalize(path.join(PUBLIC_DIR, file));
  if (!full.startsWith(PUBLIC_DIR)) {
    res.writeHead(403).end();
    return;
  }
  fs.readFile(full, (err, data) => {
    if (err) {
      res.writeHead(404).end("Introuvable");
      return;
    }
    res.writeHead(200, { "Content-Type": MIME[path.extname(full)] || "application/octet-stream" });
    res.end(data);
  });
});

const wss = new WebSocketServer({ server, maxPayload: 16 * 1024 });
const history = [];
const COLORS = ["#ff6b6b", "#feca57", "#48dbfb", "#1dd1a1", "#ff9ff3", "#54a0ff", "#5f27cd", "#ff9f43", "#00d2d3", "#c8d6e5"];

function colorFor(name) {
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return COLORS[h % COLORS.length];
}

function send(ws, obj) {
  if (ws.readyState === ws.OPEN) ws.send(JSON.stringify(obj));
}

function broadcast(obj) {
  const data = JSON.stringify(obj);
  for (const c of wss.clients) if (c.readyState === c.OPEN && c.name) c.send(data);
}

function onlineUsers() {
  return [...wss.clients].filter((c) => c.name).map((c) => ({ name: c.name, color: c.color }));
}

function pushHistory(msg) {
  history.push(msg);
  if (history.length > HISTORY_SIZE) history.shift();
}

function systemMsg(text) {
  const msg = { type: "system", text, ts: Date.now() };
  pushHistory(msg);
  broadcast(msg);
}

wss.on("connection", (ws) => {
  ws.isAlive = true;
  ws.lastMsgs = [];
  ws.on("pong", () => (ws.isAlive = true));

  send(ws, { type: "hello", needsPassword: !!ROOM_PASSWORD });

  ws.on("message", (raw) => {
    let data;
    try {
      data = JSON.parse(raw.toString());
    } catch {
      return;
    }

    if (data.type === "join" && !ws.name) {
      if (ROOM_PASSWORD && data.password !== ROOM_PASSWORD) {
        send(ws, { type: "error", text: "Mauvais mot de passe." });
        return;
      }
      const name = String(data.name || "").trim().slice(0, MAX_NAME_LEN);
      if (!name) {
        send(ws, { type: "error", text: "Choisis un pseudo." });
        return;
      }
      const taken = [...wss.clients].some((c) => c !== ws && c.name && c.name.toLowerCase() === name.toLowerCase());
      if (taken) {
        send(ws, { type: "error", text: "Ce pseudo est déjà pris." });
        return;
      }
      ws.name = name;
      ws.color = colorFor(name);
      send(ws, { type: "welcome", name, color: ws.color, history });
      systemMsg(`${name} a rejoint le chat`);
      broadcast({ type: "users", users: onlineUsers() });
      return;
    }

    if (!ws.name) return;

    if (data.type === "chat") {
      const text = String(data.text || "").trim().slice(0, MAX_MSG_LEN);
      if (!text) return;
      // Anti-spam simple : max 5 messages en 5 secondes
      const now = Date.now();
      ws.lastMsgs = ws.lastMsgs.filter((t) => now - t < 5000);
      if (ws.lastMsgs.length >= 5) {
        send(ws, { type: "error", text: "Doucement ! Trop de messages d'un coup." });
        return;
      }
      ws.lastMsgs.push(now);
      const msg = { type: "chat", name: ws.name, color: ws.color, text, ts: now };
      pushHistory(msg);
      broadcast(msg);
    } else if (data.type === "typing") {
      for (const c of wss.clients) {
        if (c !== ws && c.name) send(c, { type: "typing", name: ws.name });
      }
    }
  });

  ws.on("close", () => {
    if (ws.name) {
      systemMsg(`${ws.name} est parti`);
      broadcast({ type: "users", users: onlineUsers() });
    }
  });
});

// Coupe les connexions mortes
setInterval(() => {
  for (const ws of wss.clients) {
    if (!ws.isAlive) {
      ws.terminate();
      continue;
    }
    ws.isAlive = false;
    ws.ping();
  }
}, 30000);

server.listen(PORT, () => {
  console.log(`Chat en ligne sur http://localhost:${PORT}`);
  if (ROOM_PASSWORD) console.log("Mot de passe activé.");
});
