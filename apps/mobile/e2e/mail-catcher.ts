import { simpleParser } from 'mailparser';
import { SMTPServer } from 'smtp-server';

interface CaughtMail {
  to: string;
  subject: string;
  text: string;
}

/**
 * A tiny SMTP server for tests. The API sends its real e-mails here,
 * so a test can read the confirmation link or reset code exactly as a person would.
 */
export class MailCatcher {
  private readonly mails: CaughtMail[] = [];
  private readonly server = new SMTPServer({
    authOptional: true,
    disabledCommands: ['STARTTLS'],
    onData: (stream, _session, callback) => {
      simpleParser(stream)
        .then((mail) => {
          const to = Array.isArray(mail.to) ? mail.to[0]?.text : mail.to?.text;
          this.mails.push({ to: to ?? '', subject: mail.subject ?? '', text: mail.text ?? '' });
          callback();
        })
        .catch(callback);
    },
  });

  start(port = 2525): Promise<void> {
    return new Promise((resolve) => this.server.listen(port, resolve));
  }

  stop(): Promise<void> {
    return new Promise((resolve) => this.server.close(() => resolve()));
  }

  /** Waits for the newest e-mail to the address whose subject contains the given words. */
  async waitFor(to: string, subjectPart: string, timeoutMs = 10_000): Promise<CaughtMail> {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      const mail = this.mails.filter((m) => m.to.includes(to) && m.subject.includes(subjectPart)).at(-1);
      if (mail) return mail;
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    throw new Error(`No e-mail "${subjectPart}" for ${to} arrived within ${timeoutMs} ms`);
  }
}
