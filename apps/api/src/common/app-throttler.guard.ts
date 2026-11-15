import { Injectable } from '@nestjs/common';
import { ThrottlerGuard } from '@nestjs/throttler';

/**
 * Rate limiting for every route.
 *
 * Browser test suites sign in dozens of times a minute from one address, which is exactly
 * what the limiter exists to stop. They may switch it off with RATE_LIMIT_DISABLED=true,
 * but that switch is ignored in production no matter how the server is configured.
 */
@Injectable()
export class AppThrottlerGuard extends ThrottlerGuard {
  protected override async shouldSkip(): Promise<boolean> {
    return process.env.NODE_ENV !== 'production' && process.env.RATE_LIMIT_DISABLED === 'true';
  }
}
