# Shopify → QuickBooks Bridge

Receives Shopify `orders/create` webhooks and creates matching **Sales Receipts** in QuickBooks Online, so every new Shopify order populates QuickBooks automatically.

## How it works

1. Shopify fires an `orders/create` webhook to the deployed Vercel URL.
2. The `api/webhooks/orders.js` serverless function parses the order (customer + line items + totals in USD).
3. It maps each Shopify order to a QuickBooks **Sales Receipt**: customer by email, line items by Shopify product title, deposited to the configured bank account.
4. A Sales Receipt is created in QuickBooks via the QBO REST API.

## Configuration (Vercel environment variables)

- `QBO_COMPANY_ID` – QuickBooks realm/company ID
- `QBO_CLIENT_ID` / `QBO_CLIENT_SECRET` – OAuth2 credentials for the QBO app
- `QBO_REFRESH_TOKEN` – long-lived refresh token
- `QBO_REFRESH_TOKEN_URL` – (optional) endpoint that returns a fresh `{ access_token, refresh_token }` from a secret store; if set, the function refreshes on every request so the token never expires
- `QBO_DEPOSIT_ACCOUNT_ID` – QuickBooks bank/asset account to deposit receipts into
- `QBO_INCOME_ACCOUNT_ID` – QuickBooks income account for sales receipts
- `SHOPIFY_WEBHOOK_SECRET` – HMAC secret to verify the `X-Shopify-Hmac-SHA256` header

## Endpoints

- `GET /` – health check (`{ ok: true, service: 'shopify-quickbooks-bridge' }`)
- `POST /webhooks/orders` – Shopify `orders/create` webhook target

## Deployment

Deployed to Vercel. Register the webhook URL (`https://<project>.vercel.app/webhooks/orders`) in Shopify Admin → Notifications → Webhooks with topic `orders/create`.
