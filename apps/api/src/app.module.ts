import { Module } from '@nestjs/common';
import { APP_GUARD } from '@nestjs/core';
import { ThrottlerModule } from '@nestjs/throttler';
import { AuthModule } from './auth/auth.module';
import { AppThrottlerGuard } from './common/app-throttler.guard';
import { ConfigModule } from './config/config.module';
import { HealthController } from './health/health.controller';
import { MailModule } from './mail/mail.module';
import { PrismaModule } from './prisma/prisma.module';

/**
 * Root of the modular monolith. Each business area is its own module
 * (see specifications/architecture_spec.md §5); they are added here as they are built.
 */
@Module({
  imports: [
    ConfigModule,
    PrismaModule,
    MailModule,
    // Baseline rate limit per IP address; sensitive routes tighten it further.
    ThrottlerModule.forRoot([{ name: 'default', ttl: 60_000, limit: 120 }]),
    AuthModule,
  ],
  controllers: [HealthController],
  // Registered as its own provider so tests can replace it; APP_GUARD then applies it to every route.
  providers: [AppThrottlerGuard, { provide: APP_GUARD, useExisting: AppThrottlerGuard }],
})
export class AppModule {}
