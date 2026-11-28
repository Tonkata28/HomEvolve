import { ArrowLeft } from 'lucide-react';
import { ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { t } from '../../strings';

/**
 * Public pages that Google Play requires: privacy policy, terms and how to delete an account.
 * The texts describe a student competition project that works with synthetic data;
 * they must be reviewed by the authors before any real use.
 */

function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  const navigate = useNavigate();
  return (
    <div className="app-column">
      <main className="px-(--screen-gutter) pt-[max(24px,calc(env(safe-area-inset-top)+12px))] pb-10">
        <button
          type="button"
          onClick={() => navigate(-1)}
          aria-label={t.common.back}
          className="flex size-11 items-center justify-center rounded-pill bg-surface text-action"
        >
          <ArrowLeft size={22} />
        </button>
        <h1 className="type-title-1 mt-6 text-text">{title}</h1>
        <div className="type-body mt-4 flex flex-col gap-4 text-text [&_h2]:type-title-3 [&_h2]:mt-2 [&_li]:ml-5 [&_li]:list-disc">
          {children}
        </div>
      </main>
    </div>
  );
}

export function PrivacyScreen() {
  return (
    <LegalPage title={t.legal.privacyTitle}>
      <p>
        HomEvolve е ученически проект за управление на етажна собственост, разработен за Националния
        есенен турнир по информационни технологии „Джон Атанасов“. Версията за турнира работи със
        синтетични (измислени) данни за сгради, обитатели и плащания.
      </p>
      <h2>Какви данни пазим</h2>
      <ul>
        <li>име и фамилия, имейл и парола (паролата се пази само като необратим хеш);</li>
        <li>данни за сградите и обектите, които сам добавиш или към които се присъединиш;</li>
        <li>техническа информация за сесията ти (вид на устройството и кога си влязъл).</li>
      </ul>
      <h2>За какво ги ползваме</h2>
      <p>
        Само за да работи приложението: вход в профила, показване на твоите сгради и изпращане на
        служебни имейли (потвърждение на имейл, код за нова парола). Не продаваме и не предаваме
        данни на трети лица за реклама.
      </p>
      <h2>Плащания и достъп</h2>
      <p>
        В тази версия плащанията са тестови и не се обработват реални пари. Отключването на вход
        управлява единствено демонстрационен макет.
      </p>
      <h2>Твоите права</h2>
      <p>
        Можеш по всяко време да изтриеш профила си от приложението. Виж „Изтриване на профил“ за
        стъпките.
      </p>
    </LegalPage>
  );
}

export function TermsScreen() {
  return (
    <LegalPage title={t.legal.termsTitle}>
      <p>
        HomEvolve е демонстрационна версия на ученически проект. Използването ѝ е безплатно и е
        предназначено за изпробване и оценяване на проекта.
      </p>
      <ul>
        <li>Не въвеждай реални лични, банкови или други чувствителни данни.</li>
        <li>Плащанията са тестови; приложението не прехвърля реални пари.</li>
        <li>Генерираните документи и отчети са примерни и не са правно становище.</li>
        <li>
          Услугата може да бъде променяна или спирана без предизвестие, а тестовите данни да бъдат
          изтрити.
        </li>
      </ul>
      <p>
        С регистрацията потвърждаваш, че си запознат с тези условия и с Политиката за поверителност.
      </p>
    </LegalPage>
  );
}

export function DeleteAccountInfoScreen() {
  return (
    <LegalPage title={t.legal.deleteTitle}>
      <p>Можеш да изтриеш профила си в HomEvolve и свързаните с него данни по всяко време.</p>
      <h2>От приложението</h2>
      <ul>
        <li>Влез в профила си.</li>
        <li>Отвори „Още“ → „Профил“ → „Изтрий профила“.</li>
        <li>Потвърди с паролата си.</li>
      </ul>
      <h2>Какво се изтрива</h2>
      <p>
        Името, имейлът, телефонът, паролата и всички активни сесии се изтриват веднага и необратимо.
        Ролите ти в сградите (домоуправител, контрольор, наемател, живущ) приключват, а в сигналите,
        анкетите и събранията вместо името ти се показва „Изтрит потребител“.
      </p>
      <h2>Какво остава</h2>
      <p>
        Етажната собственост е длъжна да пази някои записи: собствеността на апартамента в домовата
        книга, плащанията, касата и разходите и публикуваните протоколи от общите събрания. Те
        остават без връзка с профил в HomEvolve.
      </p>
    </LegalPage>
  );
}
