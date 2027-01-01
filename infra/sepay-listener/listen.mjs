// Forwards SePay Test mode webhooks to the gateway from inside Docker, so a plain
// `docker compose up` is enough to test a SePay payment (same listener that
// infra/scripts/start-sepay.mjs starts on the host).
// It never exits: while something is missing (SePay turned off, not logged in, no webhook) it
// says what once and checks again later, so the stack still starts on a machine without SePay.
// Log in once, the login is kept in the `sepay-config` volume:
//   docker compose exec sepay-listener sepay login --insecure-storage
import { spawnSync } from 'node:child_process';

// This container shares the gateway's network (compose `network_mode`), so the gateway is
// localhost: the CLI only re-sends a failed forward to a loopback handler.
const FORWARD = 'localhost:8080/api/payments/sepay/webhook';
const RETRY_MS = 30_000;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let lastMessage = '';
/** Prints a message once, not on every retry. */
function say(message) {
  if (message !== lastMessage) console.log(message);
  lastMessage = message;
}

function sepay(args, options = {}) {
  return spawnSync('sepay', args, { encoding: 'utf8', ...options });
}

/** Returns the webhook to listen to, or the reason there is none yet. */
function findWebhook() {
  if (!process.env.SEPAY_WEBHOOK_SECRET) {
    return { problem: 'SePay is off (SEPAY_WEBHOOK_SECRET in payment-service/.env is empty). Not listening.' };
  }
  const result = sepay(['webhook', 'list', '--active', '1', '--per-page', '100', '--env', 'sandbox', '--json', '--no-input']);
  if (result.status === 4) {
    return { problem: 'Not logged in to SePay. Run in infra/: docker compose exec sepay-listener sepay login --insecure-storage' };
  }
  if (result.status !== 0) {
    return { problem: `SePay CLI failed to read the webhooks: ${(result.stderr || result.stdout || '').trim()}` };
  }
  const hooks = JSON.parse(result.stdout || '[]').filter(
    (hook) => hook.delivery_mode === 'listen' && hook.authen_type === 'HMAC_SHA256',
  );
  const wantedId = process.env.SEPAY_WEBHOOK_ID;
  if (wantedId) {
    const chosen = hooks.find((hook) => hook.id === wantedId);
    if (chosen) return { webhook: chosen };
    return { problem: 'SEPAY_WEBHOOK_ID in payment-service/.env matches no active webhook (type "Nhận qua SePay CLI", HMAC-SHA256) of the logged-in SePay account.' };
  }
  if (hooks.length === 0) {
    return { problem: 'No webhook on my.sepay.vn (Test mode): create one of type "Nhận qua SePay CLI" with HMAC-SHA256.' };
  }
  if (hooks.length > 1) {
    return { problem: `${hooks.length} webhooks match. Set SEPAY_WEBHOOK_ID in payment-service/.env to the one to use, then recreate the container: ${hooks.map((hook) => `${hook.name} = ${hook.id}`).join('; ')}` };
  }
  return { webhook: hooks[0] };
}

for (;;) {
  const { webhook, problem } = findWebhook();
  if (problem) {
    say(problem);
  } else {
    say(`Listening to SePay. Webhook: ${webhook.name}`);
    const listen = sepay(
      ['webhook', 'listen', '--env', 'sandbox', '--webhook', webhook.id, '--forward', FORWARD],
      { stdio: 'inherit' },
    );
    say(`SePay CLI stopped listening (exit code ${listen.status}). Trying again soon.`);
  }
  await sleep(RETRY_MS);
}
