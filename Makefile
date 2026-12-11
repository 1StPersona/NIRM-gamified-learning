PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

test:
	$(PY) -m pytest -v

simulate:
	$(PY) -m simulation.simulate --seed 42 --reps 5 --out bench/results/simulation.csv

micro:
	$(PY) -m bench.micro

up:
	docker compose up -d --build

load:          # сервис должен быть запущен (make up)
	$(PY) -m bench.load --label $(STORE) --reps 3

report:
	$(PY) -m bench.report

.PHONY: install test simulate micro up load report

demo:          # сервис с веб-интерфейсом и 18 синтетическими студентами: http://127.0.0.1:8000/app/
	NIRM_DEMO=1 $(PY) -m uvicorn services.gamification_api.app:app --port 8000

e2e:           # нужен playwright: pip install playwright && python -m playwright install chromium
	$(PY) -m pytest -v tests/test_e2e_ui.py

.PHONY: demo e2e
