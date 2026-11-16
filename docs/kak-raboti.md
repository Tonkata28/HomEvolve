# Как работи HomEvolve

Ръководство за разработчици: от какви части е проектът, кой файл за какво е, как се пуска и защо е направено така. Решенията с причините са в [decisions.md](decisions.md).

## 1. Голямата картина

```
 Телефон (Android приложение)  ─┐
                                ├──►  API сървър (Python, FastAPI)  ──►  База данни (PostgreSQL)
 Браузър (уеб приложение)      ─┘        homevolve.onrender.com            в облака
        ▲
        └── един и същи код: apps/mobile (React)
```

- **Приложението** само показва екрани и пита сървъра. Не решава нищо важно само.
- **Сървърът** решава всичко: кой какво може, какво се записва, какво се връща. Затова е на Python, който авторът знае.
- **Базата** пази данните. До нея стига само сървърът.

Защо е разделено така: регламентът оценява „разделяне на визуализацията от бизнес логиката“ и „сигурност“. Ако правилата бяха в приложението, всеки би могъл да ги заобиколи, защото кодът на приложението е в ръцете на потребителя.

## 2. Папките

| Папка | Какво е | Аналогия от Python |
|---|---|---|
| `apps/api/` | Сървърът: FastAPI + Pydantic + SQLAlchemy + Alembic | Това е Python проектът |
| `apps/mobile/` | Приложението: React + TypeScript. Същият код е уеб сайт и Android приложение | Отделен проект на друг език |
| `apps/mobile/android/` | Android проектът, който „опакова“ уеб кода | Като Docker образ около приложението |
| `packages/shared/` | Правилата за формите и кодовете на грешките в приложението | Общ модул |
| `docs/` | Решения, това ръководство, бележки за защитата | — |
| `scripts/dev-db.mjs` | Пуска PostgreSQL на компютъра без Docker | — |

Цялото хранилище е **monorepo**: няколко проекта в едно git хранилище. `package.json` и `pnpm-workspace.yaml` в корена описват JavaScript частите, а `apps/api/pyproject.toml` описва Python частта.

## 3. Сървърът (`apps/api`)

| Файл | За какво |
|---|---|
| `app/main.py` | Създава приложението: CORS, защитни заглавки, ограничение на честотата, свързва модулите |
| `app/config.py` | Чете настройките от променливите на средата (`DATABASE_URL`, `JWT_SECRET`…) и спира веднага, ако липсва нещо |
| `app/db.py` | Връзката с базата; всяка заявка получава своя сесия (`get_db`) |
| `app/errors.py` | Един формат за всички грешки: `{"code", "message", "fields"}` |
| `app/rate_limit.py` | Колко заявки на минута може да прати един адрес (120 общо, 10 за вход и кодове) |
| `app/auth/` | Модулът за профили. `models.py` (таблици), `schemas.py` (проверка на входа), `service.py` (логиката), `sessions.py` (токени), `router.py` (адресите) |
| `app/mail/` | Изпращане на имейли и текстовете им |
| `alembic/versions/` | Миграции: как се създават и променят таблиците |
| `tests/` | pytest тестове срещу истинска база |
| `requirements.txt` | Списък с пакети за Render (генериран от `uv export`) |

**Как минава една заявка, например вход:** `router.py` получава JSON → Pydantic го проверява (`schemas.py`) → `service.login` търси човека и проверява паролата с Argon2 → `sessions.create_session` записва сесия и връща два токена.

**Двата токена:**
- кратък **access token** (JWT, 15 минути) се праща с всяка заявка;
- дълъг **refresh token** (30 дни) служи само за получаване на нов access token.

Ако някой открадне стар refresh token и го пробва, сървърът убива цялата сесия.

**Пускане локално:**
```bash
pnpm db:local
```
```bash
pnpm db:migrate
```
```bash
pnpm dev:api
```
Документацията на всички адреси е на http://localhost:3000/api/docs (само локално).

## 4. Приложението (`apps/mobile`)

- **React** изгражда екраните от компоненти: функции, които връщат HTML.
- **TypeScript** е JavaScript с типове, като type hints, но проверени преди пускане.
- **Vite** е инструментът, който пуска приложението при разработка и го сглобява за публикуване (`dist/`).
- **Tailwind** дава CSS класове. Цветовете и размерите идват от `src/styles` (стойностите от Figma).
- `src/lib/api-client.ts` е единственото място, което говори със сървъра. Адресът на сървъра идва от `VITE_API_URL` **по време на сглобяването**, затова смяната му иска ново сглобяване.

## 5. Android (`apps/mobile/android`)

### Как уеб код става Android приложение
**Capacitor** прави Android приложение, в което има вграден браузър (WebView), и слага вътре сглобения ни уеб код. Затова един код дава и сайта, и приложението.

```
pnpm --filter @homevolve/mobile android:sync
   = vite build        (сглобява уеб кода в dist/)
   + cap sync android  (копира dist/ в Android проекта)
```

### Кой е „Android проектът“ и как се отваря
Това е папката **`apps/mobile/android`**. В Android Studio: **File → Open →** `D:\Desktop\Coding\Projects\SmartHome\apps\mobile\android` → OK. Не отваряй цялото хранилище, а само тази папка.

### Важните файлове

| Файл | За какво | Пипаме ли го |
|---|---|---|
| `gradle/wrapper/gradle-wrapper.properties` | Коя версия на Gradle да се изтегли (8.11.1). Като `.python-version` | Не |
| `variables.gradle` | Версиите на Android: `minSdk 23` (от Android 6), `targetSdk 36` (Android 16, изисква се от Google Play) | При ново изискване на Google |
| `app/build.gradle` | Идентификатор `bg.homevolve.app` (не се сменя никога след качване), `versionCode` (число, расте с всяко качване), `versionName` (текстът, който хората виждат) | `versionCode` при всяко ново качване |
| `app/src/main/AndroidManifest.xml` | „Паспортът“ на приложението: име, икона, разрешения (само интернет) | Рядко |
| `app/src/main/res/values/styles.xml` | Темата: тъмни икони в горната лента над светлата снимка | Рядко |
| `local.properties` | Къде е Android SDK на **твоя** компютър. Не е в git | Само ако преместиш SDK |
| `capacitor.config.ts` (в `apps/mobile`) | Име и идентификатор за Capacitor | Не |

### Инструментите и защо ни трябваха
- **Gradle** е „сглобяващата машина“ на Android. Взима кода и библиотеките и прави един файл.
- **JDK (Java)**: Gradle е написан на Java, затова му трябва Java, за да работи. Android Studio носи Java 25, а нашият Gradle 8.11 работи най-много с Java 23. Затова изтеглихме **JDK 21** в `D:\Desktop\Coding\jdks\jdk-21.0.13+9` и го избираме в Android Studio: Settings → Build Tools → Gradle → **Gradle JDK**. „Gradle home / Distribution“ остава **Wrapper**, а „Gradle user home“ остава празно.
- **Android SDK** е в `C:\Users\Lenovo\AppData\Local\Android\Sdk`: библиотеките на Android за всяка версия.
- **Емулатор** е виртуален телефон на компютъра (Pixel 9a). Иска поне 4 GB памет, иначе Android затваря приложението.

### APK, AAB и ключът
- **APK** се инсталира директно на телефон: за тестове и за изтегляне от журито.
- **AAB** се качва в Google Play, а Google сам прави APK за всеки телефон.
- **Keystore** е файлът с ключа за подписване. Google приема нова версия **само** подписана със същия ключ. Пази файла и паролите извън хранилището, на две места.

### Как се прави версия за Google Play
1. В `apps/mobile/.env.production` (не е в git): `VITE_API_URL=https://homevolve.onrender.com/api`.
2. `pnpm --filter @homevolve/mobile android:sync`
3. Android Studio → **Build → Generate Signed App Bundle** → избираш keystore → release.
4. Файлът `app-release.aab` се качва в Play Console → Testing.

## 6. Интернет (хостинг)

| Какво | Къде | Бележка |
|---|---|---|
| Уеб приложението | Render, Static Site: `homevolve-static.onrender.com` | Build: `pnpm --filter "@homevolve/mobile..." build`; трите точки сглобяват първо `packages/shared` |
| Сървърът | Render, Web Service (Python): `homevolve.onrender.com` | Start пуска първо миграциите, после uvicorn |
| Базата | PostgreSQL в облака (`DATABASE_URL` в Render) | — |

- **CORS** е списъкът `CORS_ORIGINS` на сървъра: кои сайтове браузърът има право да пуска към API-то. Сайтът и Android приложението (`https://localhost`) трябва да са в него.
- **Безплатният план на Render** заспива след 15 минути без заявки. Първото отваряне след това чака 30–60 секунди.

## 7. Проверките

| Команда | Какво проверява |
|---|---|
| `pnpm test:api` | Сървъра: 22 теста срещу истинска база (вход, сесии, нова парола, атаки) |
| `pnpm lint:api` | Стила на Python кода (ruff) |
| `pnpm --filter @homevolve/mobile e2e` | Истински браузър натиска екраните на 360 px, 412 px и десктоп |
| `pnpm typecheck`, `pnpm lint` | TypeScript частта |

GitHub пуска всичко това автоматично при всеки push (`.github/workflows/ci.yml`). Това е „CI“ и е едно от доказателствата от тестване за журито.

## 8. Речник

| Дума | Значение |
|---|---|
| API | Адресите на сървъра, на които приложението праща заявки |
| JWT | Подписан токен: сървърът може да провери, че го е издал сам |
| Миграция | Скрипт, който променя таблиците стъпка по стъпка, записан в git |
| Argon2id | Бавен по замисъл алгоритъм за пароли: трудно се налучква |
| Rate limit | Ограничение на заявките на минута срещу налучкване |
| WebView | Вграден браузър в Android приложение |
| Monorepo | Няколко проекта в едно хранилище |
| CI | Автоматичните проверки при всеки push |
