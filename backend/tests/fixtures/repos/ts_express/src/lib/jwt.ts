const SECRET = process.env.JWT_SECRET ?? "dev";

/** Sign a (fake) token for the user. */
export function signToken(user: { email: string }): string {
  return Buffer.from(`${user.email}.${SECRET}`).toString("base64");
}
