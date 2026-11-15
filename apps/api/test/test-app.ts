import { INestApplication } from '@nestjs/common';
import { Test } from '@nestjs/testing';
import { AppModule } from '../src/app.module';
import { configureApp } from '../src/app.setup';
import { AppThrottlerGuard } from '../src/common/app-throttler.guard';
import { MailService } from '../src/mail/mail.service';
import { PrismaService } from '../src/prisma/prisma.service';

export interface TestApp {
  app: INestApplication;
  prisma: PrismaService;
  mail: MailService;
}

/**
 * Starts the real application against the test database.
 * Rate limiting is switched off by default so tests can call endpoints freely;
 * the rate-limit test turns it back on.
 */
export async function createTestApp(options: { throttling?: boolean } = {}): Promise<TestApp> {
  const builder = Test.createTestingModule({ imports: [AppModule] });
  if (!options.throttling) {
    builder.overrideProvider(AppThrottlerGuard).useValue({ canActivate: () => true });
  }
  const moduleRef = await builder.compile();

  const app = moduleRef.createNestApplication();
  configureApp(app);
  await app.init();

  return { app, prisma: app.get(PrismaService), mail: app.get(MailService) };
}

/** Empties every table so each test starts from a known state. */
export async function resetDatabase(prisma: PrismaService): Promise<void> {
  await prisma.$executeRawUnsafe('TRUNCATE TABLE "email_tokens", "sessions", "users" CASCADE');
}
