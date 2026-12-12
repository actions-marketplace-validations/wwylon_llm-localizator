<p align="center"><img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/logo-512.png" width="96" alt="llm_localizator logo"></p>

<div dir="rtl">

# llm-localizator

[English](README.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Polski](README.pl.md) · **العربية**

<!-- mcp-name: io.github.wwylon/llm-localizator -->

</div>

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/wwylon/llm-localizator/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![PyPI: llm_localizator](https://img.shields.io/pypi/v/llm_localizator.svg)](https://pypi.org/project/llm_localizator/)

<div dir="rtl">

**تطبيقك بكل اللغات، ومراجَع قبل الإصدار.**

يعثر llm-localizator على نصوص الواجهة التي نسي الكود ترجمتها، ويترجمها على معالج الرسوميات (GPU) الخاص بك
(أو عبر Claude أو GPT أو DeepSeek بمفتاحك الخاص)، ويمنع في CI العناصر النائبة وصيغ الجمع المعطوبة في ICU.
يتولى وكيل البرمجة معظم العمل عبر MCP، وأنت توافق في واجهة مراجعة محلية.

تمر نصوص الواجهة المكتوبة مباشرةً في الكود دون أن تلاحظها المراجعة، وتكسر الترجمة الآلية العادية العناصر النائبة مثل `{placeholders}` وصيغ الجمع في ICU،
ولا تظهر التسمية الألمانية الأطول مقطوعةً إلا في الإنتاج. يسرد llm-localizator النوع الأول، ويمنع الثاني في CI دون أي نموذج، ويُبلغ عن الثالث من لقطات الشاشة (على سبيل الاستشارة).

</div>

```bash
pip install llm_localizator
llm-localizator init && llm-localizator translate --locales de && llm-localizator web
```

<div dir="rtl">

ثلاث طرق، والعمليات نفسها خلفها:

</div>

```text
CLI  llm-localizator agent-hardcoded   # list UI text that never went through t()
MCP  llm-localizator mcp               # the same operations as tools for Cursor or Claude Code
Web  llm-localizator web               # review UI on http://127.0.0.1:8770, no account, no upload
```

<div dir="rtl">

الموقع: [llm-localizator.dev](https://llm-localizator.dev/ar/). على PyPI اسم الحزمة `llm_localizator`
(ولا علاقة لها بالحزمة `llm-localize` على PyPI). الأمر هو `llm-localizator`. إذا وفّر عليك الوقت، فنجمة ⭐ تساعد الآخرين على العثور عليه.

</div>

![llm-localizator demo](https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/demo.gif)

<div dir="rtl">

تبقى ملفات الترجمة والمسرد وملاحظات السياق في مستودعك؛ يقرؤها llm-localizator ويكتب الترجمات إليها عبر المسارات التي تحددها في الإعدادات. لا رسوم اشتراك لكل مقعد أو لكل كلمة.

</div>

<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-review.png" width="400" alt="Review UI">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-hardcoded.png" width="400" alt="Hardcoded findings">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-screens.png" width="400" alt="Screenshot of a page with every string boxed and listed">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-engine.png" width="400" alt="Engine picker">
</p>

<div dir="rtl">

## لماذا

- **أداة للعثور على النصوص المكتوبة مباشرةً في الكود وتقيس أداءها بنفسها.** يسرد `agent-hardcoded` نصوص الواجهة التي لم تمر عبر استدعاء ترجمة، مع مستوى ثقة مرتفع أو متوسط أو منخفض لكل نتيجة. تُقاس دقتها على مشاريع مفتوحة المصدر محجوزة لم تُستخدم في ضبطها، وتُوسَم يدويًا دون اطلاع. في آخر سبع جولات محجوزة (136 مشروعًا، 2026-11) **بلغ متوسط الدقة الكلي 0.74** — وقد ضُبطت الأداة لقائمة عمل نظيفة بدلًا من إنذارات كاذبة كثيرة — وبلغ متوسط الاستدعاء الكلي 0.59 (أي أن نحو ثلاث نصوص من كل خمس موسومة تُعثر عليها؛ توقّع بعض الإغفالات، واستخدم المستويات). تُصنَّف JavaScript وTSX وHTML وVue وSvelte وAstro وERB وملفات واجهات XML ومشاهد Godot ضمن المستوى **المدعوم**، وتُفحص 40 لغة وصيغة بالكامل. المستويات والأرقام والثغرات المعروفة: [docs/scanners.md](docs/scanners.md). يوضح الأمر `explain-scan FILE:LINE` سبب الإبلاغ عن سطر أو عدم الإبلاغ عنه.

  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/scanner-accuracy.svg" width="640" alt="Scanner precision and recall on the seven latest held-out rounds: precision 0.65, 0.70, 0.75, 0.80, 0.84, 0.79 and 0.77, recall 0.59, 0.67, 0.59, 0.68, 0.47, 0.51 and 0.61">
- **استوديو محلي للتوطين، وليس مجرد عارض فروقات.** لغات متجاورة، وأدوار، وإسنادات لكل لغة، ومهام لها مواعيد استحقاق، ونشر يتطلب الموافقة فقط، وذاكرة ترجمة، وتحرير المسرد، والسجل، ودرجات الترجمة العكسية — كل ذلك على الحلقة المحلية (loopback)، دون حساب ودون رفع للملفات. تُكتب التعديلات مجددًا إلى صيغ ملفات الكتالوج الأصلية الـ 18.
- **لقطة شاشة لكل نص، بكل لغة.** يمنح `capture-screens` كل نص معرّفًا غير مرئي في لغة الاختبار en-XX، ويفتح صفحاتك في المتصفح ويحيط بكل نص حيثما ظهر، لكل لغة على حدة. يُبلغ عن الترجمات التي لا تتسع (مقطوعة، أو بارزة خارج حدودها، أو تلتف على أكثر من الإنجليزية). يمكن تحديد عمليات التشغيل بعدد من الصفحات، أو إيقافها، أو استئنافها، أو تحديثها للنصوص الجديدة فقط. يرى المراجعون المربعات في المحرر وفي المعرض، ويحصل المترجمون الخارجيون عليها في ملف التصدير المضغوط مع عارض يعمل دون اتصال: [docs/cli.md](docs/cli.md#capture-screens).
- **اختر المحرك الذي يناسب ميزانيتك وعتادك.** يعمل Claude Haiku 5.5 على كل الأدوار دون معالج رسوميات بتكلفة تقارب 0.12 دولارًا لكل مراجعة كاملة لمحلية من 2,300 مفتاح؛ كما يتوفر DeepSeek وOpenAI مدمجين؛ وملفات تعريف Ollama المحلية مُعدّة لمعالجات رسوميات بسعة 4 و8 و16 غيغابايت، وتكلفتها صفر. يختار `llm-localizator engine recommend` محركًا من مفاتيح API المتاحة لديك ومعالج الرسوميات.
- **مُعدّ للأتمتة.** كل أمر يعمل من سطر الأوامر أو من واجهة الويب. يمكن تشغيل عمليات الترجمة الطويلة عبر [tqdaemon](#recommended-run-long-jobs-with-tqdaemon)، ويضبط `check-keys` و`validate` بوابة CI دون أي نموذج، ويمنح `agent-backlog` مع خادم MCP وكلاء البرمجة مهامًا جاهزة للنسخ.

## البداية السريعة

</div>

```bash
pip install llm_localizator
cd your-project
llm-localizator engine recommend     # which engine fits this machine
llm-localizator init                 # write .llm-localize.toml
llm-localizator translate            # translate missing and stale keys
llm-localizator validate             # placeholders, plurals, glossary (no model)
llm-localizator web                  # review UI on http://127.0.0.1:8770
```

<div dir="rtl">

لست متأكدًا مما ينبغي فعله بعد ذلك؟ يطبع `llm-localizator guide` قائمة مراجعة والأمر التالي.
التفاصيل: [docs/getting-started.md](docs/getting-started.md). جرّب العرض التوضيحي المرفق دون ربط مستودعك: `llm-localizator demo` (أو `demo --web`). المشروع التجريبي الثابت:
[`examples/demo-app/`](examples/demo-app/).
لا شيء يلزم تثبيته محليًا: [افتح دليل البدء السريع في Colab](https://colab.research.google.com/github/wwylon/llm-localizator/blob/main/examples/colab/quickstart.ipynb)
(يعمل ضمن جلسة Google الخاصة بك).

CI: إجراء GitHub قابل لإعادة الاستخدام وخطافات pre-commit — [docs/ci.md](docs/ci.md). عند وجود تغييرات غير مُثبَّتة في الشجرة،
يحصر `agent-hardcoded --changed-only` / `validate --changed-only` العمل على الملفات المتغيرة في git.

### اطلب من وكيل البرمجة الخاص بك

يمكنك تجاوز معظم سطر الأوامر بنفسك. بعد التثبيت، الصق هذا النص للوكيل في محررك:

> ثبّت llm-localizator لهذا المشروع (`pip install llm_localizator`).
> شغّل `llm-localizator skill install` (بموافقتي)، ثم اتبع
> `llm-localizator help agent`. يمكنك اختياريًا تجربة `llm-localizator demo` أولًا.
> شغّل `llm-localizator guide` وأخبرني بالخطوة التالية. اسألني قبل تعديل
> الملفات، أو تثبيت أوقات التشغيل، أو تشغيل الخوادم، أو استخدام محرك سحابي.
> أما MCP: `llm-localizator mcp` (راجع docs/agents.md).

الأدلة: [للأشخاص](docs/operator-guide.md) · [لوكلاء البرمجة](docs/agents.md) ·
[لوكلاء البرمجة (الموقع)](https://llm-localizator.dev/for-coding-agents/).

المحركات المحلية تحتاج إلى [Ollama](https://ollama.com): ثبّته، ثم شغّل `ollama serve`، ثم نفّذ `ollama pull` للنموذج الذي يسمّيه المحرك.

### موصى به: شغّل المهام الطويلة عبر tqdaemon

قد تستغرق عملية ترجمة كاملة على نموذج محلي ساعات. نوصي بتثبيت **[tqdaemon](https://tqdaemon.dev/)**، وهو قائمة انتظار مهام مجانية ومرخصة بموجب MIT لمحطات العمل، لتشغيلها.
لا يبدأ كل مهمة إلا عندما تتوفر ذاكرة الوصول العشوائي (RAM) وذاكرة معالج الرسوميات الكافيتان، فلا تتصادم عملية الترجمة مع أعمال الرسوميات الأخرى لديك.
تستمر العمليات بعد إغلاق الطرفية، ويمكنك متابعتها من لوحة التحكم الويب الخاصة بها، أو من واجهة الأوامر `tq`، أو من صفحة **Queue** في هذا التطبيق.

</div>

```bash
pip install tqdaemon
tq start                             # start the daemon
llm-localizator init --taskqueue     # write the queue blueprints for this project
llm-localizator translate            # now queued; `tq status` to watch
```

<div dir="rtl">

**المحركات السحابية وtqdaemon:** اضبط مفتاح API (مثل `ANTHROPIC_API_KEY`) على مستوى النظام، كمتغير مستخدم دائم، لا في الطرفية الحالية فقط. تحصل المهام في الانتظار على متغيرات بيئة عملية tqdaemon، لذا بعد ضبط المفتاح أو تغييره، أعد تشغيل الخدمة من طرفية جديدة
(`tq restart`؛ يرفض الأمر التنفيذ أثناء تشغيل مهام).
[كيفية ضبط المفتاح](docs/configuration.md#setting-an-api-key).

tqdaemon اختياري: بدونه تعمل كل الأوامر في المقدمة. كما يضع في قائمة الانتظار أي مهام ثقيلة أخرى على جهازك، مثل التدريب، أو السكربتات الدفعية، أو وكلاء الذكاء الاصطناعي.
تفاصيل الإعداد: [docs/taskqueue-integration.md](docs/taskqueue-integration.md) ·
[GitHub](https://github.com/wwylon/tqdaemon) · [PyPI](https://pypi.org/project/tqdaemon/).

## إجراء GitHub

افحص الترجمات في كل طلب سحب (pull request) دون أي استدعاء للنماذج. في الملف `.github/workflows/translations.yml`:

</div>

```yaml
name: translations
on: [pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: wwylon/llm-localizator@v0.6.7
```

<div dir="rtl">

يحتاج المستودع إلى ملف `.llm-localize.toml` (`llm-localizator init`). تفشل المهمة عند أخطاء الكتالوج والتحذيرات؛ أما النصوص المكتوبة مباشرةً في الكود فتُذكر في التقرير فقط، ما لم تضبط `fail-on-hardcoded`. المدخلات: [docs/ci.md](docs/ci.md).

## المحركات

| المحرك | يعمل على | الحالة | ملاحظات |
|--------|---------|--------|---------|
| `local-8gb` | Ollama، نحو 6 GB من VRAM | مُقاس بالمعايير | aya-expanse:8b؛ أعلى الدرجات لمعظم اللغات؛ **ترخيص غير تجاري** |
| `local-4gb` | Ollama، معالج رسوميات 4 GB | مُقاس بالمعايير | translategemma:4b؛ قوي للفرنسية والعربية والتايلندية والفيتنامية |
| `local-16gb` | Ollama، نحو 10 GB من VRAM | معاينة | يترجم aya (**ترخيص غير تجاري**)؛ يحقق qwen2.5:14b درجات أفضل ويتحسن |
| `hybrid-local-haiku` | Ollama + سحابي | معاينة | يترجم aya (**ترخيص غير تجاري**)؛ تقييم بواسطة Haiku |
| `claude-haiku` | سحابي، دون معالج رسوميات | سحابي (BYOK) | نحو 0.12 دولار لكل مراجعة كاملة لـ 2,300 مفتاح لكل لغة |
| `deepseek` | سحابي، دون معالج رسوميات | معاينة | درجات BT قوية في اختبار دخاني للبولندية |
| `openai` | سحابي، دون معالج رسوميات | معاينة | لم يُقس أداؤه على هذا المسار بعد |

النموذج `aya-expanse:8b` مرخّص بموجب CC-BY-NC 4.0: لا تستخدمه في منتجات تجارية دون إذن من Cohere.
تحقق من ترخيص أي نموذج تختاره.

يعرض `llm-localizator engine list` حالة الأدلة لكل محرك، وما إذا كان هذا الجهاز قادرًا على تشغيله. لا تُفعَّل المحركات السحابية تلقائيًا أبدًا: تحتاج إلى `[privacy] allow_cloud = true`
وميزانية شهرية. راجع [docs/providers.md](docs/providers.md).

## الصيغ

JSON (المتداخلة والمسطحة: i18next وnext-intl وreact-intl وvue-i18n)، وYAML (Rails)، وgettext `.po`،
وFlutter `.arb`، وAndroid XML، وiOS `.strings` / `.stringsdict` / `.xcstrings`، وXLIFF، و`.resx`،
وJava `.properties`، وQt `.ts`، ومصفوفات Laravel وPHP، وgo-i18n، ورسائل إضافات Chrome، وCSV.
يُعد ICU نموذج التبادل، فيرى التحقق والمطالبات (prompts) شكلًا واحدًا مهما كان الملف على القرص:
[docs/catalog-adapters.md](docs/catalog-adapters.md).

## القادم

يُتابع على [خارطة الطريق العامة](https://llm-localizator.dev/roadmap/). أبرز البنود:

| الأولوية | البند |
|----------|-------|
| مُنجز (التوزيع) | إجراء GitHub (`.github/actions/check`)، وخطافات pre-commit، و`llms-full.txt`، و`--changed-only` / `--paths`، وأمر `demo` |
| التوزيع | إدراجات دليل MCP |
| المنتج | تشخيصات LSP (مخرجات SARIF متوفرة بالفعل)، وأمر `gc` لحذف المفاتيح غير المستخدمة، والاستخراج المساعد (تصحيح مقترح فقط — دون إعادة كتابة صامتة للمصدر)، وتلميع التراكب، وجامع السياق (لقطات الشاشة والسياق المعروض مُنجزة؛ الاستخدام في المطالبات خاضع لاختبار مقارن)، وموثّق docs/MDX، ووضوح دليل الأسلوب، وتجربة فرز ضمان الجودة، وملفات تنفيذية مستقلة |
| التسليم | مُجمِّع حزم OTA محلي لـ *حسابك* على S3/R2/Pages (دون CDN مستضاف)؛ مزامنة Figma متوقفة مؤقتًا |
| لاحقًا | ربط المفاتيح عبر المنصات، وعزل الفروع، وتدقيق صيغ اللغات، وحواجز RTL/BiDi، وأشكال الرسمية |

## التوثيق

| الجمهور | الوثيقة |
|---------|---------|
| **للأشخاص** (القرارات والمراجعة وCI) | [docs/operator-guide.md](docs/operator-guide.md) · `llm-localizator help human` |
| **لوكلاء البرمجة** (القواعد والوصفات وMCP) | [docs/agents.md](docs/agents.md) · `llm-localizator help agent` |
| أول مشروع، خطوة بخطوة | [docs/getting-started.md](docs/getting-started.md) |

| الموضوع | الوثيقة |
|---------|---------|
| المفردات التي تستخدمها الوثائق | [docs/concepts.md](docs/concepts.md) |
| مشروع لديه ترجمات سابقة | [docs/existing-project.md](docs/existing-project.md) |
| حدث خطأ ما | [docs/troubleshooting.md](docs/troubleshooting.md) |
| تكلفة السحابة والميزانية | [docs/cost-and-budget.md](docs/cost-and-budget.md) |
| رموز الخروج (للسكربتات وCI) | [docs/exit-codes.md](docs/exit-codes.md) |
| عقد الوكيل (JSON، والأوامر الآمنة) | [docs/agent-contract.md](docs/agent-contract.md) |
| كل أمر ومعامل | [docs/cli.md](docs/cli.md) |
| مرجع `.llm-localize.toml` | [docs/configuration.md](docs/configuration.md) |
| أداة فحص النصوص المكتوبة في الكود | [docs/scanners.md](docs/scanners.md) |
| لقطات الشاشة لكل نص وفحوص التخطيط | [docs/cli.md#capture-screens](docs/cli.md#capture-screens) |
| ما الذي تتحقق منه كل قاعدة تحقق | [docs/validation-rules.md](docs/validation-rules.md) |
| صيغ الكتالوج وجسر الجموع | [docs/catalog-adapters.md](docs/catalog-adapters.md) |
| المزودون والمحركات | [docs/providers.md](docs/providers.md) |
| واجهة الويب | [docs/web.md](docs/web.md) |
| النسخ الاحتياطي للمشاريع أو نقلها إلى حاسوب آخر (`pack` / `unpack`) | [docs/moving-projects.md](docs/moving-projects.md) |
| جرّبه دون مشروع: `llm-localizator demo --web` | [docs/getting-started.md](docs/getting-started.md#try-the-demo-first) |
| تكامل CI | [docs/ci.md](docs/ci.md) |
| إضافة VS Code وعقدة n8n (مسودات) | [docs/integrations.md](docs/integrations.md) |
| بيئة التشغيل في المتصفح لتطبيقات JS العادية | [docs/web-runtime.md](docs/web-runtime.md) |
| تكامل قائمة الانتظار (tqdaemon) | [docs/taskqueue-integration.md](docs/taskqueue-integration.md) |
| اختيار النماذج ومقارنتها | [docs/model-evaluation.md](docs/model-evaluation.md) |
| قرارات التصميم | [docs/decisions/](docs/decisions/README.md) |

## الشفافية

- لا قياس عن بُعد ولا اتصال بالخوادم. تعمل `validate` و`scan` و`status` و`check-keys` و`agent-hardcoded`
  كحساب محلي دون وصول إلى الشبكة.
- لا يغادر النص جهازك إلا عندما تختار محركًا سحابيًا وتفعّله بـ `[privacy] allow_cloud = true` مع ميزانية. تُقرأ مفاتيح API من متغيرات البيئة.
- يرتبط خادم المراجعة بالعنوان `127.0.0.1` ويحتاج إلى رمز جلسة لكل عملية كتابة.
  راجع [SECURITY.md](SECURITY.md).

## المساهمة

الإبلاغ عن المشكلات وإرسال طلبات السحب مرحّب بهما: [CONTRIBUTING.md](CONTRIBUTING.md). تشغيل الاختبارات الافتراضي مغلق
(دون نموذج، ودون معالج رسوميات، ودون شبكة): `uv run pytest`.

## الترخيص

[MIT](LICENSE)

## التحقق

</div>

```bash
uv run pytest
```
