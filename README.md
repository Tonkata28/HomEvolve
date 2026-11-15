# HomEvolve

Приложение за управление на етажна собственост: сгради и обитатели, такси и каса, събрания и протоколи, общност и отключване на входа от телефона.

Проект за Националния есенен турнир по информационни технологии „Джон Атанасов“ 2026/2027, направление „Софтуерни приложения“.

## Какво има в хранилището

| Папка | Какво е |
|---|---|
| `apps/mobile` | Приложението: React + TypeScript + Vite. Същият код е уеб приложение и Android пакет (Capacitor). |
| `apps/api` | Сървърът: NestJS, модулен монолит, PostgreSQL през Prisma. |
| `packages/shared` | Общи правила за проверка на данни и кодове за грешки, ползвани и от приложението, и от сървъра. |
| `firmware/esp32` | Кодът за контролера на макета (предстои). |
| `specifications/` | Продуктова, дизайн и архитектурна спецификация. |
| `design/` | Снимки на окончателните екрани от Figma. |
| `docs/decisions.md` | Взетите решения и причините за тях. |

Архитектурата е описана в [specifications/architecture_spec.md](specifications/architecture_spec.md).

## Нужни програми

- Node.js 22 или по-нов и pnpm (`npm install -g pnpm`)
- Docker Desktop (за PostgreSQL) — или без Docker, виж по-долу
- За Android пакета: Android Studio (носи JDK и Android SDK)

## Пускане на компютъра

```bash
pnpm install
```

```bash
pnpm db:up
```

Ако Docker не работи, PostgreSQL се пуска и без него (в отделен терминал):

```bash
pnpm --filter @homevolve/api db:local
```

Настройки и база (еднократно). Копирай `apps/api/.env.example` като `apps/api/.env`, после:

```bash
pnpm --filter @homevolve/shared build
```

```bash
pnpm --filter @homevolve/api prisma:migrate
```

Сървърът (http://localhost:3000/api/health):

```bash
pnpm dev:api
```

Приложението (http://localhost:5173):

```bash
pnpm dev:mobile
```

Имейлите при разработка се хващат от Mailpit на http://localhost:8025 (само с Docker).

## Проверки

| Команда | Какво проверява |
|---|---|
| `pnpm typecheck` | типовете в целия проект |
| `pnpm lint` | стила и честите грешки в кода |
| `pnpm test` | правилата за данни и API тестовете срещу истинска база |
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
