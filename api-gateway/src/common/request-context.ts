import { AsyncLocalStorage } from 'node:async_hooks';
import { Language } from './i18n/language';

export const REQUEST_ID_HEADER = 'X-Request-Id';

export interface RequestContext {
  requestId: string;
  language: Language;
}

/** Per-request context, entered by `RequestIdMiddleware`. */
export const requestContext = new AsyncLocalStorage<RequestContext>();

/** The current request's id, or `undefined` outside an HTTP request. */
export function getRequestId(): string | undefined {
  return requestContext.getStore()?.requestId;
}

/** The current request's language, or `en` outside an HTTP request. */
export function getLanguage(): Language {
  return requestContext.getStore()?.language ?? 'en';
}
