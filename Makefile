PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

test:
	$(PY) -m pytest -v

simulate:
	$(PY) -m simulation.simulate --seed 42 --reps 5 --out bench/results/simulation.csv

policies:
	$(PY) -m simulation.policies --seed 42 --reps 5
	$(PY) -m simulation.policies --seed 42 --reps 5 --variant misspec
	$(PY) -m simulation.policies --seed 42 --reps 5 --variant warm

analyze:
	$(PY) -m analysis.preliminary

micro:
	$(PY) -m bench.micro

up:
	docker compose up -d --build

load:          # сервис должен быть запущен (make up)
	$(PY) -m bench.load --label $(STORE) --reps 3

report:
	$(PY) -m bench.report

<<<<<<< HEAD
realdata:      # открытые датасеты: ASSISTments 2009, KDD Cup 2010, OULAD
	$(PY) -m pip install -r requirements-realdata.txt
	$(PY) -m realdata.fetch
	$(PY) -m realdata.elo_logs
	$(PY) -m realdata.oulad_engagement
	$(PY) -m realdata.codeworkout
	$(PY) -m realdata.report

.PHONY: install test simulate policies analyze micro up load report realdata
=======
.PHONY: install test simulate micro up load report

demo:          # сервис с веб-интерфейсом и 18 синтетическими студентами: http://127.0.0.1:8000/app/
	NIRM_DEMO=1 $(PY) -m uvicorn services.gamification_api.app:app --port 8000

e2e:           # нужен playwright: pip install playwright && python -m playwright install chromium
	$(PY) -m pytest -v tests/test_e2e_ui.py

.PHONY: demo e2e
>>>>>>> origin/claude/project-thread-qmblaa

survey:        # анкета: пересобрать docs/survey/ (Apps Script для Google Формы и текст анкеты)
	$(PY) -m analysis.survey_items

survey-analyze: # анализ выгрузки ответов: make survey-analyze CSV=ответы.csv
	$(PY) -m analysis.survey $(CSV)
