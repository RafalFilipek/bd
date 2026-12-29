# Tutoriale wdrożeniowe `bd` — jak używać silnika w swoim projekcie

Jeśli [`docs/examples/`](../examples/README.md) pokazuje *jak działają pojedyncze klocki `bd`*, to ten katalog odpowiada na praktyczne pytanie:

> **„Chcę podłączyć `bd` w swoim własnym projekcie (CMS, PIM, logistyka, system zgód) — od czego zacząć i jak to spiąć od zera do produkcji?”**

---

## Dwa sposoby używania `bd` w projekcie

```mermaid
flowchart LR
    subgraph App["1. Tryb wbudowany (Twoja binarka Blood)"]
        DOM["Twoja domena\n(SchemaRegistry + BatchProfile\n+ ApprovalRules)"]
        CORE["Silnik bd\n(Storage.Kv + BdApi)"]
        DOM --> CORE
    end

    subgraph Infra["2. Tryb uslugi Headless za bramka"]
        FE["Frontend / SSR / BFF\n(Next.js, Node, Go, Python)"]
        GW["API Gateway / OIDC\n(Caddy / Envoy / Kong)\nTLS + JWT -> X-Actor-*"]
        FE --> GW --> CORE
    end
```

1. **Definiujesz swoją domenę jako kod (Schema-as-Code):** w osobnym pliku/pakiecie deklarujesz kolekcje (`SchemaRegistry`), słownik kolumn i serii przedziałów (`BatchDictionary` + `RangeSeriesSpec`), walidatory (`ContentValidator`) i reguły akceptacji (`ApprovalRule`), a następnie wstrzykujesz je do `BdApi(cfg)` (`ApiConfig`) nad `Storage.Kv("./data")`. Rdzeń `bd` pozostaje w 100% nietknięty.
2. **Rozmawiasz z `bd` po HTTP (lub bezpośrednio w procesie):** Twój frontend, BFF, panel redaktorski, CRM lub pipeline CI/CD korzysta z prostego API HTTP (`/v1/entities`, `/v1/rendered`, `/v1/mget`, `/v1/batch/plan`, `/v1/batch/apply`, `/v1/ledger`, `/v1/audit`), stojącego za firmową bramką OIDC/TLS.

---

## Lista tutoriali

| # | Tutorial | Czego się nauczysz | Czas |
| :---: | :--- | :--- | :---: |
| **01** | [Własny katalog PIM / Logistyka od zera](01-own-domain-pim-and-batch.md) | Zdefiniowanie własnej domeny (`SchemaRegistry`, `RangeSeriesSpec`, `BatchRegistry`), uruchomienie serwera `BdApi(ApiConfig)`, plan/apply TSV i skryptu przez `curl` | ~15 min |
| **02** | [Podpięcie frontendu CMS, CDN i podglądu w przyszłości](02-cms-frontend-cache-and-preview.md) | Wybór między `/v1/entities`, `/v1/mget` i `/v1/rendered`, konfiguracja CDN `Cache-Tag`, budowa podglądu `as_of` + `pins` + `FieldOrigin` w panelu UI | ~15 min |
| **03** | [System zgód RODO + BOK za bramką OIDC (`ApiConfig.strict`)](03-consent-system-oidc-and-audit.md) | Integracja z firmowym IdP/CIAM, stripowanie nagłówków na bramce, `AppendOnly` ledger + `content_rev_ref`, delegacja `on_behalf_of` i zapytania DSAR `/v1/audit` | ~15 min |
| **04** | [Migracje między środowiskami (`DEV → STAGE → PROD`), `ReleaseChain` i Ops](04-migrations-releases-and-ops.md) | GitOps na plikach TSV/skryptów (`plan` w CI, idempotentny `apply` na CD), harmonogramy wydań z `PreviewToken`, backup `Storage.Kv` i checklista bezpieczeństwa | ~15 min |
| **05** | [Kompletny CMS od zera (Komponenty, Akceptacja cen, Proste UI i Frontend)](05-build-a-cms-with-ui.md) | Strony z unikalnym `path`, 3 komponenty (banner/karuzela/oferta z ceną), akceptacja Admina tylko przy zmianie ceny, publikacja teraz/w przyszłości, `site:global` SEO/`robots.txt` + klikalne UI [`examples/cms-ui/index.html`](../../examples/cms-ui/index.html) | ~20 min |

---

## Zanim zaczniesz

- Wymagania: [Blood `0.0.26`](https://blood-lang.org) oraz Clang 16+.
- Szybki test lokalnego serwera z przykładowym zestawem danych:
  ```bash
  blood run -- serve 8080 ./cms_data --seed-demo
  curl http://127.0.0.1:8080/health
  ```
- Jeśli najpierw chcesz szybko zobaczyć możliwości samego jądra bez pisania kodu, zacznij od [`docs/examples/README.md`](../examples/README.md) (`blood run -- examples`).
