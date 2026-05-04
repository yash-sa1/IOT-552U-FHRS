import { createClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

if (!url || !key) {
  throw new Error(
    "Missing NEXT_PUBLIC_SUPABASE_URL or NEXT_PUBLIC_SUPABASE_ANON_KEY. " +
      "Copy web/.env.example to web/.env.local and fill them in."
  );
}

export const supabase = createClient(url, key, {
  auth: { persistSession: false },
  global: { fetch: (input, init) => fetch(input, { ...init, next: { revalidate: 3600 } }) },
});
