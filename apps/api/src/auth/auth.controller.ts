import { Body, Controller, Delete, Get, Headers, HttpCode, HttpStatus, Post, Res, UseGuards } from '@nestjs/common';
import { Throttle } from '@nestjs/throttler';
import {
  DeleteAccountInput,
  deleteAccountSchema,
  EmailOnlyInput,
  emailOnlySchema,
  LoginInput,
  loginSchema,
  RefreshInput,
  refreshSchema,
  RegisterInput,
  registerSchema,
  ResetPasswordInput,
  resetPasswordSchema,
  SessionDto,
  UserDto,
  VerifyEmailInput,
  verifyEmailSchema,
} from '@homevolve/shared';
import { User } from '@prisma/client';
import type { Response } from 'express';
import { z } from 'zod';
import { ZodValidationPipe } from '../common/zod-validation.pipe';
import { AuthGuard, CurrentUser } from './auth.guard';
import { AuthService, RegistrationResult } from './auth.service';
import { SessionService, toUserDto } from './session.service';

const waitTokenSchema = z.object({ waitToken: z.string().min(20).max(200) });

/** Stricter limit for endpoints that accept passwords, codes or send e-mail. */
const SENSITIVE = { default: { limit: 10, ttl: 60_000 } };

@Controller('auth')
export class AuthController {
  constructor(
    private readonly auth: AuthService,
    private readonly sessions: SessionService,
  ) {}

  @Post('register')
  @Throttle(SENSITIVE)
  register(@Body(new ZodValidationPipe(registerSchema)) body: RegisterInput): Promise<RegistrationResult> {
    return this.auth.register(body);
  }

  @Post('resend-verification')
  @HttpCode(HttpStatus.NO_CONTENT)
  @Throttle(SENSITIVE)
  async resendVerification(@Body(new ZodValidationPipe(emailOnlySchema)) body: EmailOnlyInput): Promise<void> {
    await this.auth.resendVerification(body.email);
  }

  @Post('verify-email')
  @HttpCode(HttpStatus.OK)
  @Throttle(SENSITIVE)
  verifyEmail(
    @Body(new ZodValidationPipe(verifyEmailSchema)) body: VerifyEmailInput,
    @Headers('user-agent') userAgent?: string,
  ): Promise<SessionDto> {
    return this.auth.verifyEmail(body.token, userAgent);
  }

  /** 200 with a session once the e-mail is confirmed; 202 with no body while still waiting. */
  @Post('complete-registration')
  async completeRegistration(
    @Body(new ZodValidationPipe(waitTokenSchema)) body: { waitToken: string },
    @Res({ passthrough: true }) response: Response,
    @Headers('user-agent') userAgent?: string,
  ): Promise<SessionDto | undefined> {
    const session = await this.auth.completeRegistration(body.waitToken, userAgent);
    response.status(session ? HttpStatus.OK : HttpStatus.ACCEPTED);
    return session ?? undefined;
  }

  @Post('login')
  @HttpCode(HttpStatus.OK)
  @Throttle(SENSITIVE)
  login(
    @Body(new ZodValidationPipe(loginSchema)) body: LoginInput,
    @Headers('user-agent') userAgent?: string,
  ): Promise<SessionDto> {
    return this.auth.login(body, userAgent);
  }

  @Post('refresh')
  @HttpCode(HttpStatus.OK)
  refresh(@Body(new ZodValidationPipe(refreshSchema)) body: RefreshInput): Promise<SessionDto> {
    return this.sessions.rotate(body.refreshToken);
  }

  @Post('logout')
  @HttpCode(HttpStatus.NO_CONTENT)
  async logout(@Body(new ZodValidationPipe(refreshSchema)) body: RefreshInput): Promise<void> {
    await this.sessions.revokeByRefreshToken(body.refreshToken);
  }

  @Post('forgot-password')
  @HttpCode(HttpStatus.NO_CONTENT)
  @Throttle(SENSITIVE)
  async forgotPassword(@Body(new ZodValidationPipe(emailOnlySchema)) body: EmailOnlyInput): Promise<void> {
    await this.auth.requestPasswordReset(body.email);
  }

  @Post('reset-password')
  @HttpCode(HttpStatus.NO_CONTENT)
  @Throttle(SENSITIVE)
  async resetPassword(@Body(new ZodValidationPipe(resetPasswordSchema)) body: ResetPasswordInput): Promise<void> {
    await this.auth.resetPassword(body);
  }

  @Get('me')
  @UseGuards(AuthGuard)
  me(@CurrentUser() user: User): UserDto {
    return toUserDto(user);
  }

  /** Account deletion from inside the app (required by Google Play). */
  @Delete('me')
  @UseGuards(AuthGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  @Throttle(SENSITIVE)
  async deleteAccount(
    @CurrentUser() user: User,
    @Body(new ZodValidationPipe(deleteAccountSchema)) body: DeleteAccountInput,
  ): Promise<void> {
    await this.auth.deleteAccount(user, body.password);
  }
}
