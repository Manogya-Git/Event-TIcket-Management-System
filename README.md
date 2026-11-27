# Event Ticket Management System

## Run locally

Use Node.js 22+ and Python 3.12+.

1. Install the backend dependencies and start Django:

   ```sh
   cd backend/TMS
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # macOS/Linux: source .venv/bin/activate
   python -m pip install -r requirements.txt
   python manage.py migrate
   python manage.py runserver
   ```

2. In another terminal, install and start the frontend:

   ```sh
   cd frontend
   npm install
   npm run dev
   ```

   Open the URL printed by Vite (normally http://localhost:5173). Its dev server
   proxies API and media requests to Django on port 8000.

For payment callbacks and email, set the corresponding `ESEWA_*`, `KHALTI_*`,
and `EMAIL_*` environment variables before starting Django. Development uses
SQLite and the eSewa test defaults in `settings.py`. When using Neon locally,
`neon deploy` writes `.env.local` at the project root; Django loads its
`DATABASE_URL` automatically. Application traffic uses Neon's pooled URL, and
`manage.py migrate` uses `DATABASE_URL_UNPOOLED` for schema changes.

## Production deployment

The deployment config uses Vercel for the frontend and Render for Django. Neon
provides PostgreSQL and Cloudinary stores uploaded images, so app restarts do not
lose data.

1. Push this repository to GitHub (both services deploy from the repository).
2. In Neon, use the configured project and copy both pooled and direct connection URLs.
3. In Cloudinary, create a free account and copy the `CLOUDINARY_URL` from its
   dashboard.
4. In Render, create a Blueprint from this repository and apply `render.yaml`.
   Set `DATABASE_URL` to the Neon pooled URL, `DATABASE_URL_UNPOOLED` to its direct URL, `CLOUDINARY_URL` to the Cloudinary URL,
   and set `FRONTEND_URL` and `CORS_ALLOWED_ORIGINS` to the Vercel site URL
   (for example, `https://your-site.vercel.app`). Render generates `SECRET_KEY`.
5. In Vercel, import the repository with `frontend` as the Root Directory. Set
   `VITE_DJANGO_BASE_URL` to `https://event-ticket-backend.onrender.com`, then
   deploy. The `vercel.json` rewrite supports React Router deep links.
6. Replace the generated Vercel URL in Render's `FRONTEND_URL` and
   `CORS_ALLOWED_ORIGINS` if it differs, then redeploy the backend.

Set production eSewa/Khalti and email credentials in Render's environment
settings as needed. Keep secrets out of Git. Free hosting can sleep when idle;
Render's free backend may take about a minute to wake. Neon and Cloudinary also
have monthly free usage limits, so this setup is for demos and small projects,
not a high-traffic ticketing service.
