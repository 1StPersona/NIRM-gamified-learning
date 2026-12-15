/**
 * Создаёт анонимную Google Форму «Questory: короткая анонимная анкета» и таблицу для ответов.
 * Сгенерировано из analysis/survey_items.py, руками не править.
 *
 * Как запустить:
 *  1. Откройте https://script.google.com под своим Google-аккаунтом → «Новый проект».
 *  2. Удалите текст в редакторе, вставьте этот файл целиком, нажмите «Сохранить».
 *  3. Выберите функцию createQuestorySurvey и нажмите «Выполнить», разрешите доступ к Формам и Таблицам.
 *  4. В «Журнале выполнения» появятся две ссылки: для респондентов и для редактирования.
 */
function createQuestorySurvey() {
  var form = FormApp.create("Questory: короткая анонимная анкета");
  form.setDescription("Это опрос для магистерского исследования о геймифицированном обучении программированию на платформе Questory. Он занимает около 5 минут.\n\nОпрос анонимный: мы не собираем имя, email, номер группы и другие данные, по которым можно вас узнать. Участие добровольное, любой вопрос, кроме согласия, можно пропустить, а заполнение можно прервать в любой момент. Ответы используются только в обобщённом виде (средние, доли) в магистерской диссертации и научных публикациях.\n\nПожалуйста, отвечайте честно: критика для исследования так же ценна, как похвала.");
  // Анонимность: email не собирается, вход в Google не требуется.
  if (typeof form.setEmailCollectionType === 'function') {
    form.setEmailCollectionType(FormApp.EmailCollectionType.DO_NOT_COLLECT);
  } else {
    form.setCollectEmail(false);
  }
  form.setLimitOneResponsePerUser(false);  // true потребовало бы входа в Google
  form.setRequireLogin && form.setRequireLogin(false);
  form.setAllowResponseEdits(false);
  form.setShowLinkToRespondAgain(false);
  form.setPublishingSummary(false);
  form.setProgressBar(true);
  form.setConfirmationMessage("Спасибо! Ваши ответы записаны анонимно.");

  var consent = form.addMultipleChoiceItem().setTitle("Согласие на участие").setRequired(true);

  var p1 = form.addPageBreakItem().setTitle('1. О вас');
  form.addMultipleChoiceItem().setTitle("Кто вы?").setChoiceValues(["Магистрант(ка) или студент(ка)", "Работаю и учусь (курсы, обучение в компании, самообразование)", "Преподаватель или наставник", "Другое"]);
  form.addMultipleChoiceItem().setTitle("Ваш опыт программирования").setChoiceValues(["Нет опыта", "Меньше 1 года", "1–3 года", "Больше 3 лет"]);
  form.addMultipleChoiceItem().setTitle("Сколько вы пользовались Questory?").setChoiceValues(["Один раз, до 30 минут", "Один раз, больше 30 минут", "Несколько раз в течение недели", "Больше недели"]);
  form.addCheckboxItem().setTitle("Что вы попробовали на платформе? (можно несколько)").setChoiceValues(["Задачи «что выведет программа»", "Код-арена (код управляет змейкой или роботом)", "Курсы и теория", "Таблица лидеров", "Уровни, очки опыта и значки"]);

  form.addPageBreakItem().setTitle('2. Ваши впечатления').setHelpText("1 — совсем не согласен(на), 3 — нейтрально, 5 — полностью согласен(на)");
  form.addGridItem().setTitle("Насколько вы согласны с утверждениями?")
    .setRows(["Интерфейс Questory понятен, разобраться было легко.", "Мне было трудно найти в приложении то, что нужно.", "Я быстро понимал(а), что нужно сделать, чтобы решить задачу.", "Решать задачи на платформе было интересно.", "Занятия на платформе показались мне скучными.", "Мне хотелось решить ещё одну задачу, даже когда можно было остановиться.", "Задачи помогли мне лучше понять материал.", "Я узнал(а) или закрепил(а) что-то новое в программировании.", "Мгновенная проверка ответа помогала мне учиться на ошибках.", "Игровой формат мотивировал меня заниматься больше, чем обычный курс или учебник.", "Я бы предпочёл(ла) учиться в таком формате, а не только по лекциям и учебнику.", "Я бы продолжил(а) пользоваться платформой, если бы она была в моём курсе."])
    .setColumns(["1 — совсем не согласен", "2", "3 — нейтрально", "4", "5 — полностью согласен"]);

  form.addPageBreakItem().setTitle('3. Игровые элементы');
  form.addGridItem().setTitle("Насколько каждый элемент помогал или мотивировал вас?")
    .setRows(["Очки опыта (XP) и уровни", "Значки (достижения)", "Серия дней подряд", "Таблица лидеров", "Код-арена (код управляет змейкой или роботом)", "Подбор задач под мой уровень"])
    .setColumns(["1 — совсем не помогал", "2", "3", "4", "5 — очень помогал", "Не пробовал(а)"]);
  form.addScaleItem().setTitle("Сравнение с другими в таблице лидеров меня скорее…").setBounds(1, 5).setLabels("демотивировало", "мотивировало");

  form.addPageBreakItem().setTitle('4. Ваше мнение своими словами');
  form.addParagraphTextItem().setTitle("Что вам больше всего понравилось в Questory?");
  form.addParagraphTextItem().setTitle("Что мешало или что стоит улучшить?");

  // Без согласия анкета сразу завершается.
  consent.setChoices([
    consent.createChoice("Мне есть 18 лет, я прочитал(а) описание и согласен(на) участвовать", p1),
    consent.createChoice("Не согласен(на) участвовать", FormApp.PageNavigationType.SUBMIT)
  ]);

  var ss = SpreadsheetApp.create("Questory: короткая анонимная анкета (ответы)");
  form.setDestination(FormApp.DestinationType.SPREADSHEET, ss.getId());
  if (typeof form.setPublished === 'function') { form.setPublished(true); }
  form.setAcceptingResponses(true);

  Logger.log('Ссылка для респондентов: ' + form.getPublishedUrl());
  Logger.log('Редактирование формы:   ' + form.getEditUrl());
  Logger.log('Таблица ответов:        ' + ss.getUrl());
}
