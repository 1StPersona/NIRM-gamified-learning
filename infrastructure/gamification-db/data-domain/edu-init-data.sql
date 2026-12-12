-- =====================================================================
-- Questory · init-data: справочники учебного процесса (схема edu)
-- ---------------------------------------------------------------------
-- Источник значений: код services/gamification_api (courses.py, app.py BADGES_META, CONDITIONS)
-- Стандарт оформления: db-postgre-designer · references/rules.md
-- Дата создания:   2026-12-13
-- Дата обновления: 2026-12-13
-- name_kz — словарный перевод, ТРЕБУЕТ ПОДТВЕРЖДЕНИЯ ЛОКАЛИЗАТОРА
-- Загрузка: после edu.sql / gam.sql
-- =====================================================================

INSERT INTO edu.course_state (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Черновик', 'Жоба', 'Курс редактируется, студентам не виден', 'system', 'system'),
    (2, 'Опубликован', 'Жарияланған', 'Курс виден студентам в каталоге', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO edu.course_source_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Встроенный', 'Кіріктірілген', 'Курс поставляется с платформой (Python, Код-арена)', 'system', 'system'),
    (2, 'Вручную', 'Қолмен', 'Курс создан преподавателем вручную', 'system', 'system'),
    (3, 'Из силлабуса (ИИ)', 'Силлабустан (ЖИ)', 'Черновик курса сгенерирован ИИ по загруженному силлабусу', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO edu.task_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Выбор варианта', 'Нұсқаны таңдау', 'Студент выбирает один вариант из списка', 'system', 'system'),
    (2, 'Короткий ответ', 'Қысқа жауап', 'Студент вводит ответ, сверяется с допустимыми', 'system', 'system'),
    (3, 'Вывод программы', 'Бағдарлама нәтижесі', 'Студент пишет, что выведет код', 'system', 'system'),
    (4, 'Код-арена', 'Код-арена', 'Студент пишет программу, управляющую роботом или змейкой', 'system', 'system')
ON CONFLICT (id) DO NOTHING;
