# Използвани чужди компоненти и ресурси

Проектът се предоставя по GNU GPL версия 3 или по-нова. Всички използвани компоненти са със свободни лицензи, съвместими с GPL. Списъкът се допълва при всяка нова зависимост и се ползва за декларацията по Приложение 4 от регламента.

## Средства за разработка

| Средство | Лиценз / условия |
|---|---|
| Node.js, pnpm, TypeScript, Vite, ESLint, Prettier | свободни (MIT / Apache 2.0) |
| Python, uv, Ruff | свободни (PSF / MIT / Apache 2.0) |
| Android Studio, Android SDK | безплатни, условия на Google |
| Figma | безплатен план |
| Stripe | платежна услуга (Checkout); засега в тестов режим, без реални пари. Условия на Stripe |
| Claude Code (Anthropic) | AI помощник за писане на код; решенията, прегледът и тестването са на авторите. Условия на Anthropic |
| Codex (OpenAI) | AI помощник за писане на код (първата версия на екрана „Профил“); прегледан и преработен от авторите. Условия на OpenAI |
| ChatGPT (OpenAI) | генериране на снимката за фона (виж „Ресурси“). Условия на OpenAI |

## Библиотеки

| Библиотека | За какво | Лиценз |
|---|---|---|
| React, React DOM, React Router | интерфейс и навигация | MIT |
| TanStack Query | заявки към сървъра | MIT |
| React Hook Form, @hookform/resolvers | форми | MIT |
| Zod | проверка на данни | MIT |
| Tailwind CSS | стилове | MIT |
| Lucide | икони | ISC |
| Capacitor (core, android, app, preferences) | Android обвивка | MIT |
| Tesseract.js (с езиковите данни на Tesseract за български и английски) | разпознаване на текст от снимка на домовата книга (OCR), на устройството | Apache 2.0 |
| PDF.js (pdfjs-dist) | четене на текста от PDF на домовата книга | Apache 2.0 |
| FastAPI, Starlette, Uvicorn | сървър | MIT / BSD-3-Clause |
| Pydantic, pydantic-settings, email-validator | проверка на данни и настройки | MIT / Unlicense |
| SQLAlchemy, Alembic, psycopg | достъп до базата и миграции | MIT / LGPL-3.0 |
| stripe (Python) | връзка със Stripe за плащанията | MIT |
| python-docx | протоколът като редактируем Word файл (DOCX) | MIT |
| fpdf2 | протоколът, поканите, домовата книга и годишният отчет като PDF | LGPL-3.0 |
| segno | QR кодът на поканата за входа | BSD-3-Clause |
| argon2-cffi | хеширане на пароли | MIT |
| PyJWT | токени за достъп | MIT |
| pytest, httpx, Vitest, Playwright | тестове | MIT / BSD-3-Clause / Apache 2.0 |
| smtp-server, mailparser | прихващане на имейли в тестовете | MIT-0 / MIT |
| embedded-postgres | PostgreSQL без Docker при разработка | MIT |
| PostgreSQL | база данни | PostgreSQL License |
| arduinoWebSockets (Links2004), WebSockets 2.7.2 | WSS клиент на ESP32 | LGPL-2.1-or-later |
| ArduinoJson 7.4.2 | JSON договорът на ESP32 | MIT |

## Шрифт

| Ресурс | Лиценз |
|---|---|
| Sofia Sans (пакет `@fontsource-variable/sofia-sans`) | SIL Open Font License 1.1 |
| Sofia Sans, статични TTF файлове в `apps/api/app/meetings/fonts` (превърнати от същия шрифт за PDF; лицензът е до тях в `OFL.txt`) | SIL Open Font License 1.1 |

## Изображения

| Ресурс | Произход |
|---|---|
| Снимка за фона (`apps/mobile/src/assets/brand/photo-band.jpg`, изрязана от `assets/images/bg.png`) | генерирана с ChatGPT от авторите |
| Лого HomEvolve (`apps/mobile/src/assets/brand/logo.png`) | на авторите; **да се впише как е направено** |
| Лога на Google и Facebook в бутоните за вход | търговски марки на съответните фирми; ползват се само за означаване на входа, по правилата им |
