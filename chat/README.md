# 💬 Le Chat des Potes

Un chat en temps réel, simple, pour toi et tes potes. Pas de compte : on choisit un pseudo et on parle.

## Mettre en ligne gratuitement (Render)

1. Va sur https://render.com et connecte-toi avec ton compte GitHub.
2. Clique **New → Blueprint** et choisis le dépôt `short` (le fichier `render.yaml` configure tout).
   - Ou **New → Web Service** : Root Directory `chat`, Build `npm install`, Start `npm start`, plan Free.
3. (Optionnel mais conseillé) Dans **Environment**, ajoute `CHAT_PASSWORD` = un mot de passe.
   Seuls ceux qui le connaissent pourront entrer.
4. Render te donne un lien du type `https://chat-des-potes.onrender.com` → colle-le sur Discord.

> Sur le plan gratuit, le serveur s'endort après ~15 min sans visite : le premier qui ouvre le lien attend ~30 s.
> L'historique (200 derniers messages) est en mémoire et s'efface quand le serveur redémarre.

## Lancer sur ton PC

```bash
cd chat
npm install
npm start          # http://localhost:3000
CHAT_PASSWORD=secret npm start   # avec mot de passe
```
