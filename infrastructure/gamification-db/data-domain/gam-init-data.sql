-- =====================================================================
-- Questory · init-data: справочники геймификации (схема gam)
-- ---------------------------------------------------------------------
-- Источник значений: код services/gamification_api (courses.py, app.py BADGES_META, CONDITIONS)
-- Стандарт оформления: db-postgre-designer · references/rules.md
-- Дата создания:   2026-12-13
-- Дата обновления: 2026-12-13
-- name_kz — словарный перевод, ТРЕБУЕТ ПОДТВЕРЖДЕНИЯ ЛОКАЛИЗАТОРА
-- Загрузка: после edu.sql / gam.sql
-- =====================================================================

INSERT INTO gam.experiment_condition_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Контроль', 'Бақылау', 'control (К): без игрового слоя', 'system', 'system'),
    (2, 'Статическая геймификация', 'Статикалық геймификация', 'static (СГ): фиксированный опыт, линейный порядок задач', 'system', 'system'),
    (3, 'Адаптивная геймификация', 'Бейімделгіш геймификация', 'adaptive (АГ): подбор задач по Elo, p* = 0.7', 'system', 'system')
ON CONFLICT (id) DO NOTHING;

INSERT INTO gam.badge_type (id, name_ru, name_kz, description, create_by, update_by) VALUES
    (1, 'Первый шаг', 'Алғашқы қадам', 'first_blood: решена первая задача', 'system', 'system'),
    (2, 'Десятка', 'Ондық', 'ten_quests: решено 10 разных задач', 'system', 'system'),
    (3, 'Мастер квестов', 'Квесттер шебері', 'quest_master: решено 25 разных задач', 'system', 'system'),
    (4, 'Снайпер', 'Мерген', 'sniper: 5 задач решено с первой попытки', 'system', 'system'),
    (5, 'Неделя подряд', 'Қатарынан бір апта', 'streak_7: занятия 7 дней подряд', 'system', 'system'),
    (6, 'Пятый уровень', 'Бесінші деңгей', 'level_5: набран опыт до 5-го уровня', 'system', 'system')
ON CONFLICT (id) DO NOTHING;
