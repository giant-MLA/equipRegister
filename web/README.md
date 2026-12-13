# web

The Next.js App Router front end. It talks to the Django API, so start that first — the README
at the repo root covers the whole system, this file is only about this directory.

```bash
npm install
npm run dev          # dev server; prints the port it actually got
npm run build        # production build
npm start            # run the production build on 3000
npm run typecheck    # tsc --noEmit
npm run lint
npm run gen:api      # regenerate lib/api/schema.d.ts from the running API
```

Two things that catch people out:

- **The port.** 3000 is often busy on this machine, and `next dev` then moves to 3001 without
  failing. The URL to open is in the `- Local:` line it prints. Any port you use has to appear
  in `CORS_ALLOWED_ORIGINS` in the repo-root `.env`, otherwise sign-in fails at the browser
  with a network error — which reads like a wrong password but is not.
- **`npm run gen:api`** needs the API running on `http://127.0.0.1:8000`, because it reads
  `/api/schema/`. The generated types are committed, so you only need this after changing a
  serializer.

Demo logins are seeded by the API (`uv run python manage.py ensure_demo_users`) from
`api/accounts/demo_users.json` — four accounts, two viewers and two editors. The README at the
repo root lists the emails and passwords.
