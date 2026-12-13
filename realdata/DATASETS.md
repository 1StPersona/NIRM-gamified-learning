# Открытые датасеты, использованные в НИРМ

Сырые данные **не хранятся** в репозитории (`data/raw/` в `.gitignore`): `python -m realdata.fetch`
скачивает их по закреплённым коммитам и проверяет SHA-256. Весь анализ — офлайн-расчёты на
этих данных; никакие данные платформы Questory в них не смешиваются.

| Датасет | Что внутри | Что с ним сделано | Лицензия / условия |
|---|---|---|---|
| **ASSISTments 2009–2010 Skill Builder** | 525 534 строки, после удаления дублей по `order_id` — 346 860 ответов, 4 217 учеников, 26 688 задач, 123 навыка (математика, школа) | калибровка шагов K модели Эло, сравнение с IRT 1PL и статической сложностью, калибровка вероятностей, доля попыток в зоне 0,5–0,85, параметры для полусинтетической симуляции правил подбора | условия ASSISTments: не деанонимизировать, не передавать данные третьим лицам, указать ASSISTments TestBed, код публиковать. Поэтому данные не кладутся в репозиторий |
| **KDD Cup 2010, подвыборка Cognitive Tutor** | 16 857 шагов решения, 587 учеников, 750 шагов-задач | та же процедура, что и для ASSISTments (проверка переносимости) | данные KDD Cup 2010 / PSLC DataShop, только для исследований с цитированием |
| **CodeWorkout, CSEDM Data Challenge (весна 2019)** | вводный курс программирования (Java) в университете США: 246 студентов, 17 задач с тестами, 3 714 первых попыток, 13 083 отправки | калибровка Эло на задачах по программированию, доля попыток в зоне при реальном (линейном) порядке курса, полусинтетическое сравнение правил подбора, сравнение сложности по Эло с числом отправок до решения | публичный исследовательский датасет CSEDM (PSLC DataShop); обработанная версия из umass-ml4ed/tiktoc без отдельной лицензии — только для исследований, данные не перераспространяются |
| **OULAD** (Open University Learning Analytics Dataset) | 32 593 записи студентов, 7 курсов, 10 655 280 строк кликов, 173 912 сданных заданий | проверка индекса вовлечённости (глава 2.1) как предиктора успешного завершения курса; обучение логистической регрессии и градиентного бустинга | CC BY 4.0 |

## Откуда скачано

* ASSISTments и KDD Cup: копии `data/as.csv` и `data/ct.csv` в репозитории
  [CAHLR/pyBKT-examples](https://github.com/CAHLR/pyBKT-examples) (коммит `fc59290`), лаборатория
  З. Пардоса (UC Berkeley); README репозитория указывает первоисточники. Официальная страница
  ASSISTments: https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010.
  Числа строк, учеников и задач совпадают с опубликованными для исходного (не исправленного) файла;
  известные дубли устранены удалением повторов `order_id`. Точный курс подвыборки KDD Cup в
  pyBKT-examples не документирован (по датам — учебный год 2006–2007).
* CodeWorkout: обработанные авторами TIKTOC файлы `data/dataset_granular_1st.zip` и `dataset_granular_all.zip`
  из [umass-ml4ed/tiktoc](https://github.com/umass-ml4ed/tiktoc) (коммит `8d5b874`). Это pickle-файлы pandas;
  читаются только через `realdata/safe_pickle.py`, который не даёт выполнить код из файла. В «all» авторы
  оставили только отправки, у которых пересчитанный по тестам балл совпал с исходным, поэтому число
  отправок до решения — оценка снизу/с пропусками.
* OULAD: R-пакет авторов датасета [jakubkuzilek/oulad](https://github.com/jakubkuzilek/oulad)
  (коммит `b510164`, лицензия CC BY 4.0) — те же 7 таблиц, что на https://analyse.kmi.open.ac.uk/open_dataset;
  размеры таблиц совпадают со статьёй в Scientific Data.

Официальные сайты ASSISTments и OU из облачной среды разработки недоступны (сетевые ограничения),
поэтому использованы указанные копии с проверкой хешей.

## Как цитировать

1. ASSISTments 2009–2010 Skill Builder Data. URL: https://sites.google.com/site/assistmentsdata/home/2009-2010-assistment-data/skill-builder-data-2009-2010 ;
   Feng M., Heffernan N., Koedinger K. Addressing the assessment challenge with an online system that tutors as it assesses // User Modeling and User-Adapted Interaction. 2009. Vol. 19, № 3. P. 243–266.
2. Stamper J., Niculescu-Mizil A., Ritter S., Gordon G. J., Koedinger K. R. Challenge data sets from KDD Cup 2010 Educational Data Mining Challenge. 2010. URL: https://pslcdatashop.web.cmu.edu/KDDCup/
3. Kuzilek J., Hlosta M., Zdrahal Z. Open University Learning Analytics dataset // Scientific Data. 2017. Vol. 4. Art. 170171. DOI: 10.1038/sdata.2017.171.
4. Badrinath A., Wang F., Pardos Z. pyBKT: An Accessible Python Library of Bayesian Knowledge Tracing Models // Proc. EDM 2021. P. 468–474.
6. Duan Z., Fernandez N., Hicks A., Lan A. Test Case-Informed Knowledge Tracing for Open-ended Coding Tasks // Proc. LAK 2025. – ACM, 2025. – DOI: 10.1145/3706468.3706500.
7. 2nd CSEDM Data Challenge (CodeWorkout, Spring 2019). URL: https://sites.google.com/ncsu.edu/csedm-dc-2021/
5. Pelánek R. Applications of the Elo rating system in adaptive educational systems // Computers & Education. 2016. Vol. 98. P. 169–179.

## Воспроизведение

```bash
pip install -r requirements.txt -r requirements-realdata.txt
python -m realdata.fetch               # ~245 МБ, проверка SHA-256
python -m realdata.elo_logs            # ~1 мин
python -m realdata.oulad_engagement    # ~1,5 мин
python -m realdata.codeworkout         # задачи по программированию
python -m realdata.report              # рисунки
```
Результаты: `bench/results/realdata/`.
