import { findUser, checkPassword } from "../services/users";
import * as jwt from "../lib/jwt";

/** Handles authentication requests. */
export class AuthController extends BaseController {
  /** POST /login */
  async login(req: Request, res: Response) {
    const user = await findUser(req.body.email);
    if (!user || !checkPassword(user, req.body.password)) {
      return this.fail(res, 401);
    }
    return res.json({ token: jwt.signToken(user) });
  }

  fail(res: Response, status: number) {
    return res.status(status).json({ error: "invalid credentials" });
  }
}

class BaseController {}
