#!/usr/bin/env bash
# Copie les vidéos rendues dans le dépôt GitHub public et vérifie les liens
cd /home/user/short
for s in "$@"; do cp "/home/user/shorts/$s/short.mp4" "videos/$s.mp4"; done
git add videos && git -c user.name="D4N94" -c user.email="D4N94@users.noreply.github.com" commit -qm "Ajoute $*

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01JFiAtEmnrtPnC6SfAzL4im" && git -c push.negotiate=true push -q origin main 2>&1 | grep -v negotiation
for s in "$@"; do echo "$s $(curl -sS -o /dev/null -w '%{http_code}' https://raw.githubusercontent.com/D4N94/short/main/videos/$s.mp4)"; done
