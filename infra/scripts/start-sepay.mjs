// One command to run the shop with SePay: checks this machine, starts the shop in Docker,
// then forwards SePay Test mode webhooks to it until Ctrl+C.
//   node infra/scripts/start-sepay.mjs           start everything
//   node infra/scripts/start-sepay.mjs --check   only report what is missing
// It is the normal shop (`docker compose up -d --build` in infra/) plus the webhook listener.
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const infraDir = join(dirname(fileURLToPath(import.meta.url)), '..');
const rootDir = join(infraDir, '..');
const checkOnly = process.argv.includes('--check');

const REQUIRED = {
  SEPAY_WEBHOOK_SECRET: 'secret of the webhook (HMAC-SHA256)',
  SEPAY_BANK: 'bank name, for example VietinBank',
  SEPAY_ACCOUNT_NUMBER: 'receiving account number in Test mode',
  SEPAY_ACCOUNT_HOLDER: 'name of the account holder',
};

function fail(lines) {
  console.error('\nCannot start yet. Missing:');
  for (const line of lines) console.error(`  - ${line}`);
  console.error('\nFix these, then run the same command again.');
  process.exit(1);
}

function readEnv(file) {
  const values = {};
  for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
    const match = /^\s*([A-Z0-9_]+)\s*=(.*)$/.exec(line);
    if (match) values[match[1]] = match[2].trim().replace(/^(["'])(.*)\1$/, '$2');
  }
  return values;
}

function docker(args, options = {}) {
  return spawnSync('docker', args, { cwd: infraDir, encoding: 'utf8', ...options });
}

/** On Windows the CLI is a .cmd file, which only starts through a shell: pass fixed or checked text. */
function sepay(args, options = {}) {
  return spawnSync(['sepay', ...args].join(' '), { encoding: 'utf8', shell: true, ...options });
}

function missingEnvFiles() {
  const folders = [
    'infra', 'api-gateway', 'user-service', 'product-service', 'order-service',
    'payment-service', 'web', 'face-processing-service', 'recommendation-service',
  ];
  return folders.map((folder) => `${folder}/.env`).filter((file) => !existsSync(join(rootDir, file)));
}

/** Finds the webhook to listen to, or pushes what is missing to `problems`. */
function findWebhook(env, problems) {
  if (sepay(['--version']).status !== 0) {
    problems.push('SePay CLI. Install it: npm install -g sepay-cli   then log in: sepay login (Windows: sepay.cmd login)');
    return null;
  }
  const result = sepay(['webhook', 'list', '--active', '1', '--per-page', '100', '--env', 'sandbox', '--json', '--no-input']);
  if (result.status === 4) {
    problems.push('SePay login: sepay login (Windows: sepay.cmd login)');
    return null;
  }
  if (result.status !== 0) {
    problems.push(`SePay CLI failed to read the webhooks: ${(result.stderr || result.stdout || '').trim()}`);
    return null;
  }
  const hooks = JSON.parse(result.stdout || '[]').filter(
    (hook) => hook.delivery_mode === 'listen' && hook.authen_type === 'HMAC_SHA256',
  );
  if (env.SEPAY_WEBHOOK_ID) {
    const chosen = hooks.find((hook) => hook.id === env.SEPAY_WEBHOOK_ID);
    if (!chosen) problems.push('SEPAY_WEBHOOK_ID in payment-service/.env matches no active webhook (type "Nhận qua SePay CLI", HMAC-SHA256) of the logged-in SePay account');
    return chosen ?? null;
  }
  if (hooks.length === 0) {
    problems.push('A webhook on my.sepay.vn (Test mode): create one of type "Nhận qua SePay CLI" with HMAC-SHA256');
    return null;
  }
  if (hooks.length > 1) {
    problems.push(`${hooks.length} webhooks match. Set SEPAY_WEBHOOK_ID in payment-service/.env to the one to use: ${hooks.map((hook) => `${hook.name} = ${hook.id}`).join('; ')}`);
    return null;
  }
  return hooks[0];
}

const missing = missingEnvFiles();
if (missing.length > 0) {
  fail([`${missing.join(', ')}. Create the .env files with infra/scripts/setup-env.sh`]);
}

const problems = [];
const dockerInfo = docker(['info', '--format', '{{.ServerVersion}}']);
if (dockerInfo.error) problems.push('Docker: not installed');
else if (dockerInfo.status !== 0) problems.push('Docker: not running. Start it and wait until it is ready');

const paymentEnv = readEnv(join(rootDir, 'payment-service', '.env'));
for (const [key, meaning] of Object.entries(REQUIRED)) {
  if (!paymentEnv[key]) problems.push(`${key} in payment-service/.env: ${meaning}`);
}
const webhook = findWebhook(paymentEnv, problems);
if (problems.length > 0) fail(problems);
// The id comes from SePay's API: check it before it reaches a shell.
if (!/^[\w-]+$/.test(webhook.id)) throw new Error('Invalid webhook id.');

console.log(`Configuration is complete. Webhook: ${webhook.name}`);
if (checkOnly) process.exit(0);

// Same precedence as Docker Compose: the shell wins over infra/.env.
const infraEnv = { ...readEnv(join(infraDir, '.env')), ...process.env };
const gatewayPort = Number(infraEnv.API_GATEWAY_PORT || 8080);
const webPort = Number(infraEnv.WEB_PORT || 3000);

console.log('Starting the shop (the first build takes a few minutes)...');
const up = docker(['compose', 'up', '-d', '--build', '--wait', '--wait-timeout', '600'], { stdio: 'inherit' });
if (up.status !== 0) {
  console.error('\nThe shop did not start. See the error above.');
  process.exit(1);
}

const products = await fetch(`http://localhost:${gatewayPort}/api/products?limit=1`);
if (products.ok && (await products.json()).data.length === 0) {
  console.log('The shop has no products yet. Loading the seed data...');
  docker(['compose', 'exec', '-T', 'product-service', 'node', 'dist/seed.js'], { stdio: 'inherit' });
}

console.log(`
Shop: http://localhost:${webPort}
Listening to SePay. Keep this window open while you test payments. Ctrl+C stops listening (the shop keeps running).
`);
const listen = sepay(
  ['webhook', 'listen', '--env', 'sandbox', '--webhook', webhook.id,
    '--forward', `localhost:${gatewayPort}/api/payments/sepay/webhook`],
  { stdio: 'inherit' },
);
process.exit(listen.status ?? 0);
