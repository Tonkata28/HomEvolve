import { ErrorCode } from '@homevolve/shared';

/**
 * Every text the app shows, in one place.
 * Keeping them together makes proofreading possible and keeps screens free of literals.
 */
export const t = {
  brand: 'HomEvolve',
  copyright: (year: number) => `© ${year} HomEvolve`,

  common: {
    or: 'или',
    back: 'Назад',
    loading: 'Зареждане…',
    showPassword: 'Покажи паролата',
    hidePassword: 'Скрий паролата',
  },

  login: {
    title: 'Вход',
    email: 'Имейл',
    emailPlaceholder: 'name@example.com',
    password: 'Парола',
    passwordPlaceholder: 'Въведи парола',
    forgot: 'Забравена парола?',
    submit: 'Влез',
    orContinueWith: 'или продължи с',
    noProfile: 'Нямаш профил?',
    register: 'Регистрирай се',
    wrongCredentials: 'Грешен имейл или парола',
  },

  register: {
    title: 'Създай профил',
    orWithEmail: 'или с имейл',
    fullName: 'Име и фамилия',
    fullNamePlaceholder: 'Напр. Мария Иванова',
    email: 'Имейл',
    emailPlaceholder: 'name@example.com',
    password: 'Парола',
    passwordPlaceholder: 'Въведи парола',
    passwordRepeat: 'Повтори паролата',
    passwordRepeatPlaceholder: 'Въведи я отново',
    agreePrefix: 'Съгласявам се с',
    terms: 'Общите условия',
    and: 'и',
    privacy: 'Политиката за поверителност',
    submit: 'Създай профил',
    haveProfile: 'Имаш профил?',
    login: 'Влез',
    emailTaken: 'Този имейл вече има профил',
  },

  verifySent: {
    title: 'Потвърди имейла си',
    body: (email: string) =>
      `Изпратихме линк на ${email}. Отвори го, за да активираш профила. Ако не го виждаш, провери и в Спам.`,
    resend: 'Изпрати отново',
    resent: 'Изпратихме нов линк',
    wrongEmail: 'Грешен имейл?',
    change: 'Смени го',
  },

  verifyLink: {
    checking: 'Потвърждаваме имейла…',
    invalidTitle: 'Линкът не е валиден',
    invalidBody: 'Линкът е използван или е изтекъл. Влез в профила си или поискай нов линк.',
    toLogin: 'Към входа',
  },

  forgot: {
    title: 'Забравена парола',
    body: 'Въведи имейла на профила си. Ще ти изпратим код, с който да зададеш нова парола.',
    email: 'Имейл',
    emailPlaceholder: 'name@example.com',
    submit: 'Изпрати код',
    remembered: 'Сети се?',
    backToLogin: 'Обратно към входа',
  },

  reset: {
    title: 'Нова парола',
    body: (email: string) => `Изпратихме код на ${email}. Важи 15 минути.`,
    code: 'Код от имейла',
    codePlaceholder: '6 цифри',
    password: 'Нова парола',
    passwordPlaceholder: 'Въведи парола',
    passwordRepeat: 'Повтори паролата',
    passwordRepeatPlaceholder: 'Въведи я отново',
    submit: 'Запази паролата',
    wrongCode: 'Грешен или изтекъл код',
    done: 'Паролата е сменена. Влез с новата парола.',
    noCode: 'Нямаш код?',
    sendAgain: 'Изпрати нов',
  },

  home: {
    greeting: (name: string) => `Здравей, ${name}`,
    placeholder: 'Профилът ти е готов. Сградите идват в следващата версия.',
    logout: 'Изход',
  },

  legal: {
    privacyTitle: 'Политика за поверителност',
    termsTitle: 'Общи условия',
    deleteTitle: 'Изтриване на профил',
  },

  /** Messages for API error codes that are not tied to a specific field. */
  errors: {
    [ErrorCode.RATE_LIMITED]: 'Твърде много опити. Изчакай минута и опитай отново.',
    [ErrorCode.INTERNAL]: 'Нещо се обърка при нас. Опитай отново след малко.',
    [ErrorCode.EMAIL_NOT_VERIFIED]: 'Имейлът още не е потвърден. Изпратихме ти нов линк.',
    network: 'Няма връзка със сървъра. Провери интернета и опитай отново.',
    unknown: 'Нещо се обърка. Опитай отново.',
  },
} as const;
