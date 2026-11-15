import { Inject, Injectable, Logger } from '@nestjs/common';
import { createTransport, Transporter } from 'nodemailer';
import { ENV, Env } from '../config/env';

export interface OutgoingMail {
  to: string;
  subject: string;
  text: string;
  html: string;
}

/**
 * Sends e-mail over SMTP (Mailpit locally, the provider's SMTP in production).
 * In tests nothing leaves the process: messages are collected in `outbox`.
 */
@Injectable()
export class MailService {
  /** Messages captured during automated tests. */
  readonly outbox: OutgoingMail[] = [];

  private readonly logger = new Logger(MailService.name);
  private readonly transporter: Transporter | null;

  constructor(@Inject(ENV) private readonly env: Env) {
    this.transporter =
      env.NODE_ENV === 'test'
        ? null
        : createTransport({
            host: env.SMTP_HOST,
            port: env.SMTP_PORT,
            secure: env.SMTP_PORT === 465,
            auth: env.SMTP_USER ? { user: env.SMTP_USER, pass: env.SMTP_PASSWORD } : undefined,
          });
  }

  async send(mail: OutgoingMail): Promise<void> {
    if (!this.transporter) {
      this.outbox.push(mail);
      return;
    }
    try {
      await this.transporter.sendMail({ from: this.env.MAIL_FROM, ...mail });
    } catch (error) {
      // A mail outage must not reveal anything to the caller or break registration;
      // the user can ask for the message again.
      this.logger.error(`Could not send "${mail.subject}"`, error instanceof Error ? error.message : String(error));
      if (this.env.NODE_ENV === 'development') {
        // No mail catcher running locally: print the message so the link or code is still usable.
        this.logger.warn(`Mail to ${mail.to} (not sent):
${mail.text}`);
      }
    }
  }
}
