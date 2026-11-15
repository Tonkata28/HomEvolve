import 'reflect-metadata';
import { Logger } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { NestExpressApplication } from '@nestjs/platform-express';
import { AppModule } from './app.module';
import { configureApp } from './app.setup';
import { ENV, Env } from './config/env';

async function bootstrap(): Promise<void> {
  const app = await NestFactory.create<NestExpressApplication>(AppModule);
  // The hosting platform puts a proxy in front; trust it so rate limiting sees real client IPs.
  app.set('trust proxy', 1);
  configureApp(app);

  const env = app.get<Env>(ENV);
  await app.listen(env.PORT, '0.0.0.0');
  new Logger('Bootstrap').log(`HomEvolve API listening on port ${env.PORT}`);
}

void bootstrap();
