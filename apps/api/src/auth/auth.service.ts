import { HttpStatus, Inject, Injectable } from '@nestjs/common';
import {
  ErrorCode,
  LoginInput,
  RegisterInput,
  RESET_CODE_LENGTH,
  ResetPasswordInput,
  SessionDto,
} from '@homevolve/shared';
import { EmailTokenType, User } from '@prisma/client';
import { ApiError } from '../common/api-error';
import { ENV, Env } from '../config/env';
import { MailService } from '../mail/mail.service';
import { resetPasswordMail, verifyEmailMail } from '../mail/templates';
import { PrismaService } from '../prisma/prisma.service';
import { PasswordService } from './password.service';
import { SessionService } from './session.service';
import { hmacSha256, randomDigits, randomToken, safeEqualHex, sha256 } from './token.util';

const VERIFY_LINK_TTL_MS = 24 * 60 * 60 * 1000;
const RESET_CODE_TTL_MS = 15 * 60 * 1000;
const RESET_CODE_MAX_ATTEMPTS = 5;

export interface RegistrationResult {
  email: string;
  /**
   * Held by the device that registered. Once the e-mail is confirmed (possibly on another
   * device), this token can be exchanged for a session, so the person does not log in again.
   */
  waitToken: string;
}

/** Account flows: registration, e-mail confirmation, login, forgotten password, deletion. */
@Injectable()
export class AuthService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly passwords: PasswordService,
    private readonly sessions: SessionService,
    private readonly mail: MailService,
    @Inject(ENV) private readonly env: Env,
  ) {}

  async register(input: RegisterInput): Promise<RegistrationResult> {
    const existing = await this.prisma.user.findUnique({ where: { email: input.email } });
    if (existing?.emailVerifiedAt) {
      throw new ApiError(HttpStatus.CONFLICT, ErrorCode.EMAIL_TAKEN, 'E-mail is already registered');
    }

    const passwordHash = await this.passwords.hash(input.password);
    // An unconfirmed earlier attempt proves nothing about who owns the address,
    // so a new registration simply replaces it.
    const user = existing
      ? await this.prisma.user.update({
          where: { id: existing.id },
          data: { fullName: input.fullName, passwordHash, termsAcceptedAt: new Date() },
        })
      : await this.prisma.user.create({
          data: {
            email: input.email,
            fullName: input.fullName,
            passwordHash,
            termsAcceptedAt: new Date(),
          },
        });

    await this.sendVerificationLink(user);

    const waitToken = randomToken();
    await this.replaceToken(user.id, EmailTokenType.REGISTRATION_WAIT, sha256(waitToken), VERIFY_LINK_TTL_MS);
    return { email: user.email, waitToken };
  }

  /** Always succeeds from the caller's point of view, so it cannot be used to probe e-mails. */
  async resendVerification(email: string): Promise<void> {
    const user = await this.prisma.user.findUnique({ where: { email } });
    if (user && !user.emailVerifiedAt) {
      await this.sendVerificationLink(user);
    }
  }

  async verifyEmail(token: string, userAgent: string | undefined): Promise<SessionDto> {
    const record = await this.prisma.emailToken.findFirst({
      where: {
        type: EmailTokenType.VERIFY_EMAIL,
        tokenHash: sha256(token),
        usedAt: null,
        expiresAt: { gt: new Date() },
      },
      include: { user: true },
    });
    if (!record) {
      throw ApiError.tokenInvalid();
    }

    const [user] = await this.prisma.$transaction([
      this.prisma.user.update({
        where: { id: record.userId },
        data: { emailVerifiedAt: record.user.emailVerifiedAt ?? new Date() },
      }),
      this.prisma.emailToken.update({ where: { id: record.id }, data: { usedAt: new Date() } }),
    ]);
    return this.sessions.create(user, userAgent);
  }

  /**
   * Called repeatedly by the device that registered while it shows "confirm your e-mail".
   * Returns null while the e-mail is still unconfirmed.
   */
  async completeRegistration(waitToken: string, userAgent: string | undefined): Promise<SessionDto | null> {
    const record = await this.prisma.emailToken.findFirst({
      where: {
        type: EmailTokenType.REGISTRATION_WAIT,
        tokenHash: sha256(waitToken),
        usedAt: null,
        expiresAt: { gt: new Date() },
      },
      include: { user: true },
    });
    if (!record) {
      throw ApiError.tokenInvalid();
    }
    if (!record.user.emailVerifiedAt) {
      return null;
    }
    await this.prisma.emailToken.update({ where: { id: record.id }, data: { usedAt: new Date() } });
    return this.sessions.create(record.user, userAgent);
  }

  async login(input: LoginInput, userAgent: string | undefined): Promise<SessionDto> {
    const user = await this.prisma.user.findUnique({ where: { email: input.email } });
    if (!user) {
      await this.passwords.verifyAgainstDummy(input.password);
      throw ApiError.invalidCredentials();
    }
    if (!(await this.passwords.verify(user.passwordHash, input.password))) {
      throw ApiError.invalidCredentials();
    }
    // Checked only after the password, so this state is revealed to the owner alone.
    if (!user.emailVerifiedAt) {
      throw new ApiError(HttpStatus.FORBIDDEN, ErrorCode.EMAIL_NOT_VERIFIED, 'E-mail is not verified');
    }
    return this.sessions.create(user, userAgent);
  }

  /** Always succeeds from the caller's point of view. */
  async requestPasswordReset(email: string): Promise<void> {
    const user = await this.prisma.user.findUnique({ where: { email } });
    if (!user) {
      return;
    }
    const code = randomDigits(RESET_CODE_LENGTH);
    await this.replaceToken(user.id, EmailTokenType.RESET_PASSWORD, this.hashResetCode(user.id, code), RESET_CODE_TTL_MS);
    await this.mail.send(resetPasswordMail(user.email, code));
  }

  async resetPassword(input: ResetPasswordInput): Promise<void> {
    const user = await this.prisma.user.findUnique({ where: { email: input.email } });
    const record = user
      ? await this.prisma.emailToken.findFirst({
          where: {
            userId: user.id,
            type: EmailTokenType.RESET_PASSWORD,
            usedAt: null,
            expiresAt: { gt: new Date() },
          },
        })
      : null;
    if (!user || !record || record.attempts >= RESET_CODE_MAX_ATTEMPTS) {
      throw ApiError.tokenInvalid();
    }

    if (!safeEqualHex(record.tokenHash, this.hashResetCode(user.id, input.code))) {
      // Count the wrong guess; after a few the code stops working altogether.
      await this.prisma.emailToken.update({
        where: { id: record.id },
        data: { attempts: { increment: 1 } },
      });
      throw ApiError.tokenInvalid();
    }

    const passwordHash = await this.passwords.hash(input.newPassword);
    await this.prisma.$transaction([
      this.prisma.user.update({
        where: { id: user.id },
        // Receiving the code proves control of the mailbox, which is what verification means.
        data: { passwordHash, emailVerifiedAt: user.emailVerifiedAt ?? new Date() },
      }),
      this.prisma.emailToken.update({ where: { id: record.id }, data: { usedAt: new Date() } }),
    ]);
    // Whoever knew the old password is signed out everywhere.
    await this.sessions.revokeAllForUser(user.id);
  }

  /** Permanently removes the account. Sessions and tokens go with it (cascade). */
  async deleteAccount(user: User, password: string): Promise<void> {
    if (!(await this.passwords.verify(user.passwordHash, password))) {
      throw ApiError.invalidCredentials();
    }
    await this.prisma.user.delete({ where: { id: user.id } });
  }

  private async sendVerificationLink(user: User): Promise<void> {
    const token = randomToken();
    await this.replaceToken(user.id, EmailTokenType.VERIFY_EMAIL, sha256(token), VERIFY_LINK_TTL_MS);
    const link = `${this.env.APP_WEB_URL}/verify-email?token=${encodeURIComponent(token)}`;
    await this.mail.send(verifyEmailMail(user.email, user.fullName, link));
  }

  /** Keeps at most one live token of each type per user: issuing a new one cancels the old. */
  private async replaceToken(userId: string, type: EmailTokenType, tokenHash: string, ttlMs: number): Promise<void> {
    await this.prisma.$transaction([
      this.prisma.emailToken.deleteMany({ where: { userId, type } }),
      this.prisma.emailToken.create({
        data: { userId, type, tokenHash, expiresAt: new Date(Date.now() + ttlMs) },
      }),
    ]);
  }

  private hashResetCode(userId: string, code: string): string {
    return hmacSha256(`${userId}:${code}`, this.env.JWT_SECRET);
  }
}
