-- =====================================================================
-- Questory (gamification-service) · Классификация предметов: образовательные программы, направления,
-- уровни, навыки, пререквизиты (схема edu)
-- ---------------------------------------------------------------------
-- Источник модели: переписка с Danila 2026-12-14 (состав таблиц утверждён: «да»), код
--   services/gamification_api/programs.py; образец — каталог элективных дисциплин (КЭД) вузов РК и
--   каталоги Coursera / Stepik
-- Стандарт оформления: db-postgre-designer · references/rules.md
-- Дата создания:   2026-12-14
-- Дата обновления: 2026-12-14
-- Загрузка: после edu.sql и app-ext.sql, затем edu-classification-init-data.sql. Идемпотентно
--   (IF NOT EXISTS): приложение накатывает файл при каждом старте, в том числе на уже рабочую базу.
-- Решения по классам таблиц:
--   · degree_type, course_level_type, discipline_cycle_type, discipline_component_type,
--     program_course_state — справочники-перечисления, id smallint (init-data)
--   · study_program, course_category, skill — бизнес-сущность · справочник-общий, id integer, code
--     (пополняет администратор)
--   · study_program_course_rel, course_prerequisite_rel, course_skill_rel — связочные, id integer
--   · study_program_course_rel: цикл, компонент, семестр и состояние — атрибуты пары «программа–курс»
--     (один курс бывает обязательным в одной программе и по выбору в другой), в UQ не входят
--   · course_prerequisite_rel.is_strict — атрибут пары: строгий пререквизит или рекомендуемый
-- Изменения существующих таблиц:
--   · edu.course + course_category_id, course_level_type_id
--   · edu.study_group + study_program_id, study_term_no
-- Намеренно НЕ моделируется:
--   · «пройден ли пререквизит» — вычисляется из gam.task_progress (доля решённых задач курса)
--   · история решений по включению — общий edu.audit_log
-- Осознанные расхождения с rules.md:
--   · PK, FK и CHECK объявлены внутри CREATE TABLE (как у схемы exp в app-ext.sql): иначе файл
--     не повторить на уже рабочей базе
--   · course.course_category_id, course.course_level_type_id, study_group.study_program_id,
--     study_group.study_term_no, study_program_course_rel.decided_person_id — nullable:
--     0..1-связь, NULL — фаза жизненного цикла (курс ещё не классифицирован, группа без программы,
--     решения по предложению ещё нет)
--   · course_category.icon_code, color_code — varchar(50): размер делегирован Danila («как считаешь нужным»)
--   · name_kz справочников-общих приложение пока заполняет русским названием (перевод позже)
-- Открытые вопросы:
--   · нет
-- =====================================================================

-- Уровень образования
CREATE TABLE IF NOT EXISTS edu.degree_type (
    id           smallint NOT NULL,
    name_ru      varchar(255) NOT NULL,
    name_kz      varchar(255) NOT NULL,
    description  varchar(2048) STORAGE EXTERNAL NOT NULL,
    is_active    boolean NOT NULL DEFAULT true,
    create_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by    varchar(255) NOT NULL,
    update_by    varchar(255) NOT NULL,
    CONSTRAINT pk_degree_type_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_degree_type_name_ru ON edu.degree_type (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_degree_type_name_kz ON edu.degree_type (name_kz);

COMMENT ON TABLE  edu.degree_type IS 'Уровень образования. Класс: справочник-перечисление';
COMMENT ON COLUMN edu.degree_type.id IS 'Уровень образования_ID';
COMMENT ON COLUMN edu.degree_type.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.degree_type.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.degree_type.description IS 'Описание';
COMMENT ON COLUMN edu.degree_type.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.degree_type.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.degree_type.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.degree_type.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.degree_type.update_by IS 'Пользователь-редактор';

-- Уровень сложности курса
CREATE TABLE IF NOT EXISTS edu.course_level_type (
    id           smallint NOT NULL,
    name_ru      varchar(255) NOT NULL,
    name_kz      varchar(255) NOT NULL,
    description  varchar(2048) STORAGE EXTERNAL NOT NULL,
    is_active    boolean NOT NULL DEFAULT true,
    create_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by    varchar(255) NOT NULL,
    update_by    varchar(255) NOT NULL,
    CONSTRAINT pk_course_level_type_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_course_level_type_name_ru ON edu.course_level_type (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_course_level_type_name_kz ON edu.course_level_type (name_kz);

COMMENT ON TABLE  edu.course_level_type IS 'Уровень сложности курса. Класс: справочник-перечисление';
COMMENT ON COLUMN edu.course_level_type.id IS 'Уровень сложности курса_ID';
COMMENT ON COLUMN edu.course_level_type.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.course_level_type.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.course_level_type.description IS 'Описание';
COMMENT ON COLUMN edu.course_level_type.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.course_level_type.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.course_level_type.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.course_level_type.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.course_level_type.update_by IS 'Пользователь-редактор';

-- Цикл дисциплин
CREATE TABLE IF NOT EXISTS edu.discipline_cycle_type (
    id           smallint NOT NULL,
    name_ru      varchar(255) NOT NULL,
    name_kz      varchar(255) NOT NULL,
    description  varchar(2048) STORAGE EXTERNAL NOT NULL,
    is_active    boolean NOT NULL DEFAULT true,
    create_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by    varchar(255) NOT NULL,
    update_by    varchar(255) NOT NULL,
    CONSTRAINT pk_discipline_cycle_type_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_discipline_cycle_type_name_ru ON edu.discipline_cycle_type (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_discipline_cycle_type_name_kz ON edu.discipline_cycle_type (name_kz);

COMMENT ON TABLE  edu.discipline_cycle_type IS 'Цикл дисциплин. Класс: справочник-перечисление';
COMMENT ON COLUMN edu.discipline_cycle_type.id IS 'Цикл дисциплин_ID';
COMMENT ON COLUMN edu.discipline_cycle_type.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.discipline_cycle_type.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.discipline_cycle_type.description IS 'Описание';
COMMENT ON COLUMN edu.discipline_cycle_type.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.discipline_cycle_type.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.discipline_cycle_type.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.discipline_cycle_type.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.discipline_cycle_type.update_by IS 'Пользователь-редактор';

-- Компонент дисциплины
CREATE TABLE IF NOT EXISTS edu.discipline_component_type (
    id           smallint NOT NULL,
    name_ru      varchar(255) NOT NULL,
    name_kz      varchar(255) NOT NULL,
    description  varchar(2048) STORAGE EXTERNAL NOT NULL,
    is_active    boolean NOT NULL DEFAULT true,
    create_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by    varchar(255) NOT NULL,
    update_by    varchar(255) NOT NULL,
    CONSTRAINT pk_discipline_component_type_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_discipline_component_type_name_ru ON edu.discipline_component_type (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_discipline_component_type_name_kz ON edu.discipline_component_type (name_kz);

COMMENT ON TABLE  edu.discipline_component_type IS 'Компонент дисциплины. Класс: справочник-перечисление';
COMMENT ON COLUMN edu.discipline_component_type.id IS 'Компонент дисциплины_ID';
COMMENT ON COLUMN edu.discipline_component_type.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.discipline_component_type.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.discipline_component_type.description IS 'Описание';
COMMENT ON COLUMN edu.discipline_component_type.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.discipline_component_type.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.discipline_component_type.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.discipline_component_type.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.discipline_component_type.update_by IS 'Пользователь-редактор';

-- Состояние включения курса в программу
CREATE TABLE IF NOT EXISTS edu.program_course_state (
    id           smallint NOT NULL,
    name_ru      varchar(255) NOT NULL,
    name_kz      varchar(255) NOT NULL,
    description  varchar(2048) STORAGE EXTERNAL NOT NULL,
    is_active    boolean NOT NULL DEFAULT true,
    create_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at    timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by    varchar(255) NOT NULL,
    update_by    varchar(255) NOT NULL,
    CONSTRAINT pk_program_course_state_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_program_course_state_name_ru ON edu.program_course_state (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_program_course_state_name_kz ON edu.program_course_state (name_kz);

COMMENT ON TABLE  edu.program_course_state IS 'Состояние включения курса в программу. Класс: справочник-перечисление';
COMMENT ON COLUMN edu.program_course_state.id IS 'Состояние включения курса в программу_ID';
COMMENT ON COLUMN edu.program_course_state.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.program_course_state.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.program_course_state.description IS 'Описание';
COMMENT ON COLUMN edu.program_course_state.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.program_course_state.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.program_course_state.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.program_course_state.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.program_course_state.update_by IS 'Пользователь-редактор';

-- Образовательная программа
CREATE TABLE IF NOT EXISTS edu.study_program (
    id              integer NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    code            varchar(50) NOT NULL,
    name_ru         varchar(255) NOT NULL,
    name_kz         varchar(255) NOT NULL,
    desc_ru         varchar(2048) STORAGE EXTERNAL,
    desc_kz         varchar(2048) STORAGE EXTERNAL,
    degree_type_id  smallint NOT NULL,
    total_credits   smallint NOT NULL DEFAULT 240,
    term_count      smallint NOT NULL DEFAULT 8,
    is_active       boolean NOT NULL DEFAULT true,
    create_at       timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at       timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by       varchar(255) NOT NULL,
    update_by       varchar(255) NOT NULL,
    create_app      varchar(255) NOT NULL,
    update_app      varchar(255) NOT NULL,
    CONSTRAINT pk_study_program_id PRIMARY KEY (id),
    CONSTRAINT fk_study_program_degree_type FOREIGN KEY (degree_type_id) REFERENCES edu.degree_type(id),
    CONSTRAINT ck_study_program_total_credits CHECK (total_credits BETWEEN 1 AND 400),
    CONSTRAINT ck_study_program_term_count CHECK (term_count BETWEEN 1 AND 12)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_study_program_code ON edu.study_program (code);
CREATE UNIQUE INDEX IF NOT EXISTS uq_study_program_name_ru ON edu.study_program (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_study_program_name_kz ON edu.study_program (name_kz);

COMMENT ON TABLE  edu.study_program IS 'Образовательная программа. Класс: бизнес-сущность · справочник-общий';
COMMENT ON COLUMN edu.study_program.id IS 'Образовательная программа_ID';
COMMENT ON COLUMN edu.study_program.code IS 'Код';
COMMENT ON COLUMN edu.study_program.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.study_program.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.study_program.desc_ru IS 'Описание RU (NULL = нет)';
COMMENT ON COLUMN edu.study_program.desc_kz IS 'Описание KZ (NULL = нет)';
COMMENT ON COLUMN edu.study_program.degree_type_id IS 'Уровень образования_ID';
COMMENT ON COLUMN edu.study_program.total_credits IS 'Кредитов (ECTS) за всё обучение';
COMMENT ON COLUMN edu.study_program.term_count IS 'Число семестров обучения';
COMMENT ON COLUMN edu.study_program.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.study_program.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.study_program.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.study_program.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.study_program.update_by IS 'Пользователь-редактор';
COMMENT ON COLUMN edu.study_program.create_app IS 'Приложение-создатель';
COMMENT ON COLUMN edu.study_program.update_app IS 'Приложение-редактор';

-- Направление курса
CREATE TABLE IF NOT EXISTS edu.course_category (
    id          integer NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    code        varchar(50) NOT NULL,
    name_ru     varchar(255) NOT NULL,
    name_kz     varchar(255) NOT NULL,
    desc_ru     varchar(2048) STORAGE EXTERNAL,
    desc_kz     varchar(2048) STORAGE EXTERNAL,
    icon_code   varchar(50) NOT NULL,
    color_code  varchar(50) NOT NULL,
    sort_order  smallint NOT NULL,
    is_active   boolean NOT NULL DEFAULT true,
    create_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by   varchar(255) NOT NULL,
    update_by   varchar(255) NOT NULL,
    create_app  varchar(255) NOT NULL,
    update_app  varchar(255) NOT NULL,
    CONSTRAINT pk_course_category_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_course_category_code ON edu.course_category (code);
CREATE UNIQUE INDEX IF NOT EXISTS uq_course_category_name_ru ON edu.course_category (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_course_category_name_kz ON edu.course_category (name_kz);

COMMENT ON TABLE  edu.course_category IS 'Направление курса. Класс: бизнес-сущность · справочник-общий';
COMMENT ON COLUMN edu.course_category.id IS 'Направление курса_ID';
COMMENT ON COLUMN edu.course_category.code IS 'Код';
COMMENT ON COLUMN edu.course_category.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.course_category.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.course_category.desc_ru IS 'Описание RU (NULL = нет)';
COMMENT ON COLUMN edu.course_category.desc_kz IS 'Описание KZ (NULL = нет)';
COMMENT ON COLUMN edu.course_category.icon_code IS 'Значок направления (эмодзи)';
COMMENT ON COLUMN edu.course_category.color_code IS 'Цвет направления в интерфейсе (ключ палитры --q-*)';
COMMENT ON COLUMN edu.course_category.sort_order IS 'Порядок сортировки (UI)';
COMMENT ON COLUMN edu.course_category.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.course_category.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.course_category.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.course_category.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.course_category.update_by IS 'Пользователь-редактор';
COMMENT ON COLUMN edu.course_category.create_app IS 'Приложение-создатель';
COMMENT ON COLUMN edu.course_category.update_app IS 'Приложение-редактор';

-- Навык
CREATE TABLE IF NOT EXISTS edu.skill (
    id          integer NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    code        varchar(50) NOT NULL,
    name_ru     varchar(255) NOT NULL,
    name_kz     varchar(255) NOT NULL,
    is_active   boolean NOT NULL DEFAULT true,
    create_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by   varchar(255) NOT NULL,
    update_by   varchar(255) NOT NULL,
    create_app  varchar(255) NOT NULL,
    update_app  varchar(255) NOT NULL,
    CONSTRAINT pk_skill_id PRIMARY KEY (id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_skill_code ON edu.skill (code);
CREATE UNIQUE INDEX IF NOT EXISTS uq_skill_name_ru ON edu.skill (name_ru);
CREATE UNIQUE INDEX IF NOT EXISTS uq_skill_name_kz ON edu.skill (name_kz);

COMMENT ON TABLE  edu.skill IS 'Навык. Класс: бизнес-сущность · справочник-общий';
COMMENT ON COLUMN edu.skill.id IS 'Навык_ID';
COMMENT ON COLUMN edu.skill.code IS 'Код';
COMMENT ON COLUMN edu.skill.name_ru IS 'Наименование RU';
COMMENT ON COLUMN edu.skill.name_kz IS 'Наименование KZ';
COMMENT ON COLUMN edu.skill.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.skill.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.skill.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.skill.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.skill.update_by IS 'Пользователь-редактор';
COMMENT ON COLUMN edu.skill.create_app IS 'Приложение-создатель';
COMMENT ON COLUMN edu.skill.update_app IS 'Приложение-редактор';

-- Курс в образовательной программе
CREATE TABLE IF NOT EXISTS edu.study_program_course_rel (
    id                            integer NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    study_program_id              integer NOT NULL,
    course_id                     bigint NOT NULL,
    discipline_cycle_type_id      smallint NOT NULL,
    discipline_component_type_id  smallint NOT NULL,
    program_course_state_id       smallint NOT NULL DEFAULT 1,
    term_no                       smallint NOT NULL,
    review_note                   varchar(2048) STORAGE EXTERNAL,
    proposed_person_id            bigint NOT NULL,
    decided_person_id             bigint NULL,
    is_active                     boolean NOT NULL DEFAULT true,
    create_at                     timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at                     timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by                     varchar(255) NOT NULL,
    update_by                     varchar(255) NOT NULL,
    create_app                    varchar(255) NOT NULL,
    update_app                    varchar(255) NOT NULL,
    CONSTRAINT pk_study_program_course_rel_id PRIMARY KEY (id),
    CONSTRAINT fk_study_program_course_rel_study_program FOREIGN KEY (study_program_id) REFERENCES edu.study_program(id),
    CONSTRAINT fk_study_program_course_rel_course FOREIGN KEY (course_id) REFERENCES edu.course(id),
    CONSTRAINT fk_study_program_course_rel_discipline_cycle_type FOREIGN KEY (discipline_cycle_type_id) REFERENCES edu.discipline_cycle_type(id),
    CONSTRAINT fk_study_program_course_rel_discipline_component_type FOREIGN KEY (discipline_component_type_id) REFERENCES edu.discipline_component_type(id),
    CONSTRAINT fk_study_program_course_rel_program_course_state FOREIGN KEY (program_course_state_id) REFERENCES edu.program_course_state(id),
    CONSTRAINT fk_study_program_course_rel_person_proposed FOREIGN KEY (proposed_person_id) REFERENCES edu.person(id),
    CONSTRAINT fk_study_program_course_rel_person_decided FOREIGN KEY (decided_person_id) REFERENCES edu.person(id),
    CONSTRAINT ck_study_program_course_rel_term_no CHECK (term_no BETWEEN 1 AND 12)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_study_program_course_rel ON edu.study_program_course_rel (study_program_id, course_id);
CREATE INDEX IF NOT EXISTS ix_study_program_course_rel_course_id ON edu.study_program_course_rel (course_id);

COMMENT ON TABLE  edu.study_program_course_rel IS 'Курс в образовательной программе. Класс: бизнес-сущность · связочная';
COMMENT ON COLUMN edu.study_program_course_rel.id IS 'Курс в образовательной программе_ID';
COMMENT ON COLUMN edu.study_program_course_rel.study_program_id IS 'Образовательная программа_ID';
COMMENT ON COLUMN edu.study_program_course_rel.course_id IS 'Курс_ID';
COMMENT ON COLUMN edu.study_program_course_rel.discipline_cycle_type_id IS 'Цикл дисциплин_ID';
COMMENT ON COLUMN edu.study_program_course_rel.discipline_component_type_id IS 'Компонент дисциплины_ID';
COMMENT ON COLUMN edu.study_program_course_rel.program_course_state_id IS 'Состояние включения курса в программу_ID';
COMMENT ON COLUMN edu.study_program_course_rel.term_no IS 'Семестр обучения по плану программы';
COMMENT ON COLUMN edu.study_program_course_rel.review_note IS 'Комментарий администратора к решению (NULL = нет)';
COMMENT ON COLUMN edu.study_program_course_rel.proposed_person_id IS 'Пользователь (кто предложил)_ID';
COMMENT ON COLUMN edu.study_program_course_rel.decided_person_id IS 'Пользователь (кто утвердил или отклонил)_ID (NULL = решения ещё нет)';
COMMENT ON COLUMN edu.study_program_course_rel.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.study_program_course_rel.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.study_program_course_rel.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.study_program_course_rel.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.study_program_course_rel.update_by IS 'Пользователь-редактор';
COMMENT ON COLUMN edu.study_program_course_rel.create_app IS 'Приложение-создатель';
COMMENT ON COLUMN edu.study_program_course_rel.update_app IS 'Приложение-редактор';

-- Пререквизит курса
CREATE TABLE IF NOT EXISTS edu.course_prerequisite_rel (
    id                      integer NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    course_id               bigint NOT NULL,
    prerequisite_course_id  bigint NOT NULL,
    is_strict               boolean NOT NULL DEFAULT false,
    is_active               boolean NOT NULL DEFAULT true,
    create_at               timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at               timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by               varchar(255) NOT NULL,
    update_by               varchar(255) NOT NULL,
    create_app              varchar(255) NOT NULL,
    update_app              varchar(255) NOT NULL,
    CONSTRAINT pk_course_prerequisite_rel_id PRIMARY KEY (id),
    CONSTRAINT fk_course_prerequisite_rel_course FOREIGN KEY (course_id) REFERENCES edu.course(id),
    CONSTRAINT fk_course_prerequisite_rel_course_prerequisite FOREIGN KEY (prerequisite_course_id) REFERENCES edu.course(id),
    CONSTRAINT ck_course_prerequisite_rel_self CHECK (course_id <> prerequisite_course_id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_course_prerequisite_rel ON edu.course_prerequisite_rel (course_id, prerequisite_course_id);
CREATE INDEX IF NOT EXISTS ix_course_prerequisite_rel_prerequisite_course_id ON edu.course_prerequisite_rel (prerequisite_course_id);

COMMENT ON TABLE  edu.course_prerequisite_rel IS 'Пререквизит курса. Класс: бизнес-сущность · связочная';
COMMENT ON COLUMN edu.course_prerequisite_rel.id IS 'Пререквизит курса_ID';
COMMENT ON COLUMN edu.course_prerequisite_rel.course_id IS 'Курс_ID';
COMMENT ON COLUMN edu.course_prerequisite_rel.prerequisite_course_id IS 'Курс-пререквизит_ID';
COMMENT ON COLUMN edu.course_prerequisite_rel.is_strict IS 'Признак строгого пререквизита (без него запись невозможна)';
COMMENT ON COLUMN edu.course_prerequisite_rel.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.course_prerequisite_rel.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.course_prerequisite_rel.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.course_prerequisite_rel.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.course_prerequisite_rel.update_by IS 'Пользователь-редактор';
COMMENT ON COLUMN edu.course_prerequisite_rel.create_app IS 'Приложение-создатель';
COMMENT ON COLUMN edu.course_prerequisite_rel.update_app IS 'Приложение-редактор';

-- Навык курса
CREATE TABLE IF NOT EXISTS edu.course_skill_rel (
    id          integer NOT NULL GENERATED BY DEFAULT AS IDENTITY,
    course_id   bigint NOT NULL,
    skill_id    integer NOT NULL,
    is_active   boolean NOT NULL DEFAULT true,
    create_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_at   timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    create_by   varchar(255) NOT NULL,
    update_by   varchar(255) NOT NULL,
    create_app  varchar(255) NOT NULL,
    update_app  varchar(255) NOT NULL,
    CONSTRAINT pk_course_skill_rel_id PRIMARY KEY (id),
    CONSTRAINT fk_course_skill_rel_course FOREIGN KEY (course_id) REFERENCES edu.course(id),
    CONSTRAINT fk_course_skill_rel_skill FOREIGN KEY (skill_id) REFERENCES edu.skill(id)
) TABLESPACE tbs_edu_data;

CREATE UNIQUE INDEX IF NOT EXISTS uq_course_skill_rel ON edu.course_skill_rel (course_id, skill_id);
CREATE INDEX IF NOT EXISTS ix_course_skill_rel_skill_id ON edu.course_skill_rel (skill_id);

COMMENT ON TABLE  edu.course_skill_rel IS 'Навык курса. Класс: бизнес-сущность · связочная';
COMMENT ON COLUMN edu.course_skill_rel.id IS 'Навык курса_ID';
COMMENT ON COLUMN edu.course_skill_rel.course_id IS 'Курс_ID';
COMMENT ON COLUMN edu.course_skill_rel.skill_id IS 'Навык_ID';
COMMENT ON COLUMN edu.course_skill_rel.is_active IS 'Признак активности';
COMMENT ON COLUMN edu.course_skill_rel.create_at IS 'Дата создания';
COMMENT ON COLUMN edu.course_skill_rel.update_at IS 'Дата изменения';
COMMENT ON COLUMN edu.course_skill_rel.create_by IS 'Пользователь-создатель';
COMMENT ON COLUMN edu.course_skill_rel.update_by IS 'Пользователь-редактор';
COMMENT ON COLUMN edu.course_skill_rel.create_app IS 'Приложение-создатель';
COMMENT ON COLUMN edu.course_skill_rel.update_app IS 'Приложение-редактор';

-- ---------------------------------------------------------------------
-- Дополнения существующих таблиц
-- ---------------------------------------------------------------------
ALTER TABLE edu.course      ADD COLUMN IF NOT EXISTS course_category_id   integer NULL;
ALTER TABLE edu.course      ADD COLUMN IF NOT EXISTS course_level_type_id smallint NULL;
ALTER TABLE edu.study_group ADD COLUMN IF NOT EXISTS study_program_id     integer NULL;
ALTER TABLE edu.study_group ADD COLUMN IF NOT EXISTS study_term_no        smallint NULL;
DO $$ BEGIN
    ALTER TABLE edu.course ADD CONSTRAINT fk_course_course_category
        FOREIGN KEY (course_category_id) REFERENCES edu.course_category(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE edu.course ADD CONSTRAINT fk_course_course_level_type
        FOREIGN KEY (course_level_type_id) REFERENCES edu.course_level_type(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE edu.study_group ADD CONSTRAINT fk_study_group_study_program
        FOREIGN KEY (study_program_id) REFERENCES edu.study_program(id);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
DO $$ BEGIN
    ALTER TABLE edu.study_group ADD CONSTRAINT ck_study_group_study_term_no CHECK (study_term_no BETWEEN 1 AND 12);
EXCEPTION WHEN duplicate_object THEN NULL; END $$;
COMMENT ON COLUMN edu.course.course_category_id IS 'Направление курса_ID (NULL = курс ещё не классифицирован)';
COMMENT ON COLUMN edu.course.course_level_type_id IS 'Уровень сложности курса_ID (NULL = не задан)';
COMMENT ON COLUMN edu.study_group.study_program_id IS 'Образовательная программа_ID (NULL = группа без программы)';
COMMENT ON COLUMN edu.study_group.study_term_no IS 'Текущий семестр обучения группы по плану программы (NULL = не задан)';
