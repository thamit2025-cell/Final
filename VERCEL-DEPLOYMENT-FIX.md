# Fixing the Vercel “Couldn't find any 'pages' or 'app' directory” error

## What was checked

This project is already structured as a Next.js App Router application. The repository root contains all of these together:

- `package.json`
- `next.config.ts`
- `vercel.json`
- `app/layout.tsx`
- `app/page.tsx`
- `app/globals.css`

The `app` directory is therefore present in the supplied project archive. The reported error means Vercel is not running Next.js from the directory that contains this `app` folder (or the archive was uploaded without extracting its contents).

## Required Vercel settings

1. Open the project in Vercel.
2. Go to **Settings → Build and Deployment → Build and Development Settings**.
3. Set **Root Directory** to the repository root (`.` / leave the field at the root). Do not set it to `app`, `frontend`, `backend`, or another subfolder.
4. Framework Preset: **Next.js**.
5. Build Command: `npm run build` (or use the project default).
6. Install Command: `npm install` (or use the project default).
7. Save changes.
8. Go to **Deployments**, open the latest failed deployment, and choose **Redeploy**. If asked whether to use the existing build cache, choose **Redeploy without cache** for this first retry.

## If deploying by file upload

Extract this ZIP on your computer first. Upload the *contents* of the extracted project folder, not the ZIP file and not a parent folder containing the project folder. At the Vercel project root, `package.json` and the `app` folder must be side by side.

The correct layout is:

```text
project-root/
  app/
    layout.tsx
    page.tsx
    globals.css
  components/
  lib/
  package.json
  next.config.ts
  vercel.json
```

Do not choose `app/` as the Vercel Root Directory. Next.js expects `app/` to be inside the project root.

## Important verification note

The archive's directory layout and Next.js configuration were checked. A complete local production build could not be confirmed in this environment because dependency installation did not finish. After correcting Vercel's Root Directory, redeploy and share the *new* build log if a different error appears; that would be a separate build issue to fix.
