import { OutgoingMail } from './mail.service';

/** E-mail texts. Bulgarian only; user-supplied values are escaped before they reach HTML. */

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function layout(title: string, bodyHtml: string): string {
  return `<!doctype html>
<html lang="bg">
  <body style="margin:0;padding:24px;background:#f0f5fa;font-family:'Sofia Sans',sans-serif;color:#182b36">
    <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:22px;padding:24px">
      <p style="margin:0 0 16px;font-size:20px;font-weight:600;color:#0a4e81">HomEvolve</p>
      <h1 style="margin:0 0 12px;font-size:22px">${escapeHtml(title)}</h1>
      ${bodyHtml}
    </div>
  </body>
</html>`;
}

export function verifyEmailMail(to: string, fullName: string, link: string): OutgoingMail {
  const safeLink = escapeHtml(link);
  return {
    to,
    subject: 'Потвърди имейла си в HomEvolve',
    text: `Здравей, ${fullName}!\n\nОтвори тази връзка, за да активираш профила си:\n${link}\n\nВръзката важи 24 часа. Ако не си създавал профил, не прави нищо.`,
    html: layout(
      'Потвърди имейла си',
      `<p style="font-size:15px;line-height:22px">Здравей, ${escapeHtml(fullName)}! Натисни бутона, за да активираш профила си.</p>
       <p style="margin:24px 0"><a href="${safeLink}" style="display:inline-block;background:#0a4e81;color:#ffffff;text-decoration:none;font-weight:600;padding:14px 24px;border-radius:28px">Потвърди имейла</a></p>
       <p style="font-size:13px;line-height:18px;color:#5b6e7c">Връзката важи 24 часа. Ако не си създавал профил, не прави нищо.</p>`,
    ),
  };
}

export function resetPasswordMail(to: string, code: string): OutgoingMail {
  return {
    to,
    subject: 'Код за нова парола в HomEvolve',
    text: `Кодът ти за нова парола е: ${code}\n\nВажи 15 минути. Ако не си го поискал, не прави нищо; паролата ти остава същата.`,
    html: layout(
      'Код за нова парола',
      `<p style="font-size:15px;line-height:22px">Въведи този код в приложението:</p>
       <p style="margin:16px 0;font-size:32px;font-weight:600;letter-spacing:6px;color:#0a4e81">${escapeHtml(code)}</p>
       <p style="font-size:13px;line-height:18px;color:#5b6e7c">Важи 15 минути. Ако не си го поискал, не прави нищо; паролата ти остава същата.</p>`,
    ),
  };
}
