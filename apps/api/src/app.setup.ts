import { INestApplication } from '@nestjs/common';
import helmet from 'helmet';
import { AllExceptionsFilter } from './common/all-exceptions.filter';
import { ENV, Env } from './config/env';

/**
 * Everything that must be identical in production and in tests:
 * route prefix, security headers, CORS and the error format.
 */
export function configureApp(app: INestApplication): void {
  const env = app.get<Env>(ENV);

  app.setGlobalPrefix('api');
  app.use(helmet());
  app.enableCors({
    // Only the known app origins may call the API from a browser or WebView.
    origin: env.CORS_ORIGINS.length > 0 ? env.CORS_ORIGINS : false,
    methods: ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'],
    allowedHeaders: ['Content-Type', 'Authorization', 'Idempotency-Key'],
  });
  app.useGlobalFilters(new AllExceptionsFilter());
  app.enableShutdownHooks();
}
