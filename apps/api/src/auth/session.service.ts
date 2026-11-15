import { Inject, Injectable } from '@nestjs/common';
import { JwtService } from '@nestjs/jwt';
import { SessionDto, UserDto } from '@homevolve/shared';
import { User } from '@prisma/client';
import { ApiError } from '../common/api-error';
import { ENV, Env } from '../config/env';
import { PrismaService } from '../prisma/prisma.service';
import { randomToken, safeEqualHex, sha256 } from './token.util';

const ACCESS_TOKEN_TTL_SECONDS = 15 * 60;
const SESSION_TTL_DAYS = 30;

export interface AccessTokenPayload {
  /** User id. */
  sub: string;
  /** Session id: lets the server reject tokens of a revoked session at once. */
  sid: string;
}

export function toUserDto(user: User): UserDto {
  return {
    id: user.id,
    email: user.email,
    fullName: user.fullName,
    emailVerified: user.emailVerifiedAt !== null,
  };
}

/**
 * Sessions: a short-lived access token (JWT) plus a rotating refresh token.
 * The refresh token is "<sessionId>.<secret>"; only the SHA-256 of the secret is stored.
 */
@Injectable()
export class SessionService {
  constructor(
    private readonly prisma: PrismaService,
    private readonly jwt: JwtService,
    @Inject(ENV) private readonly env: Env,
  ) {}

  async create(user: User, userAgent: string | undefined): Promise<SessionDto> {
    const secret = randomToken();
    const session = await this.prisma.session.create({
      data: {
        userId: user.id,
        refreshTokenHash: sha256(secret),
        userAgent: userAgent?.slice(0, 255),
        expiresAt: daysFromNow(SESSION_TTL_DAYS),
      },
    });
    return this.toDto(user, session.id, secret);
  }

  /**
   * Exchanges a refresh token for a new pair and invalidates the old one.
   * Presenting an already-used token means it was copied, so the whole session is revoked.
   */
  async rotate(refreshToken: string): Promise<SessionDto> {
    const [sessionId, secret] = refreshToken.split('.');
    if (!sessionId || !secret || !isUuid(sessionId)) {
      throw ApiError.unauthenticated();
    }

    const session = await this.prisma.session.findUnique({
      where: { id: sessionId },
      include: { user: true },
    });
    if (!session || session.revokedAt || session.expiresAt < new Date()) {
      throw ApiError.unauthenticated();
    }
    if (!safeEqualHex(session.refreshTokenHash, sha256(secret))) {
      await this.revoke(session.id);
      throw ApiError.unauthenticated();
    }

    const nextSecret = randomToken();
    await this.prisma.session.update({
      where: { id: session.id },
      data: {
        refreshTokenHash: sha256(nextSecret),
        lastUsedAt: new Date(),
        expiresAt: daysFromNow(SESSION_TTL_DAYS),
      },
    });
    return this.toDto(session.user, session.id, nextSecret);
  }

  async revoke(sessionId: string): Promise<void> {
    await this.prisma.session.updateMany({
      where: { id: sessionId, revokedAt: null },
      data: { revokedAt: new Date() },
    });
  }

  async revokeAllForUser(userId: string): Promise<void> {
    await this.prisma.session.updateMany({
      where: { userId, revokedAt: null },
      data: { revokedAt: new Date() },
    });
  }

  /** Signs the session out given only its refresh token; silently ignores unknown tokens. */
  async revokeByRefreshToken(refreshToken: string): Promise<void> {
    const [sessionId] = refreshToken.split('.');
    if (sessionId && isUuid(sessionId)) {
      await this.revoke(sessionId);
    }
  }

  /** Verifies an access token and confirms its session is still alive. Returns the user. */
  async authenticate(accessToken: string): Promise<{ user: User; sessionId: string }> {
    let payload: AccessTokenPayload;
    try {
      payload = await this.jwt.verifyAsync<AccessTokenPayload>(accessToken, {
        secret: this.env.JWT_SECRET,
      });
    } catch {
      throw ApiError.unauthenticated();
    }

    const session = await this.prisma.session.findUnique({
      where: { id: payload.sid },
      include: { user: true },
    });
    if (!session || session.revokedAt || session.expiresAt < new Date() || session.userId !== payload.sub) {
      throw ApiError.unauthenticated();
    }
    return { user: session.user, sessionId: session.id };
  }

  private async toDto(user: User, sessionId: string, secret: string): Promise<SessionDto> {
    const payload: AccessTokenPayload = { sub: user.id, sid: sessionId };
    const accessToken = await this.jwt.signAsync(payload, {
      secret: this.env.JWT_SECRET,
      expiresIn: ACCESS_TOKEN_TTL_SECONDS,
    });
    return { accessToken, refreshToken: `${sessionId}.${secret}`, user: toUserDto(user) };
  }
}

function daysFromNow(days: number): Date {
  return new Date(Date.now() + days * 24 * 60 * 60 * 1000);
}

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value);
}
