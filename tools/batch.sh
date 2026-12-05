#!/usr/bin/env bash
# Rend chaque config en séquence ; s'arrête si la voix échoue (crédits épuisés)
cd /home/user/shorts
for s in "$@"; do
  if [ -f "$s/short.mp4" ]; then echo "SKIP $s"; continue; fi
  if python3 make_short.py "configs/$s.json" > "logs_$s.txt" 2>&1; then
    echo "OK $s $(ffprobe -v error -show_entries format=duration -of csv=p=0 $s/short.mp4)"
  else
    echo "FAIL $s"; tail -3 "logs_$s.txt"; grep -qi "quota\|credit\|401\|402" "logs_$s.txt" && { echo "STOP: crédits"; exit 1; }
  fi
done
echo DONE
