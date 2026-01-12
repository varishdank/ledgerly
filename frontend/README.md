# Ledgerly web

Angular 22 standalone application with signals, Tailwind 4, and a light-first design
system (sidebar shell, accessible forms, dark mode).

## Scripts

```bash
npm start          # dev server on :4200, proxies /api → localhost:8000
npm run build      # production build
npm test -- --watch=false
npm run format
```

The access token is held in memory only. On load the app calls `/api/v1/auth/refresh`
so the HttpOnly refresh cookie can re-establish the session.
