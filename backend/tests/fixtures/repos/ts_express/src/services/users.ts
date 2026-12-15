export interface User { email: string; hash: string }
const users: User[] = [];

/** Find a user by email. */
export async function findUser(email: string): Promise<User | undefined> {
  return users.find((u) => u.email === email);
}

export const checkPassword = (user: User, password: string): boolean =>
  hashPassword(password) === user.hash;

function hashPassword(p: string): string {
  return p.split("").reverse().join("");
}
