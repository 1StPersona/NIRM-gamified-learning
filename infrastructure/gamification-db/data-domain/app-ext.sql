-- =====================================================================
-- Questory (gamification-service) · Дополнения к схемам edu и gam для работы приложения
-- и схема exp (инструменты эксперимента: согласие, входной/итоговый тест, анкеты)
-- ---------------------------------------------------------------------
-- Применяется после edu.sql, gam.sql и *-init-data.sql. Идемпотентно (IF NOT EXISTS).
-- Дата создания:   2026-12-14
-- Почему понадобились дополнения (всё аддитивно, существующие столбцы не меняются):
--   · course.code, task.task_code (code у задачи уже занят фрагментом программы), study_group.code — текстовые id, которые уже живут в API и
--     в адресах интерфейса (python, q12, g-is21). Суррогатные id bigint остаются ключами FK.
--   · course.extra_data, task.extra_data — поля, у которых нет столбца (дата импорта
--     силлабуса, номер последней задачи и т. п.): курс читается обратно без потерь.
--   · study_group.semester_id — у группы есть семестр (в интерфейсе админа), в edu.sql связи не было.
--   · semester.registration_from/_to, change_to — окно регистрации на предметы и неделя замены
--     (add/drop) после него; NULL = сроки не заданы, запись открыта.
--   · course_topic.theory_title/theory_body — теоретическая глава темы (читается перед задачами темы).
--   · person.role_cache — роль из токена Keycloak для списка пользователей у администратора
--     (мастер ролей остаётся в AD, здесь только кэш, как ФИО и почта).
--   · learner_profile.first_try_count, is_condition_fixed — счётчик для значка «Снайпер» и
--     признак «условие эксперимента закреплено» (до первого события профиль уже может быть).
--   · answer_event.* — номер попытки, предсказанная Эло вероятность, источник задачи
--     (list / recommended / explore) и условие: без них не посчитать RQ3 и ANCOVA.
--   · DEFAULT-партиции журналов: событие с датой вне заведённых месяцев не теряется.
-- =====================================================================

ALTER TABLE edu.person      ADD COLUMN IF NOT EXISTS role_cache   varchar(20) NULL;
ALTER TABLE edu.course      ADD COLUMN IF NOT EXISTS code         varchar(64) NULL;
ALTER TABLE edu.course      ADD COLUMN IF NOT EXISTS extra_data   jsonb NULL;
ALTER TABLE edu.task        ADD COLUMN IF NOT EXISTS task_code    varchar(64) NULL;
ALTER TABLE edu.task        ADD COLUMN IF NOT EXISTS extra_data   jsonb NULL;
ALTER TABLE edu.study_group ADD COLUMN IF NOT EXISTS semester_id  integer NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_course_code ON edu.course (code);
CREATE UNIQUE INDEX IF NOT EXISTS uq_task_task_code ON edu.task (task_code);
DO $$ BEGIN
    ALTER TABLE edu.study_group ADD CONSTRAINT fk_study_group_semester
        FOREIGN KEY (semester_id) REFERENCES edu.semester(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
COMMENT ON COLUMN edu.course.code IS 'Текстовый идентификатор курса в API (python, arena, c1a2b3)';
COMMENT ON COLUMN edu.task.task_code IS 'Текстовый идентификатор задачи в API (q12, a03, c1a2b3-004)';
ALTER TABLE edu.course_topic ADD COLUMN IF NOT EXISTS theory_title varchar(255) NULL;
ALTER TABLE edu.course_topic ADD COLUMN IF NOT EXISTS theory_body  text NULL;
COMMENT ON COLUMN edu.course_topic.theory_title IS 'Заголовок теоретической главы темы';
COMMENT ON COLUMN edu.course_topic.theory_body IS 'Текст теоретической главы (простая разметка: абзацы, ##, списки, код)';
ALTER TABLE edu.semester ADD COLUMN IF NOT EXISTS registration_from date NULL;
ALTER TABLE edu.semester ADD COLUMN IF NOT EXISTS registration_to   date NULL;
ALTER TABLE edu.semester ADD COLUMN IF NOT EXISTS change_to         date NULL;
COMMENT ON COLUMN edu.semester.registration_from IS 'Начало регистрации на предметы';
COMMENT ON COLUMN edu.semester.registration_to IS 'Конец регистрации на предметы (включительно)';
COMMENT ON COLUMN edu.semester.change_to IS 'Конец недели замены предмета (add/drop), включительно';
COMMENT ON COLUMN edu.person.role_cache IS 'Кэш роли из токена Keycloak (student, teacher, admin)';

ALTER TABLE gam.learner_profile ADD COLUMN IF NOT EXISTS first_try_count    integer NOT NULL DEFAULT 0;
ALTER TABLE gam.learner_profile ADD COLUMN IF NOT EXISTS is_condition_fixed boolean NOT NULL DEFAULT false;
ALTER TABLE gam.answer_event ADD COLUMN IF NOT EXISTS try_number   smallint NOT NULL DEFAULT 1;
ALTER TABLE gam.answer_event ADD COLUMN IF NOT EXISTS p_success    numeric(5,4) NULL;
ALTER TABLE gam.answer_event ADD COLUMN IF NOT EXISTS source_code  varchar(20) NOT NULL DEFAULT 'event';
ALTER TABLE gam.answer_event ADD COLUMN IF NOT EXISTS experiment_condition_type_id smallint NULL;
ALTER TABLE gam.answer_event ADD COLUMN IF NOT EXISTS is_revealed  boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS ix_answer_event_learner_profile_id ON gam.answer_event (learner_profile_id, create_at);
COMMENT ON COLUMN gam.answer_event.p_success IS 'Вероятность успеха по Эло до ответа (для AUC / log-loss, RQ3)';
COMMENT ON COLUMN gam.answer_event.source_code IS 'Откуда открыта задача: list, recommended, explore (случайная для RQ3), event';

CREATE TABLE IF NOT EXISTS gam.answer_event_default PARTITION OF gam.answer_event DEFAULT;
CREATE TABLE IF NOT EXISTS gam.audit_log_default PARTITION OF gam.audit_log DEFAULT;
CREATE TABLE IF NOT EXISTS edu.audit_log_default PARTITION OF edu.audit_log DEFAULT;

-- ---------------------------------------------------------------------
-- Схема exp: инструменты эксперимента К / СГ / АГ
-- ---------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS exp;
COMMENT ON SCHEMA exp IS 'Эксперимент: информированное согласие, входной и итоговый тест, анкеты';

-- Участник эксперимента (согласие). Класс: бизнес-сущность · долгоживущая
CREATE TABLE IF NOT EXISTS exp.participant (
    id                bigint NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    person_id         bigint NOT NULL,
    consent_version   varchar(20) NOT NULL,
    is_consent_given  boolean NOT NULL,
    consent_at        timestamptz NOT NULL,
    stratum           smallint NULL,
    create_at         timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at         timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by         varchar(255) NOT NULL,
    update_by         varchar(255) NOT NULL,
    create_app        varchar(255) NOT NULL,
    update_app        varchar(255) NOT NULL,
    CONSTRAINT pk_participant_id PRIMARY KEY (id),
    CONSTRAINT fk_participant_person FOREIGN KEY (person_id) REFERENCES edu.person(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_participant_person_id ON exp.participant (person_id);
COMMENT ON TABLE exp.participant IS 'Участник эксперимента: решение по согласию и страта входного теста';

-- Прохождение теста (входной pre / итоговый post). Класс: бизнес-сущность · долгоживущая
CREATE TABLE IF NOT EXISTS exp.test_attempt (
    id            bigint NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    person_id     bigint NOT NULL,
    test_kind     varchar(10) NOT NULL,
    form_code     varchar(10) NOT NULL,
    score         smallint NOT NULL,
    max_score     smallint NOT NULL,
    theta_init    numeric(6,3) NULL,
    duration_sec  integer NULL,
    create_at     timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at     timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by     varchar(255) NOT NULL,
    update_by     varchar(255) NOT NULL,
    create_app    varchar(255) NOT NULL,
    update_app    varchar(255) NOT NULL,
    CONSTRAINT pk_test_attempt_id PRIMARY KEY (id),
    CONSTRAINT fk_test_attempt_person FOREIGN KEY (person_id) REFERENCES edu.person(id),
    CONSTRAINT ck_test_attempt_kind CHECK (test_kind IN ('pre', 'post')),
    CONSTRAINT ck_test_attempt_score CHECK (score BETWEEN 0 AND max_score)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_test_attempt ON exp.test_attempt (person_id, test_kind);
COMMENT ON TABLE exp.test_attempt IS 'Входной или итоговый тест студента (один раз на вид)';

-- Ответ на вопрос теста. Класс: бизнес-сущность · долгоживущая
CREATE TABLE IF NOT EXISTS exp.test_answer (
    id               bigint NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    test_attempt_id  bigint NOT NULL,
    item_code        varchar(20) NOT NULL,
    answer           varchar(500) NOT NULL,
    is_correct       boolean NOT NULL,
    create_at        timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at        timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by        varchar(255) NOT NULL,
    update_by        varchar(255) NOT NULL,
    create_app       varchar(255) NOT NULL,
    update_app       varchar(255) NOT NULL,
    CONSTRAINT pk_test_answer_id PRIMARY KEY (id),
    CONSTRAINT fk_test_answer_test_attempt FOREIGN KEY (test_attempt_id) REFERENCES exp.test_attempt(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_test_answer ON exp.test_answer (test_attempt_id, item_code);

-- Заполненная анкета (IMI, SUS). Класс: бизнес-сущность · долгоживущая
CREATE TABLE IF NOT EXISTS exp.survey_response (
    id               bigint NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    person_id        bigint NOT NULL,
    instrument_code  varchar(10) NOT NULL,
    create_at        timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at        timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by        varchar(255) NOT NULL,
    update_by        varchar(255) NOT NULL,
    create_app       varchar(255) NOT NULL,
    update_app       varchar(255) NOT NULL,
    CONSTRAINT pk_survey_response_id PRIMARY KEY (id),
    CONSTRAINT fk_survey_response_person FOREIGN KEY (person_id) REFERENCES edu.person(id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_survey_response ON exp.survey_response (person_id, instrument_code);

-- Ответ на пункт анкеты (шкала Ликерта). Класс: бизнес-сущность · долгоживущая
CREATE TABLE IF NOT EXISTS exp.survey_answer (
    id                  bigint NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    survey_response_id  bigint NOT NULL,
    item_code           varchar(20) NOT NULL,
    value               smallint NOT NULL,
    create_at           timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at           timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by           varchar(255) NOT NULL,
    update_by           varchar(255) NOT NULL,
    create_app          varchar(255) NOT NULL,
    update_app          varchar(255) NOT NULL,
    CONSTRAINT pk_survey_answer_id PRIMARY KEY (id),
    CONSTRAINT fk_survey_answer_survey_response FOREIGN KEY (survey_response_id) REFERENCES exp.survey_response(id),
    CONSTRAINT ck_survey_answer_value CHECK (value BETWEEN 1 AND 7)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_survey_answer ON exp.survey_answer (survey_response_id, item_code);

-- Настройки эксперимента (открыт ли итоговый этап). Класс: справочник-общий
CREATE TABLE IF NOT EXISTS exp.setting (
    code        varchar(50) NOT NULL,
    value       jsonb NOT NULL,
    create_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by   varchar(255) NOT NULL,
    update_by   varchar(255) NOT NULL,
    create_app  varchar(255) NOT NULL,
    update_app  varchar(255) NOT NULL,
    CONSTRAINT pk_setting_code PRIMARY KEY (code)
);
