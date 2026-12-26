# llm-localizator — دليل للأشخاص

هذا الدليل موجّه إلى الشخص المسؤول عن ترجمة التطبيق وتوطينه: ما الذي يجب أن يقرّره، وما
الذي يشغّله، وكيف يقرأ النتائج. للوكلاء قواعدهم الخاصة في `llm-localizator help agent`.
يمكنك عرض هذا الملف في أي وقت باستخدام `llm-localizator help human`.

## اطلب من وكيل البرمجة

لا يلزمك تشغيل كل أمر بنفسك. ثبّت الأداة مرة واحدة، ثم اطلب من الوكيل في محرّرك (Cursor
أو Claude Code أو Copilot أو غيرها) أن يتولّى الربط والفحوص. الصق شيئًا مثل:

> llm-localizator is already installed for this project. Run
> `llm-localizator help agent` and follow that guide, then run
> `llm-localizator guide` and tell me the next step. Ask me before changing
> files, installing runtimes, starting servers, or using a cloud engine.

جرّب الأداة قبل ربط تطبيقك: `llm-localizator demo` (فحوص سريعة) أو
`llm-localizator demo --web` (واجهة المراجعة على العرض التوضيحي المدمج مع لقطات الشاشة).

يطلب دليل الوكيل منه أن يسألك قبل أن يلمس تطبيقك. ويبقى القرار لك في اختيار اللغات
والمسرد، ومن يكتب النصوص (`approach`)، وما الذي يُنشر.

اختياري: `llm-localizator skill install` (بموافقتك) يضيف إلى المستودع مهارات قصيرة لكي
يختار الوكيل الوصفة الصحيحة في المرة التالية.

## 1. اختر طريقة الترجمة

شغّل `llm-localizator guide <project>` (أو افتح `llm-localizator web`). أول الأسئلة: ما
اللغات التي تريدها، ومن يكتب الترجمات. يعرض `llm-localizator approach <project>`
الخيارات مع توصية تناسب جهازك، ويحفظ `--set <id>` اختيارك.

| الطريقة | اخترها عندما | التكلفة |
|---|---|---|
| `local`: نموذج محلي في قائمة انتظار | نص خاص، لا ميزانية، ووحدة معالجة رسومات متاحة. | مجانية؛ بطيئة (من دقائق إلى ساعات) |
| `cloud`: نموذج سحابي بحدّ إنفاق | لا توجد وحدة رسومات، أو نصوص كثيرة، أو موعد نهائي؛ ويمكن أن يغادر النص الجهاز. | مدفوعة؛ سريعة |
| `agent`: يكتبها وكيل البرمجة لديك | نصوص قليلة، ووكيل يعمل بالفعل في المستودع، ولا يوجد نموذج محلي. | رموز الوكيل؛ دون إعداد نموذج |
| `human`: مترجمون بشريون | نصوص قانونية أو تسويقية أو خاصة بالعلامة، أو لغة لا تستطيع التحقق منها. | وقتهم |
| `hybrid`: مسودة آلية ومراجعة بشرية | اللغات التي تصل إلى المستخدمين: المسودات سريعة، والمراجعة تلتقط أخطاء الكلمة الواحدة. | مختلطة |

`hybrid` هو الخيار الآمن لكل ما يقرؤه المستخدمون. فالتقييمات الآلية لا تلتقط كل خطأ في
كلمة واحدة (القسم 6).

## 2. قرارات لا يتخذها أحد غيرك

- **اللغات التي تنشرها** (`[locales] targets`) وأيّها **مجمّدة**: تُبقى فقط لفحص التخطيط،
  مثل الصينية للرموز الطويلة أو العربية للكتابة من اليمين إلى اليسار. تتخطّى عمليات
  التشغيل الافتراضية اللغات المجمّدة.
- **مصطلحات المسرد**: الكلمة المعتمدة لكل مصطلح في المنتج، إلى جانب الصيغ الممنوعة.
  يقترح `llm-localizator glossary-propose` مرشّحين، ويقترح
  `llm-localizator glossary-learn <project> --locale pl` قواعد من تصحيحات أجراها أشخاص
  ووكلاء أكثر من مرة (zaoferuj → zapowiedź). أنت تؤكّد كل واحدة؛ لا يُضاف شيء إلى المسرد
  من تلقاء نفسه.
- **المسودات المحتجزة.** الترجمة التي يقل تقييمها عن `[quality] write_floor`، أو إعادة
  التشغيل التي لا تتفوّق على الموجود، تُحفظ مسودةً بدلًا من كتابتها. راجع المسودات في
  المحرّر على الويب (`llm-localizator draft list`) واقبلها أو ارفضها.
- **مراجعة** التسميات القصيرة والأزرار في كل لغة تنشرها.
- **هل يُسمح للوكيل بتعديل مستودع التطبيق**، أو تثبيت بيئة التشغيل، أو تشغيل خادم تطبيقك
  لجولة الفحص. يُطلب من الوكلاء أن يسألوك أولًا.
- **تغيير النموذج** لا يحدث إلا بعد مقارنة بين النماذج (`llm-localizator bakeoff`، ADR-12).

## 3. سير العمل

```bash
llm-localizator demo                              # optional: try the bundled fixture first
llm-localizator init                              # detect the catalogues, write .llm-localize.toml
llm-localizator approach <project> --set hybrid   # who writes the translations
llm-localizator runtime install <project>         # plain JS apps: the shipped i18n.js ([web] runtime_path)
# wire the UI: i18n.t('key') / data-i18n (agents follow `help agent` section 3)
llm-localizator check-keys <project>              # every used key exists; en-XX current
llm-localizator check-roundtrip <project>         # saving keeps everything in your message files
llm-localizator translate <project>               # queued (tqdaemon); `tq status` to watch
llm-localizator validate <project>                # catalogue checks
llm-localizator validate <project> --changed-only # after a PR: only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only
llm-localizator hardcoded-hunt <project> --serve  # en-XX crawl: what is still English on screen
llm-localizator capture-screens <project> start --mode new --serve  # screenshot every string; layout per language
llm-localizator web                               # review and fix in the editor
llm-localizator cycle <project>                   # all of the checks above in one report
llm-localizator review-risk <project> --locale pl # the translations to read first
```

يخبرك `llm-localizator guide` دائمًا بالخطوة التالية، ويكيّفها مع طريقتك.

**قبل عملية كبيرة وبعدها.** يعرض `preview <project>` النصوص التي ستُترجم وسبب ذلك وأقصى تكلفة ممكنة، ثم يترجم
`translate <project> --preview ID` تلك النصوص تحديدًا. ويعرض `undo <project> --run last` ما غيّرته آخر عملية، ويعيد `--confirm`
النصوص السابقة. ويبقى ما غيّره الأشخاص لاحقًا. كلاهما متاح أيضًا في تطبيق الويب.

## 4. قراءة النتائج

**`check-keys`.**
- `missing`: يستخدم الكود مفتاحًا غير موجود في `en.json`؛ فتعرض الصفحة المفتاح كما هو.
- `unused`: مفتاح في `en.json` لا يستخدمه شيء.
- `stale en-XX`: شغّل `llm-localizator pseudo <project> --locale en-XX`.

**`check-roundtrip`.** يجب أن يحافظ حفظ الترجمة على التعليقات والترتيب وكل المحتوى الآخر في ملفات الرسائل.
- `loses`: لا يُكتب هذا الملف حتى تقرّر. تعمل الملفات الأخرى كالمعتاد. عدّل الملف، أو اقبل الفقدان عبر
  `[catalog] allow_lossy_writes = true`.
- `info … kept but not translated`: يحتوي التنسيق على قواعد لا تستطيع الأداة ترجمتها؛ فتبقى كما هي.
- `plural` (التشيكية والسلوفاكية): حفظ إصدار أقدم صيغة جمع خاطئة. ترجم هذه النصوص من جديد.

**`validate`.** الأخطاء تمنع النشر؛ والتحذيرات تستحق نظرة.

| الرمز | الخطورة | المعنى |
|---|---|---|
| V01 | خطأ | المفتاح مفقود في لغة ما (متوقّع في اللغات المجمّدة) |
| V03 | خطأ | صيغ الجمع ناقصة في اللغة (البولندية تحتاج one وfew وmany وother) |
| V04 | خطأ | استُخدمت صيغة ممنوعة من المسرد، أو تفتقد تسمية كاملة كلمتها المعتمدة |
| V13 | تحذير | مصطلح معتمد من المسرد غائب عن جملة |
| V43 | خطأ | الترجمة محاطة بعلامات اقتباس |
| V46 | خطأ | تسمية قصيرة عادت بجملة طويلة (كرّر النموذج تعليماته) |
| V47 | خطأ | تغيّرت بنية ICU (صار `select` إلى `plural`، أو اختفى فرع) |
| V48 | تحذير | مصطلح واحد من المسرد يُترجم بأكثر من طريقة في التطبيق |
| V49 | خطأ | تسرّب وصف التطبيق إلى الترجمة |
| V50 | خطأ | ترميز غير موجود في المصدر (`**`، علامات الاقتباس المائلة)، أو نص خرج من رسالة ICU |
| V51 | خطأ | حُذف رمز في البداية (`~` أو `≈` أو `<`) أو كُتب بالحروف |

**لقطات الشاشة** (التشغيلات ← لقطات الشاشة، أو `capture-screens <project>`): كل نص داخل إطار في الصفحة التي يُستخدم فيها، بكل لغة. افتح لقطة لترى كل نصوصها؛ الإطارات الحمراء ترجمات لا تتسع (مقطوعة، أو تتجاوز حدودها، أو تلتف على أسطر أكثر من الإنجليزية). المشكلات الموجودة أصلًا في الإنجليزية مسألة تصميم لا ترجمة. تعرض الحالة أمر `improve --keys` للنصوص التي يجب تقصيرها. وفي المحرر يعرض *أين يُستخدم هذا النص* الإطارات نفسها. انقر على إطار أو نص في اللقطة لتصحيح الترجمة في مكانها؛ ويعيد *إعادة الإنشاء* التقاط الصفحة (فورًا أو بعد انتهاء الالتقاط الجاري)، ويسمّي *إضافة عنوان ووصف* الشاشة للجميع.

**وضع التوطين** (تطبيقات JavaScript البسيطة مع وقت التشغيل المرفق، على localhost): اضغط *Ctrl+Shift+L* أو انقر على الزر الدائري *Aa* في تطبيقك العامل، ثم انقر *اربط* مرة واحدة، ثم انقر على أي نص لتصحيحه في مكانه (Enter يحفظ). اختر *على الشاشة الأخرى* لفتحه في المحرر على شاشة ثانية مع تفعيل *اتبع التطبيق*. يعني الخط البرتقالي أن التصحيح محفوظ لكن التطبيق ما زال يقدّم نسخة أقدم (حزمة مثبّتة أو بناء)؛ ويصبح أخضر حين يعرضه التطبيق. الإعداد: `docs/web-runtime.md`.

**تقرير جولة الفحص** (`~/.llm_localize/data/<name>/qa/<ts>/index.md`):
- **البقايا**: نص لا يزال بالإنجليزية في وضع en-XX. الصفوف الموسومة *dynamic* ليست في
  الكود المصدري؛ إنها تأتي من الخادم أو من واجهة برمجية، أو هي بيانات مستخدم.
- **التخطيط**، لكل صفحة بالعربية والصينية:
  - اتجاه النص؛
  - النص المقصوص أو الخارج عن الشاشة؛
  - لقطة للصفحة كاملة. انظر إليها: النص مختلط الاتجاه لا يُقاس تلقائيًا.

لإعداد جولة الفحص، صِف تطبيقك مرة واحدة في `[qa]` (`docs/configuration.md#qa`): عنوان
URL الأساسي، والصفحات، وكيف تبدّل الصفحة لغتها، والأمر الذي يشغّلها.

### المراجعة في جدول بيانات

```bash
llm-localizator review-risk <project> --locale pl --format csv   # save the output as review.csv
# fill the decision column: keep, suggestion (take the judge's), or your own text
llm-localizator import-review <project> review.csv --locale pl --dry-run
llm-localizator import-review <project> review.csv --locale pl
```

يمرّ كل صف بالفحوص نفسها التي يمرّ بها `set`، ويُوسم بوصفه تعديلًا بشريًا.

### قبل نشر لغة

- [ ] المسرد مؤكَّد: مصطلحات المنتج معتمدة، ومقترحات `glossary-learn` محسومة.
- [ ] `llm-localizator review-risk <project> --locale pl`: قُرئ كل صف عالي الخطورة.
- [ ] `llm-localizator cycle <project>` لا يبلّغ عن أخطاء تحقق في هذه اللغة.
- [ ] قرأ التسميات القصيرة والأزرار شخص يتحدث اللغة (القسم 6).
- [ ] جولة en-XX لا تُظهر نصًا إنجليزيًا سوى الأسماء والبيانات والوحدات.
- [ ] التخطيط مُراجَع في صفحة لقطات الشاشة (*فقط ما فيه مشكلات في التخطيط*) لكل لغة تُصدرها.
- [ ] أوامر CI في القسم 5 تنجح.

## 5. الإبقاء عليه في CI

**إجراء GitHub قابل لإعادة الاستخدام** (دون نموذج لغوي) — ثبّت وسم إصدار:

```yaml
- uses: actions/checkout@v4
- uses: wwylon/llm-localizator/.github/actions/check@v0.6.15
  with:
    # fail-on-hardcoded: "true"
    # hardcoded-args: "--changed-only --format json"
```

**pre-commit** (الملف `.pre-commit-hooks.yaml` في جذر مستودع llm-localizator):

```yaml
repos:
  - repo: https://github.com/wwylon/llm-localizator
    rev: v0.6.15
    hooks:
      - id: llm-localizator-validate
      # - id: llm-localizator-hardcoded   # --changed-only; needs git
      # - id: llm-localizator-doctor
```

أو أضف هذه الأوامر إلى اختبارات التطبيق. كل منها ينتهي برمز غير صفري عند وجود مشكلة:

```bash
llm-localizator validate <project>        # 1 = errors, 2 = warnings only (--strict: warnings fail too)
llm-localizator validate <project> --changed-only   # only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only --format json
llm-localizator runtime check <project>   # the shipped i18n.js is current and unedited
llm-localizator check-keys <project>      # no missing keys, en-XX not stale
llm-localizator check-roundtrip <project> # 1 = saving would lose something in a message file
```

جميع المدخلات ومسارات العمل ذات المسارين: `docs/ci.md`. خطوة CI التي يجب أن تتسامح مع
التحذيرات تعدّ رمز الخروج 2 نجاحًا.

في واجهة الويب توجد الخيارات نفسها في Ops ← validate / scan / agent-hardcoded
(**Changed only** و**Since** و**Paths**) وفي صفحة Hardcoded strings
(**Changed files only**).

## 6. فخاخ معروفة

- **أخطاء الكلمة الواحدة تجتاز التقييم.** حصلت «Zmniejsz» («صغِّر») بدلًا من «كبِّر»، و«Zrzutka»
  (جمع تبرعات) بدلًا من «تجاهل» على تقييم مرتفع. اقرأ التسميات القصيرة بنفسك.
- **en-XX القديم** يجعل المفاتيح تبدو مكتوبة يدويًا في الكود. أعد توليده عندما يكبر
  `en.json`.
- **اللغات المجمّدة** تُظهر أخطاء V01 «missing» كثيرة. هذا متوقّع؛ فهي لفحص التخطيط.
- **نصوص الخادم ليست في كتالوجاتك.** تظهر رسائل الواجهة البرمجية بوصفها *dynamic* في
  التقرير، وتحتاج إلى تعديل على الخادم.
- **«… is not written: saving would lose …»** يتخطّى التشغيل هذا الملف وينتهي برمز الخروج 1؛ وتُكتب الملفات الأخرى.
  راجع `check-roundtrip` في القسم 4.
- **تنفد ميزانية السحابة أثناء التشغيل.** النصوص المكتملة محفوظة، والباقي ينتظر التشغيل التالي.

## 7. أين توجد الأشياء

- الإعدادات: `.llm-localize.toml` في مستودع التطبيق. المرجع هو `docs/configuration.md`.
- الحالة والتقييمات والسجل والتقارير موجودة في `~/.llm_localize/data/<name>/`.
  لا يُكتب شيء في مستودع التطبيق سوى الكتالوجات، و`i18n.js` إن ثبّتّه.
- لنقل المشاريع إلى حاسوب آخر: `llm-localizator pack` ثم `unpack` هناك. راجع
  `docs/moving-projects.md`.
