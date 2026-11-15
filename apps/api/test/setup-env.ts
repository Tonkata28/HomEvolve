/**
 * Environment for automated tests. Runs before every test file.
 * Tests use their own database (homevolve_test) so development data is never touched.
 */
process.env.NODE_ENV = 'test';
process.env.DATABASE_URL =
  process.env.TEST_DATABASE_URL ?? 'postgresql://homevolve:homevolve@localhost:5432/homevolve_test';
process.env.JWT_SECRET = 'test-secret-test-secret-test-secret-1234';
process.env.APP_WEB_URL = 'http://localhost:5173';
process.env.CORS_ORIGINS = 'http://localhost:5173';
