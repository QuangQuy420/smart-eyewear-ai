import { AsyncLocalStorage } from 'node:async_hooks';
import { Language } from './i18n/language';

export interface RequestContext {
  language: Language;
}

/** Per-request context, entered by `LanguageMiddleware`. */
export const requestContext = new AsyncLocalStorage<RequestContext>();

/** The current request's language, or `en` outside an HTTP request. */
export function getLanguage(): Language {
  return requestContext.getStore()?.language ?? 'en';
}
