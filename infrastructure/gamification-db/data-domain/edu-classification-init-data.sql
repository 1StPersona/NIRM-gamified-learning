-- =====================================================================
-- Questory · init-data: справочники классификации предметов (схема edu)
-- ---------------------------------------------------------------------
-- Источник значений: services/gamification_api/programs.py (LEVELS, CYCLES, COMPONENTS, DEGREES, STATES);
--   циклы и компоненты — по ГОСО РК (ООД/БД/ПД, ОК/ВК/КВ)
-- Стандарт оформления: db-postgre-designer · references/rules.md
-- Дата создания:   2026-12-14
-- Дата обновления: 2026-12-14
-- name_kz — словарный перевод, ТРЕБУЕТ ПОДТВЕРЖДЕНИЯ ЛОКАЛИЗАТОРА
-- Загрузка: после edu-classification.sql. Идемпотентно (ON CONFLICT DO NOTHING).
-- Справочники-общие (study_program, course_category, skill) не сидируются здесь: их стартовый набор
--   приложение пишет один раз (programs.seed_classification), дальше их ведёт администратор.
-- =====================================================================

INSERT INTO edu.degree_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Бакалавриат', 'Бакалавриат', 'Высшее образование, обычно 240 кредитов ECTS, 8 семестров', 'system', 'system'),
    (2, 'Магистратура', 'Магистратура', 'Послевузовское образование, обычно 120 кредитов ECTS, 4 семестра', 'system', 'system'),
    (3, 'Докторантура', 'Докторантура', 'PhD, обычно 180 кредитов ECTS, 6 семестров', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO edu.course_level_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Начальный', 'Бастапқы', 'Без подготовки: курс начинается с нуля', 'system', 'system'),
    (2, 'Средний', 'Орта', 'Нужны основы предмета', 'system', 'system'),
    (3, 'Продвинутый', 'Жоғары', 'Углублённая тема для подготовленных студентов', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO edu.discipline_cycle_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Общеобразовательные дисциплины', 'Жалпы білім беретін пәндер', 'Цикл ООД', 'system', 'system'),
    (2, 'Базовые дисциплины', 'Базалық пәндер', 'Цикл БД', 'system', 'system'),
    (3, 'Профилирующие дисциплины', 'Бейіндеуші пәндер', 'Цикл ПД', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO edu.discipline_component_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Обязательный компонент', 'Міндетті компонент', 'ОК: обязателен для всех студентов программы', 'system', 'system'),
    (2, 'Вузовский компонент', 'ЖОО компоненті', 'ВК: обязателен, устанавливается вузом', 'system', 'system'),
    (3, 'Компонент по выбору', 'Таңдау компоненті', 'КВ: студент выбирает из каталога', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO edu.program_course_state (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'На согласовании', 'Келісуде', 'Преподаватель предложил включить курс в программу', 'system', 'system'),
    (2, 'Утверждено', 'Бекітілді', 'Администратор включил курс в учебный план программы', 'system', 'system'),
    (3, 'Отклонено', 'Қабылданбады', 'Администратор отклонил предложение с комментарием', 'system', 'system')
ON CONFLICT (id) DO NOTHING;
