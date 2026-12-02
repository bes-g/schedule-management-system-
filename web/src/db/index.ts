import { neonConfig, Pool } from "@neondatabase/serverless";
import { drizzle, type NeonDatabase } from "drizzle-orm/neon-serverless";
import ws from "ws";
import * as schema from "@/db/schema";

neonConfig.webSocketConstructor = ws;

type Database = NeonDatabase<typeof schema>;

let pool: Pool | null = null;
let database: Database | null = null;

export function getDb(): Database {
  const url = process.env.DATABASE_URL;
  if (!url) {
    throw new Error("DATABASE_URL is not set.");
  }
  if (!database || !pool) {
    pool = new Pool({ connectionString: url });
    database = drizzle(pool, { schema });
  }
  return database;
}
