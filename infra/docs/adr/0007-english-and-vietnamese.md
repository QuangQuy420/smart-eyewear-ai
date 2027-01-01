# ADR 0007 — English and Vietnamese

## Status

Accepted

## Context

The product was written for Vietnamese users only: UI text, API messages, notes stored on orders and
some code comments were all in Vietnamese. It now supports English and Vietnamese, with English as
the default, and the source code is in English.

## Decision

**Source.** Code, comments, logs, test names and docs are in English. Vietnamese appears only in
translation catalogs, in data columns meant for it (`*_vi`) and in tests of the Vietnamese output.

**Choosing the language.** One header, `Accept-Language`, carries `en` or `vi`.

- `web` keeps the choice in the `NEXT_LOCALE` cookie and sends it on every API call. URLs do not
  change with the language.
- `api-gateway` reduces the header to `vi` when its first language tag is `vi` or `vi-*`, and to
  `en` in every other case (missing, unknown, malformed). It uses the result for its own messages
  and sends it on every downstream HTTP call.
- Every other service applies the same rule to the header it receives, so it also works when it is
  called directly. Service-to-service calls that are not part of a user request send `en`.

**What is translated.** `message` and the texts inside `error.details`. Never `error.code`, enum
values, ids, field names or log lines. Clients must branch on `error.code`, not on `message`.

**Text stored in the database.** Order notes and saga logs are written by background jobs, where no
user language exists, and are read later by users of either language. They are stored as a key with
parameters and turned into text when they are read:

```
i18n:{"key":"saga.paymentFailed","params":{"reason":{"key":"reason.PAYMENT_BELOW_MINIMUM","params":{"minAmount":1000000}}}}
```

A parameter may itself be such a `{key, params}` object. Text without the `i18n:` prefix was typed by
a person, or is older, and is returned unchanged. An unknown key falls back to the stored text. The
columns stay the same.

**Reasons inside events.** An event that carries a human-readable `reason` also carries
`reasonCode` (`UPPER_SNAKE`) and `reasonParams` (object). `reason` is the English text, for logs and
for consumers that do not know the code.

**Catalog content.** The base text of a product is English. `descriptionVi` is an optional second
column, always returned next to `description`, and `web` picks one. Responses therefore do not depend
on the language, and the caches that hold them stay valid. Small fixed vocabularies (categories,
colors, materials, enums) are translated in `web`.

## Consequences

- One more field on two events; consumers that ignore it keep working.
- A new message needs both languages. Each catalog has a test that compares the keys.
- Product text typed in the admin area in only one language is shown in that language to everyone.
