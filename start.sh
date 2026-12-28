#!/usr/bin/env bash
cd "$(dirname "$0")"
python3 -m pip install -q -r requirements.txt
( sleep 6; (command -v open >/dev/null && open http://localhost:8000) || (command -v xdg-open >/dev/null && xdg-open http://localhost:8000) ) &
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
