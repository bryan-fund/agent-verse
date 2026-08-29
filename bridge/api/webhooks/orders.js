// api/webhooks/orders.js — Vercel Serverless Function
// Receives Shopify `orders/create` webhooks and creates a QuickBooks Online Sales Receipt.
const fetch =
  typeof globalThis.fetch === 'function' ? globalThis.fetch : require('node-fetch').default;

// Minimal QBO access-token helper. Prefers a refresh-token URL when configured so
// the access token is always fresh; otherwise exchanges the stored refresh token.
async function getQboAccessToken() {
  const clientId = process.env.QBO_CLIENT_ID;
  const clientSecret = process.env.QBO_CLIENT_SECRET;
  const companyId = process.env.QBO_COMPANY_ID;
  if (!clientId || !clientSecret) {
    throw new Error('QBO_CLIENT_ID / QBO_CLIENT_SECRET must be configured');
  }
  const refreshUrl = process.env.QBO_REFRESH_TOKEN_URL;
  let refreshToken = process.env.QBO_REFRESH_TOKEN;
  if (refreshUrl) {
    const r = await fetch(refreshUrl, { method: 'POST' });
    if (!r.ok) throw new Error(`refresh token url failed: ${r.status}`);
    const j = await r.json();
    refreshToken = j.refresh_token || refreshToken;
  }
  if (!refreshToken) throw new Error('QBO_REFRESH_TOKEN must be configured');
  const basic = Buffer.from(`${clientId}:${clientSecret}`).toString('base64');
  const form = new URLSearchParams({
    grant_type: 'refresh_token',
    refresh_token: refreshToken,
  });
  const tokenResp = await fetch('https://oauth.platform.intuit.com/oauth2/v1/token', {
    method: 'POST',
    headers: {
      Authorization: `Basic ${basic}`,
      'Content-Type': 'application/x-www-form-urlencoded',
      Accept: 'application/json',
    },
    body: form.toString(),
  });
  if (!tokenResp.ok) {
    const detail = await tokenResp.text();
    throw new Error(`QBO token refresh failed (${tokenResp.status}): ${detail}`);
  }
  const tokenJson = await tokenResp.json();
  return { accessToken: tokenJson.access_token, companyId };
}

async function qboFetch(accessToken, companyId, method, path, body) {
  const url = `https://quickbooks.api.intuit.com/v3/company/${companyId}/${path}`;
  const res = await fetch(url, {
    method,
    headers: {
      Authorization: `Bearer ${accessToken}`,
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch (_) {
    /* not JSON */
  }
  return { status: res.status, json, text };
}

// Find or create a QuickBooks customer by Shopify email.
async function ensureCustomer(accessToken, companyId, order) {
  const email = (order.email || '').toLowerCase().trim();
  const name =
    [order.customer && order.customer.first_name, order.customer && order.customer.last_name]
      .filter(Boolean)
      .join(' ') || order.name || 'Shopify Customer';
  const company = order.customer && order.customer.company_name;
  if (email) {
    const q = await qboFetch(accessToken, companyId, 'GET', `query?query=${encodeURIComponent(
      "select * from Customer where PrimaryEmailAddr = '" + email.replace(/'/g, "\\'") + "'"
    )}`);
    const found = q.json && q.json.QueryResponse && q.json.QueryResponse.Customer;
    if (found && found.length) return found[0].Id;
  }
  const create = await qboFetch(accessToken, companyId, 'POST', 'customer', {
    DisplayName: `${name} (${order.id})`,
    PrimaryEmailAddr: email ? { Address: email } : undefined,
    CompanyName: company || undefined,
  });
  const created = create.json && create.json.Customer;
  if (!created) throw new Error(`customer create failed: ${create.text}`);
  return created.Id;
}

// Find or create a QuickBooks item by Shopify product title.
async function ensureItem(accessToken, companyId, lineItem, incomeAccountId) {
  const title = lineItem.title || lineItem.name || lineItem.sku || `Shopify Item ${lineItem.id || ''}`;
  const sku = lineItem.sku;
  if (sku) {
    const q = await qboFetch(accessToken, companyId, 'GET', `query?query=${encodeURIComponent(
      "select * from Item where Sku = '" + sku.replace(/'/g, "\\'") + "'"
    )}`);
    const found = q.json && q.json.QueryResponse && q.json.QueryResponse.Item;
    if (found && found.length) return found[0].Id;
  }
  const create = await qboFetch(accessToken, companyId, 'POST', 'item', {
    Name: title,
    Type: 'Service',
    IncomeAccountRef: { value: incomeAccountId },
    UnitPrice: Number(lineItem.price || 0),
  });
  const created = create.json && create.json.Item;
  if (!created) throw new Error(`item create failed: ${create.text}`);
  return created.Id;
}

export default async function handler(req, res) {
  if (req.method === 'GET') {
    return res
      .status(200)
      .json({ ok: true, service: 'shopify-quickbooks-bridge' });
  }
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'GET, POST');
    return res.status(405).json({ error: 'method_not_allowed' });
  }
  // Verify Shopify HMAC. Compute over the raw body string Vercel provides.
  const crypto = require('crypto');
  const rawBody =
    typeof req.body === 'string' ? req.body : JSON.stringify(req.body || {});
  const secret = process.env.SHOPIFY_WEBHOOK_SECRET || '';
  const digest = crypto
    .createHmac('sha256', secret)
    .update(rawBody, 'utf8')
    .digest('base64');
  const provided = req.headers['x-shopify-hmac-sha256'] || '';
  if (secret && provided && !crypto.timingSafeEqual(Buffer.from(digest), Buffer.from(provided))) {
    return res.status(401).json({ error: 'invalid_hmac' });
  }
  const order = typeof req.body === 'object' ? req.body : JSON.parse(rawBody);
  if (!order || !order.id) {
    return res.status(400).json({ error: 'invalid_order_payload' });
  }
  try {
    const { accessToken, companyId } = await getQboAccessToken();
    const customerId = await ensureCustomer(accessToken, companyId, order);
    const incomeAccountId = process.env.QBO_INCOME_ACCOUNT_ID;
    const depositAccountId = process.env.QBO_DEPOSIT_ACCOUNT_ID;
    if (!incomeAccountId) throw new Error('QBO_INCOME_ACCOUNT_ID must be configured');
    if (!depositAccountId) throw new Error('QBO_DEPOSIT_ACCOUNT_ID must be configured');
    const lineItems = (order.line_items || []).map((li, i) => {
      const qty = Number(li.quantity || 1);
      const unitPrice = Number(li.price || 0);
      return ensureItem(accessToken, companyId, li, incomeAccountId).then((itemId) => ({
        Amount: Number((qty * unitPrice).toFixed(2)),
        Description: li.title || li.name,
        DetailType: 'SalesItemLineDetail',
        SalesItemLineDetail: {
          ItemRef: { value: itemId },
          Qty: qty,
          UnitPrice: unitPrice,
          TaxCodeRef: { value: 'NON' },
        },
      }));
    });
    const resolvedLines = await Promise.all(lineItems);
    const totalAmt = Number(order.total_price || 0);
    const salesReceipt = {
      CustomerRef: { value: customerId },
      DepositToAccountRef: { value: depositAccountId },
      DocNumber: String(order.id),
      TxnDate: (order.created_at || new Date().toISOString()).slice(0, 10),
      PrivateNote: `Shopify order #${order.name || order.id} via webhook`,
      TotalAmt: totalAmt,
      Line: resolvedLines,
    };
    const createResp = await qboFetch(accessToken, companyId, 'POST', 'salesreceipt', salesReceipt);
    if (createResp.status >= 400) {
      return res.status(502).json({ error: 'qbo_create_failed', detail: createResp.text });
    }
    const receipt = createResp.json && createResp.json.SalesReceipt;
    return res.status(200).json({
      ok: true,
      shopify_order_id: String(order.id),
      quickbooks_sales_receipt_id: receipt && receipt.Id,
      quickbooks_doc_number: receipt && receipt.DocNumber,
    });
  } catch (err) {
    return res.status(500).json({ error: 'bridge_failed', message: String(err.message || err) });
  }
}
