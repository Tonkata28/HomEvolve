# HomEvolve

Приложение за управление на етажна собственост: сгради и обитатели, такси и каса, събрания и протоколи, общност и отключване на входа от телефона.

Проект за Националния есенен турнир по информационни технологии „Джон Атанасов“ 2026/2027, направление „Софтуерни приложения“.

## Какво има в хранилището

| Папка | Какво е |
|---|---|
| `apps/mobile` | Приложението: React + TypeScript + Vite. Същият код е уеб приложение и Android пакет (Capacitor). |
| `apps/api` | Сървърът: Python (FastAPI, Pydantic, SQLAlchemy, Alembic), модулен монолит, PostgreSQL. |
| `packages/shared` | Правилата за проверка на формите и кодовете на грешките в приложението (същите правила са и в сървъра, в Pydantic). |
| `firmware/esp32` | WSS клиентът за ESP32 и калибрираното движение на макета; настройване: `firmware/esp32/README.md`. |
| `design/` | Снимки на окончателните екрани от Figma. |
| `docs/kak-raboti.md` | Как работи проектът: частите, файловете, Android, хостингът, речник. |
| `docs/decisions.md` | Взетите решения и причините за тях. |
| `docs/esp32-endpoint.md` | Границата между отключването в приложението и контролера ESP32: какво е готово и какво остава. |
| `docs/smetki-bydeshte.md` | Бъдещо развитие: сметки към доставчици (ЕВН, ВиК, асансьор) с падежи, плащане и прозрачност; защо без автоматично плащане. |
| `docs/plashtaniya-bydeshte.md` | Бъдещо развитие: банкова сметка по избор при регистрация, добавяне по-късно и потвърждаване на банкови преводи. |

Как е устроен проектът: [docs/kak-raboti.md](docs/kak-raboti.md).

## Нужни програми

- Node.js 22 или по-нов и pnpm (`npm install -g pnpm`)
- Python 3.13 и [uv](https://docs.astral.sh/uv/) (`pip install uv`)
- Docker Desktop (за PostgreSQL) — или без Docker, виж по-долу
- За Android пакета: Android Studio (носи JDK и Android SDK)

## Пускане на компютъра

```bash
pnpm install
```

```bash
cd apps/api && uv sync
```

```bash
pnpm db:up
```

Ако Docker не работи, PostgreSQL се пуска и без него (в отделен терминал):

```bash
pnpm db:local
```

Настройки и база (еднократно). Копирай `apps/api/.env.example` като `apps/api/.env`, после:

```bash
pnpm --filter @homevolve/shared build
```

```bash
pnpm db:migrate
```

Сървърът (http://localhost:3000/api/health; описание на всички адреси: http://localhost:3000/api/docs):

```bash
pnpm dev:api
```

Приложението (http://localhost:5173):

```bash
pnpm dev:mobile
```

Имейлите при разработка се хващат от Mailpit на http://localhost:8025 (само с Docker).

## Тестови акаунти

Измислени сгради и хора за проверка на всяка роля. Създават се с `pnpm db:seed` (повторното пускане не променя нищо). Паролата за всички е `HomEvolve-Demo-2026`.

| Имейл | Роля |
|---|---|
| `upravitel@example.com` | Домоуправител на Вход Б в „Липите“ и на цялата сграда „Изгрев“; собственик на ап. 7 във Вход А в „Липите“ |
| `upravitel.a@example.com` | Домоуправител на Вход А в „Липите“ |
| `sobstvenik@example.com` | Собственик на ап. 12 в „Липите“ и на ап. 3 в „Изгрев“ |
| `naematel@example.com` | Наемател в ап. 3 в „Изгрев“; чака одобрение за ап. 5 в „Липите“ |
| `bez.sgrada@example.com` | Регистриран, още без сграда |
| `stoyan.genov@example.com` | Собственик на ап. 5 в „Изгрев“ |
| `vesela.todorova@example.com` | Собственик на ап. 7 в „Изгрев“; създала групата „Коледна украса“ |
| `boris.angelov@example.com` | Наемател в ап. 8 в „Изгрев“ |
| `petar.kolev@example.com` | Собственик на ап. 4 във Вход Б в „Липите“ |
| `desislava.marinova@example.com` | Собственик на ап. 6 във Вход Б в „Липите“ |
| `nikolay.stefanov@example.com` | Наемател в ап. 9 във Вход Б в „Липите“ |
| `radka.ivanova@example.com` | Собственик на ап. 11 във Вход Б в „Липите“ |

Кодове за присъединяване: „Липите“ Вход А `LIPITEA7`, Вход Б `LIPITEB7`, „Изгрев“ `IZGREV55`.

## Проверки

| Команда | Какво проверява |
|---|---|
| `pnpm typecheck` | типовете в целия проект |
| `pnpm lint` | стила и честите грешки в кода |
| `pnpm test` | правилата за данни в приложението |
| `pnpm lint:api` | стила на кода на сървъра (ruff) |
| `pnpm test:api` | API тестовете (pytest) срещу истинска база |
| `pnpm --filter @homevolve/mobile e2e` | приложението в браузър на 360 px, 412 px и десктоп, срещу истинския сървър |

Същите проверки се пускат автоматично в GitHub при всяка промяна (`.github/workflows/ci.yml`).

## Android пакет

```bash
pnpm --filter @homevolve/mobile android:sync
```

```bash
pnpm --filter @homevolve/mobile android:open
```

В Android Studio: Build → Generate Signed App Bundle. Ключът за подписване не се качва в хранилището.

Деинсталиране: стандартно от настройките на Android или с дълго натискане върху иконата.

## Лиценз

GNU GPL версия 3 или по-нова, съгласно регламента на турнира. Използваните чужди компоненти са описани в [LICENSES.md](LICENSES.md).
