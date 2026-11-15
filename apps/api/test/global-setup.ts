import { execSync } from 'node:child_process';
import path from 'node:path';

/** Applies all migrations to the test database once, before any test runs. */
export default function globalSetup(): void {
  const databaseUrl =
    process.env.TEST_DATABASE_URL ?? 'postgresql://homevolve:homevolve@localhost:5432/homevolve_test';
  execSync('pnpm exec prisma migrate deploy', {
    cwd: path.resolve(__dirname, '..'),
    env: { ...process.env, DATABASE_URL: databaseUrl },
    stdio: 'inherit',
  });
}
