import { CanActivate, createParamDecorator, ExecutionContext, Injectable } from '@nestjs/common';
import { User } from '@prisma/client';
import type { Request } from 'express';
import { ApiError } from '../common/api-error';
import { SessionService } from './session.service';

export interface AuthenticatedRequest extends Request {
  user: User;
  sessionId: string;
}

/** Requires a valid "Authorization: Bearer <access token>" header on the route. */
@Injectable()
export class AuthGuard implements CanActivate {
  constructor(private readonly sessions: SessionService) {}

  async canActivate(context: ExecutionContext): Promise<boolean> {
    const request = context.switchToHttp().getRequest<AuthenticatedRequest>();
    const [scheme, token] = (request.headers.authorization ?? '').split(' ');
    if (scheme !== 'Bearer' || !token) {
      throw ApiError.unauthenticated();
    }
    const { user, sessionId } = await this.sessions.authenticate(token);
    request.user = user;
    request.sessionId = sessionId;
    return true;
  }
}

/** Injects the signed-in user into a handler protected by AuthGuard. */
export const CurrentUser = createParamDecorator((_data: unknown, context: ExecutionContext): User => {
  return context.switchToHttp().getRequest<AuthenticatedRequest>().user;
});
