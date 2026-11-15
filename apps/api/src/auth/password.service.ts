import { Injectable } from '@nestjs/common';
import * as argon2 from 'argon2';

/** Password hashing with Argon2id (the current OWASP recommendation). */
@Injectable()
export class PasswordService {
  /** A valid hash of a random value, used to keep login timing equal for unknown e-mails. */
  private dummyHash: Promise<string> | null = null;

  hash(password: string): Promise<string> {
    return argon2.hash(password, { type: argon2.argon2id });
  }

  async verify(hash: string, password: string): Promise<boolean> {
    try {
      return await argon2.verify(hash, password);
    } catch {
      return false;
    }
  }

  /**
   * Spends the same time as a real check when the account does not exist,
   * so response time cannot be used to find out which e-mails are registered.
   */
  async verifyAgainstDummy(password: string): Promise<void> {
    this.dummyHash ??= this.hash('dummy-password-for-timing');
    await this.verify(await this.dummyHash, password);
  }
}
