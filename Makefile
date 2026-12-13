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

realdata:      # открытые датасеты: ASSISTments 2009, KDD Cup 2010, OULAD
	$(PY) -m pip install -r requirements-realdata.txt
	$(PY) -m realdata.fetch
	$(PY) -m realdata.elo_logs
	$(PY) -m realdata.oulad_engagement
	$(PY) -m realdata.codeworkout
	$(PY) -m realdata.report

.PHONY: install test simulate micro up load report realdata
