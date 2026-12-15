import express from "express";
import { router } from "./routes";

/** Build the express application. */
export function createServer() {
  const app = express();
  app.use(express.json());
  app.use(router);
  return app;
}

createServer().listen(3000);
