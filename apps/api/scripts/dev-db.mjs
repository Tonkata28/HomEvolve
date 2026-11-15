/**
 * Starts a real PostgreSQL server without Docker, for machines where Docker is unavailable.
 * It listens on the same port and uses the same credentials as docker-compose.yml,
 * so nothing else in the project needs to change.
 *
 *   pnpm --filter @homevolve/api db:local
 *
 * Data is kept in apps/api/.pgdata (ignored by git). Stop with Ctrl+C.
 */
import EmbeddedPostgres from 'embedded-postgres';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const dataDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '.pgdata');
const firstRun = !existsSync(path.join(dataDir, 'PG_VERSION'));

const postgres = new EmbeddedPostgres({
  databaseDir: dataDir,
  user: 'homevolve',
  password: 'homevolve',
  port: 5432,
  persistent: true,
  initdbFlags: ['--encoding=UTF8', '--locale=C'],
});

if (firstRun) {
  await postgres.initialise();
}
await postgres.start();

if (firstRun) {
  await postgres.createDatabase('homevolve');
  await postgres.createDatabase('homevolve_test');
}

console.log('PostgreSQL is ready on localhost:5432 (databases: homevolve, homevolve_test)');

const stop = async () => {
  await postgres.stop();
  process.exit(0);
};
process.on('SIGINT', stop);
process.on('SIGTERM', stop);
