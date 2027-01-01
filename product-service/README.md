# product-service

**Product Service.** Products, categories, frame attributes, and list/detail/search.

NestJS, TypeScript, TypeORM.

## Responsibilities
- `GET /products` (filter/paginate), `GET /products/:id`, `GET /categories`.
- Frame attributes (`frameShape`, size, color, material, price, images) — normalized so
  `recommendation-service` can reuse them.

- `description` is English and `descriptionVi` Vietnamese. Both are always returned, so product
  responses do not depend on the language and can be cached.

## Language
`Accept-Language` selects `en` (default) or `vi` for `message` and the texts in `error.details`.
`LanguageMiddleware` keeps it in an `AsyncLocalStorage` context; texts are in
`src/common/i18n/messages.ts`. Exceptions carry a message key (`localized('product.notFound', { id })`)
and the exception filter writes the text. Error codes, enums and logs are never translated. Rules:
[ADR 0007](../infra/docs/adr/0007-english-and-vietnamese.md).

## Structure (route → service → repository → db, with DI / SOLID)
```
src/
  routes/         # HTTP controllers, DTO validation
  services/       # catalog use-cases (listing, filtering, detail)
  repositories/   # product/category data access (interfaces + impl)
  db/             # entities/models, migrations/, connection/ORM setup
  config/         # DI container, env/config, bootstrap
  common/         # response envelope, error filter, request language, i18n catalog
test/             # supertest e2e tests (unit *.spec.ts colocated under src/)
```

## Data
- Postgres database `product_db` (`products`, `categories`). See [`.env.example`](.env.example).
- Seed data lives in `infra/seed`.
