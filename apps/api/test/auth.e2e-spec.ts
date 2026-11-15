import request from 'supertest';
import { ErrorCode } from '@homevolve/shared';
import { createTestApp, resetDatabase, TestApp } from './test-app';

const MARIA = {
  fullName: 'Мария Иванова',
  email: 'maria@example.com',
  password: 'correct-horse-battery',
  acceptedTerms: true,
};

describe('auth', () => {
  let ctx: TestApp;
  const http = () => request(ctx.app.getHttpServer());

  beforeAll(async () => {
    ctx = await createTestApp();
  });

  beforeEach(async () => {
    await resetDatabase(ctx.prisma);
    ctx.mail.outbox.length = 0;
  });

  afterAll(async () => {
    await ctx.app.close();
  });

  /** Pulls the verification token out of the last e-mail, as a person clicking the link would. */
  function lastVerificationToken(): string {
    const mail = ctx.mail.outbox.filter((m) => m.subject.includes('Потвърди')).at(-1);
    const match = mail?.text.match(/token=([\w%-]+)/);
    if (!match?.[1]) throw new Error('No verification e-mail was sent');
    return decodeURIComponent(match[1]);
  }

  function lastResetCode(): string {
    const mail = ctx.mail.outbox.filter((m) => m.subject.includes('Код')).at(-1);
    const match = mail?.text.match(/(\d{6})/);
    if (!match?.[1]) throw new Error('No reset e-mail was sent');
    return match[1];
  }

  async function registerAndVerify(): Promise<{ accessToken: string; refreshToken: string }> {
    await http().post('/api/auth/register').send(MARIA).expect(201);
    const response = await http()
      .post('/api/auth/verify-email')
      .send({ token: lastVerificationToken() })
      .expect(200);
    return response.body;
  }

  describe('registration and e-mail confirmation', () => {
    it('creates an unverified account, sends a link and never stores the password itself', async () => {
      const response = await http().post('/api/auth/register').send(MARIA).expect(201);
      expect(response.body.email).toBe(MARIA.email);
      expect(typeof response.body.waitToken).toBe('string');

      const user = await ctx.prisma.user.findUniqueOrThrow({ where: { email: MARIA.email } });
      expect(user.emailVerifiedAt).toBeNull();
      expect(user.passwordHash).not.toContain(MARIA.password);
      expect(user.passwordHash.startsWith('$argon2id$')).toBe(true);
      expect(ctx.mail.outbox).toHaveLength(1);
    });

    it('rejects invalid input with a message per field', async () => {
      const response = await http()
        .post('/api/auth/register')
        .send({ ...MARIA, email: 'maria@abv', password: 'short' })
        .expect(400);
      expect(response.body.code).toBe(ErrorCode.VALIDATION_FAILED);
      expect(response.body.fields.email).toBe('Невалиден имейл');
      expect(response.body.fields.password).toBeDefined();
    });

    it('does not let an unverified account sign in', async () => {
      await http().post('/api/auth/register').send(MARIA).expect(201);
      const response = await http()
        .post('/api/auth/login')
        .send({ email: MARIA.email, password: MARIA.password })
        .expect(403);
      expect(response.body.code).toBe(ErrorCode.EMAIL_NOT_VERIFIED);
    });

    it('verifies the e-mail once; the same link cannot be used twice', async () => {
      await http().post('/api/auth/register').send(MARIA).expect(201);
      const token = lastVerificationToken();

      const first = await http().post('/api/auth/verify-email').send({ token }).expect(200);
      expect(first.body.user.emailVerified).toBe(true);
      expect(first.body.accessToken).toBeDefined();

      const second = await http().post('/api/auth/verify-email').send({ token }).expect(400);
      expect(second.body.code).toBe(ErrorCode.TOKEN_INVALID);
    });

    it('signs the registering device in automatically after confirmation', async () => {
      const { body } = await http().post('/api/auth/register').send(MARIA).expect(201);

      await http().post('/api/auth/complete-registration').send({ waitToken: body.waitToken }).expect(202);
      await http().post('/api/auth/verify-email').send({ token: lastVerificationToken() }).expect(200);

      const done = await http()
        .post('/api/auth/complete-registration')
        .send({ waitToken: body.waitToken })
        .expect(200);
      expect(done.body.user.email).toBe(MARIA.email);

      // Single use: the same wait token cannot mint a second session.
      await http().post('/api/auth/complete-registration').send({ waitToken: body.waitToken }).expect(400);
    });

    it('refuses a second account for a verified e-mail', async () => {
      await registerAndVerify();
      const response = await http().post('/api/auth/register').send(MARIA).expect(409);
      expect(response.body.code).toBe(ErrorCode.EMAIL_TAKEN);
    });

    it('resend answers the same for known and unknown e-mails', async () => {
      await http().post('/api/auth/register').send(MARIA).expect(201);
      await http().post('/api/auth/resend-verification').send({ email: MARIA.email }).expect(204);
      await http().post('/api/auth/resend-verification').send({ email: 'nobody@example.com' }).expect(204);
      expect(ctx.mail.outbox).toHaveLength(2);
    });
  });

  describe('login and sessions', () => {
    it('signs in with the right password and returns the profile', async () => {
      await registerAndVerify();
      const login = await http()
        .post('/api/auth/login')
        .send({ email: 'Maria@Example.com', password: MARIA.password })
        .expect(200);

      const me = await http()
        .get('/api/auth/me')
        .set('Authorization', `Bearer ${login.body.accessToken}`)
        .expect(200);
      expect(me.body).toEqual({
        id: expect.any(String),
        email: MARIA.email,
        fullName: MARIA.fullName,
        emailVerified: true,
      });
    });

    it('answers identically for a wrong password and an unknown e-mail', async () => {
      await registerAndVerify();
      const wrong = await http()
        .post('/api/auth/login')
        .send({ email: MARIA.email, password: 'wrong-password' })
        .expect(401);
      const unknown = await http()
        .post('/api/auth/login')
        .send({ email: 'nobody@example.com', password: 'wrong-password' })
        .expect(401);
      expect(wrong.body).toEqual(unknown.body);
      expect(wrong.body.code).toBe(ErrorCode.INVALID_CREDENTIALS);
    });

    it('rejects requests without a valid access token', async () => {
      await http().get('/api/auth/me').expect(401);
      await http().get('/api/auth/me').set('Authorization', 'Bearer not-a-token').expect(401);
    });

    it('rotates the refresh token and revokes the session if an old one is replayed', async () => {
      const first = await registerAndVerify();
      const second = await http()
        .post('/api/auth/refresh')
        .send({ refreshToken: first.refreshToken })
        .expect(200);
      expect(second.body.refreshToken).not.toBe(first.refreshToken);

      // Replaying the old token looks like theft: the whole session dies.
      await http().post('/api/auth/refresh').send({ refreshToken: first.refreshToken }).expect(401);
      await http().post('/api/auth/refresh').send({ refreshToken: second.body.refreshToken }).expect(401);
      await http().get('/api/auth/me').set('Authorization', `Bearer ${second.body.accessToken}`).expect(401);
    });

    it('logout ends the session immediately', async () => {
      const session = await registerAndVerify();
      await http().post('/api/auth/logout').send({ refreshToken: session.refreshToken }).expect(204);
      await http().get('/api/auth/me').set('Authorization', `Bearer ${session.accessToken}`).expect(401);
    });
  });

  describe('forgotten password', () => {
    it('sets a new password with the e-mailed code and signs out old sessions', async () => {
      const session = await registerAndVerify();
      await http().post('/api/auth/forgot-password').send({ email: MARIA.email }).expect(204);

      await http()
        .post('/api/auth/reset-password')
        .send({ email: MARIA.email, code: lastResetCode(), newPassword: 'a-brand-new-password' })
        .expect(204);

      await http().get('/api/auth/me').set('Authorization', `Bearer ${session.accessToken}`).expect(401);
      await http().post('/api/auth/login').send({ email: MARIA.email, password: MARIA.password }).expect(401);
      await http()
        .post('/api/auth/login')
        .send({ email: MARIA.email, password: 'a-brand-new-password' })
        .expect(200);
    });

    it('does not reveal whether an e-mail is registered', async () => {
      await http().post('/api/auth/forgot-password').send({ email: 'nobody@example.com' }).expect(204);
      expect(ctx.mail.outbox).toHaveLength(0);
    });

    it('locks the code after five wrong guesses, even if the sixth is right', async () => {
      await registerAndVerify();
      await http().post('/api/auth/forgot-password').send({ email: MARIA.email }).expect(204);
      const code = lastResetCode();
      const wrongCode = code === '000000' ? '000001' : '000000';

      for (let attempt = 0; attempt < 5; attempt += 1) {
        await http()
          .post('/api/auth/reset-password')
          .send({ email: MARIA.email, code: wrongCode, newPassword: 'a-brand-new-password' })
          .expect(400);
      }
      await http()
        .post('/api/auth/reset-password')
        .send({ email: MARIA.email, code, newPassword: 'a-brand-new-password' })
        .expect(400);
    });
  });

  describe('account deletion', () => {
    it('deletes the account only with the correct password', async () => {
      const session = await registerAndVerify();
      const auth = { Authorization: `Bearer ${session.accessToken}` };

      await http().delete('/api/auth/me').set(auth).send({ password: 'wrong-password' }).expect(401);
      await http().delete('/api/auth/me').set(auth).send({ password: MARIA.password }).expect(204);

      expect(await ctx.prisma.user.count()).toBe(0);
      expect(await ctx.prisma.session.count()).toBe(0);
    });
  });

  describe('protection against common attacks', () => {
    it('treats SQL in the e-mail field as plain invalid input', async () => {
      await registerAndVerify();
      await http()
        .post('/api/auth/login')
        .send({ email: "' OR 1=1 --", password: 'x' })
        .expect(400);
      expect(await ctx.prisma.user.count()).toBe(1);
    });

    it('sends security headers and hides the framework', async () => {
      const response = await http().get('/api/health').expect(200);
      expect(response.headers['x-content-type-options']).toBe('nosniff');
      expect(response.headers['x-powered-by']).toBeUndefined();
    });

    it('answers unknown routes with the shared error format', async () => {
      const response = await http().get('/api/nope').expect(404);
      expect(response.body.code).toBe(ErrorCode.NOT_FOUND);
    });
  });
});

describe('rate limiting', () => {
  it('blocks a burst of login attempts from one address', async () => {
    const ctx = await createTestApp({ throttling: true });
    await resetDatabase(ctx.prisma);
    const statuses: number[] = [];
    for (let attempt = 0; attempt < 12; attempt += 1) {
      const response = await request(ctx.app.getHttpServer())
        .post('/api/auth/login')
        .send({ email: 'nobody@example.com', password: 'guess' });
      statuses.push(response.status);
    }
    await ctx.app.close();

    expect(statuses.slice(0, 10).every((status) => status === 401)).toBe(true);
    expect(statuses.at(-1)).toBe(429);
  });
});
