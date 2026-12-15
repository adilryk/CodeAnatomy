import { Router } from "express";
import { AuthController } from "./controllers/auth";

export const router = Router();
const controller = new AuthController();

router.post("/login", (req, res) => controller.login(req, res));
