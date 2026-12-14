import type { Context } from "hono";

export type Env = {
  DB: D1Database;
  JOBS: KVNamespace;
  TURNSTILE_SECRET: string;
  IP_SALT: string;
  ORACLE_HMAC: string;
  ORACLE_BASE_URL: string;
  ALLOWED_ORIGIN: string;
};

export type AppVariables = {
  body: Record<string, unknown>;
  ipHash: string;
};

export type AppContext = Context<{ Bindings: Env; Variables: AppVariables }>;
