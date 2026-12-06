# Start MicroFlex Commerce on Windows 11

This plain-English guide gets the complete **MicroFlex Commerce Platform v1.0.0** running on your Windows 11 computer so you can browse and test it in Google Chrome.

## 1. Install Required Software (One-Time Only)

Install these three free tools if you do not already have them:
1. **Docker Desktop for Windows**: https://www.docker.com/products/docker-desktop/ (open it after installing and wait until the bottom-left says **Engine running**).
2. **Node.js (v20 or v22 LTS)**: https://nodejs.org/
3. **Python 3.12**: https://www.python.org/downloads/windows/ (check **"Add python.exe to PATH"** during installation).

## 2. First-Time Setup (Automated)

1. Unzip `microflex-commerce-platform-complete-v1.0.0.zip` to a simple folder such as `C:\microflex`.
2. Open **PowerShell** inside the `microflex-commerce-platform-setup` folder (right-click the folder → **Open in Terminal**).
3. Run:
   ```powershell
   Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
   .\scripts\windows-setup.ps1
   ```
   This automatically creates `.env` with secure random keys, starts PostgreSQL 16 and Redis 7.2 in Docker, installs all Python and Node.js packages, runs all 8 database migrations, and seeds demo products and local test accounts.

## 3. Start the Platform & Open in Google Chrome

```powershell
.\scripts\windows-start.ps1
```

Your browser will open automatically to **http://localhost:3000**.

### Local URLs
- **Storefront Homepage**: http://localhost:3000
- **Product Catalog**: http://localhost:3000/products
- **Shopping Cart & Checkout**: http://localhost:3000/cart and http://localhost:3000/checkout
- **Sign In / Register**: http://localhost:3000/login and http://localhost:3000/register
- **Customer Portal**: http://localhost:3000/account
- **Order Tracking**: http://localhost:3000/track
- **Admin Dashboard**: http://localhost:3000/admin
- **Backend API**: http://localhost:8000
- **Interactive API Docs**: http://localhost:8000/docs

### Local Demo Accounts (Development Only)
- **Customer**: `customer@microflex.local` / `CustomerPass123!`
- **Admin (Super Admin)**: `admin@microflex.local` / `AdminPass123!`

## 4. Daily Controls

- **Check status**: `.\scripts\windows-status.ps1`
- **Stop safely (keeps all your data)**: `.\scripts\windows-stop.ps1`
- **Reset local database (wipes local data, asks confirmation)**: `.\scripts\windows-reset.ps1`

## 5. Required vs. Optional Integrations

- **Works immediately locally**: Storefront, Product Catalog, Cart, Demo/COD Checkout, Order Tracking, Customer Portal, Admin Dashboard (Products, Inventory, Orders, Shipping, Returns, Support, Reports, Staff/RBAC, CMS, Settings, Audit Logs, Membership, Loyalty, Finance/BNPL Ledger in Phase A).
- **Optional / Disabled by default**: Live ChatterMate.ai API (`CHATTERMATE_ENABLED=false`), live Bangladesh payment gateways (`LOCAL_PAYMENT_ENABLED=false`), live BNPL credit issuance (`BNPL_ENABLED=false`), Cloudflare R2 object storage, and Sentry error tracking.
