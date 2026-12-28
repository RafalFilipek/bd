# Tutorial 03: System zgód RODO + BOK za bramką OIDC (`ApiConfig.strict`, `AppendOnly`, `on_behalf_of`)

W tym tutorialu zbudujesz **audytowalny system zarządzania zgodami** zintegrowany z firmowym Identity (IdP pracowników + CIAM klientów), obsługujący zarówno samoobsługę klienta na WWW, jak i odznaczenie zgody przez konsultanta BOK po telefonie — **bez dodawania ani jednej linii logiki domenowej zgód do rdzenia `bd`**.

---

## Krok 1: Architektura produkcyjna (bramka OIDC + prywatny `bd`)

`bd` świadomie **nie trzyma haseł, kont użytkowników ani nie wystawia własnego TLS**. Stawiasz go na prywatnym interfejsie (`127.0.0.1` / prywatna sieć) za swoją bramką (Envoy, Caddy, Kong, NGINX, ALB):

```mermaid
flowchart LR
    WEB["Portal Klienta WWW\n(JWT z CIAM)"]
    CRM["Panel Konsultanta BOK\n(JWT z Corp OIDC)"]
    GW["API Gateway / BFF\n1. Weryfikuje JWT + mTLS\n2. STRIPPUJE X-Actor-* / X-On-Behalf-* / X-Role od klienta!\n3. Wstrzykuje zweryfikowane naglowki"]
    BD["bd (127.0.0.1:8080)\nIdentityMode.Strict\nStorage.Kv + AuditLog hash-chain"]

    WEB --> GW
    CRM --> GW
    GW --> BD
```

> **Złota zasada bezpieczeństwa:** Bramka **MUSI usunąć** wszystkie przychodzące z zewnątrz nagłówki `X-Role`, `X-Actor-*`, `X-On-Behalf-*`, `X-Auth-Context` przed dopisaniem ich ze zweryfikowanego tokena JWT. Sam `bd` uruchamiasz wyłącznie w trybie **`IdentityMode.Strict`** (`BdApi(ApiConfig.strict(server_now))`).

### Jakie nagłówki wstrzykuje bramka?

| Nagłówek | Wymagany w `Strict`? | Przykład (klient WWW) | Przykład (konsultant BOK w imieniu klienta) |
| :--- | :---: | :--- | :--- |
| `X-Role` | Tak | `Editor` *(dla zapisu zgody)* | `Editor` *(lub `Admin`/`Reviewer` do odczytu audytu)* |
| `X-Actor-Idp` | **Tak (`401` bez)** | `ciam` | `corp-oidc` |
| `X-Actor-Sub` | **Tak (`401` bez)** | `cust-7781` *(niemutowalne ID!)* | `emp-402` *(niemutowalne ID pracownika!)* |
| `X-Actor-Display` | Zalecany | `Klient #7781` | `Marek Nowak (BOK)` |
| `X-Actor-Kind` | Zalecany | `customer` | `human` *(albo `service` dla integracji)* |
| `X-On-Behalf-Idp` | Tylko przy delegacji | *(brak)* | `ciam` *(wymagane z `X-On-Behalf-Sub`, inaczej `400`!)* |
| `X-On-Behalf-Sub` | Tylko przy delegacji | *(brak)* | `cust-7781` |
| `X-On-Behalf-Display` | Przy delegacji | *(brak)* | `Klient #7781` |
| `X-On-Behalf-Kind` | Przy delegacji | *(brak)* | `customer` |
| `X-Auth-Context` | Zalecany | `ciam:oidc:sms-mfa` | `corp-oidc:mfa+voice-otp` |
| `X-Channel` | Zalecany | `self-service-web` | `call-center` |
| `X-Ticket-Ref` | Opcjonalny | *(brak)* | `call-rec:20261229-99182` *(ID nagrania / sprawy)* |
| `X-Correlation-Id` | Zalecany | `trace-a1b2c3` | `trace-d4e5f6` |
| `X-Reason` | Zalecany | `Akceptacja w formularzu` | `Wycofanie zgody po rozmowie telefonicznej` |

---

## Krok 2: Uruchom `bd` w trybie `IdentityMode.Strict`

```blood
let cfg = ApiConfig.strict(current_unix_ts()) // brak X-Actor-Idp/Sub -> 401 + wpis outcome="denied" w audycie!
cfg.batch_registry = my_registry

provide { Storage.Kv("./consent_data"), BdApi(cfg) } {
    http.serve(8080)?
}
```

Jeśli ktoś wyśle zapis bez zweryfikowanych nagłówków tożsamości, `bd`:
1. odrzuci żądanie kodem **`401 Unauthorized`**,
2. zapisze zdarzenie **`outcome: "denied"`** w łańcuchu audytowym.

---

## Krok 3: Wersjonuj treść klauzuli prawnej (`Versioned`)

Każda zgoda musi wskazywać na **dokładną, niemutowalną treść regulaminu**, na którą klient się zgodził. Publikujesz klauzulę jako zwykłą encję `Versioned` (np. `legal:marketing-sms` → otrzymujesz `rev_id = 1`). Gdy dział prawny wyda nową wersję regulaminu, powstanie `rev_id = 2`, a stara rewizja `#1` pozostanie w bazie na zawsze.

---

## Krok 4: Dzień 1 — Klient wyraża zgodę na WWW (`POST /v1/ledger/{id}`)

Twój BFF po weryfikacji tokena CIAM klienta wysyła niemutowalny wpis do kolekcji `AppendOnly` (`consent:cust-7781`):

```bash
curl -sS -X POST "http://127.0.0.1:8080/v1/ledger/consent:cust-7781" \
  -H "Content-Type: application/json" \
  -H "X-Role: Editor" \
  -H "X-Actor-Idp: ciam" \
  -H "X-Actor-Sub: cust-7781" \
  -H "X-Actor-Display: Klient #7781" \
  -H "X-Actor-Kind: customer" \
  -H "X-Auth-Context: ciam:oidc:sms-mfa" \
  -H "X-Channel: self-service-web" \
  -H "X-Correlation-Id: trace-day1-001" \
  -H "X-Reason: Akceptacja w formularzu" \
  -d '{
    "content_rev_ref": 1,
    "payload": [
      { "field": "marketing_sms", "value": { "kind": "bool", "bool": true } }
    ]
  }'
```

Odpowiedź (`201 Created`):
- Zapisuje wpis w dzienniku `consent:cust-7781` **oraz** zapieczętowany `AuditEvent` w **jednym atomowym `Storage.append_ledger_audited`** (jeden `WriteBatch` w `Storage.Kv`).

---

## Krok 5: Dzień 2 — Konsultant BOK odznacza zgodę w imieniu klienta

Klient dzwoni na infolinię. Panel BOK (po uwierzytelnieniu pracownika `corp-oidc:emp-402` i weryfikacji głosowej klienta) wysyła **nowy wpis dopisywany do tego samego dziennika** — nigdy nie nadpisuje wpisu z Dnia 1:

```bash
curl -sS -X POST "http://127.0.0.1:8080/v1/ledger/consent:cust-7781" \
  -H "Content-Type: application/json" \
  -H "X-Role: Editor" \
  -H "X-Actor-Idp: corp-oidc" \
  -H "X-Actor-Sub: emp-402" \
  -H "X-Actor-Display: Marek Nowak (BOK)" \
  -H "X-Actor-Kind: human" \
  -H "X-On-Behalf-Idp: ciam" \
  -H "X-On-Behalf-Sub: cust-7781" \
  -H "X-On-Behalf-Display: Klient #7781" \
  -H "X-On-Behalf-Kind: customer" \
  -H "X-Auth-Context: corp-oidc:mfa+voice-otp" \
  -H "X-Channel: call-center" \
  -H "X-Ticket-Ref: call-rec:20261229-99182" \
  -H "X-Correlation-Id: trace-day2-991" \
  -H "X-Reason: Wycofanie telefoniczne" \
  -d '{
    "content_rev_ref": 1,
    "payload": [
      { "field": "marketing_sms", "value": { "kind": "bool", "bool": false } }
    ]
  }'
```

---

## Krok 6: Zapytania dla Security, DPO i DSAR (`GET /v1/audit`)

Dostęp mają wyłącznie role **`Reviewer` i `Admin`** (`Editor`/`Viewer` dostają `403`, a próba dostępu trafia do audytu).

### 6a. Pełna historia klienta (własne działania + działania BOK w jego imieniu) + weryfikacja łańcucha hashy

```bash
curl -sS "http://127.0.0.1:8080/v1/audit?principal_sub=cust-7781&verify=true" \
  -H "X-Role: Admin" | jq .
```

Parametr `principal_sub` dopasowuje **zarówno `actor.subject`, jak i `on_behalf_of.subject`**, a `verify=true` przelicza cały łańcuch `prev_hash -> event_hash` (`chain_valid: true`).

### 6b. Kontrola działań konkretnego pracownika BOK / redaktora CMS

```bash
curl -sS "http://127.0.0.1:8080/v1/audit?actor_sub=emp-402" \
  -H "X-Role: Reviewer" | jq .
```

### 6c. Pobranie dokładnego pliku TSV/skryptu z operacji Batch

Każdy `POST /v1/batch/apply` archiwizuje dokładną treść wejściowego pliku TSV/skryptu pod `payload_ref = "batch:<idempotency_key>"`:

```bash
curl -sS "http://127.0.0.1:8080/v1/audit/payload/batch:LOG-42" \
  -H "X-Role: Admin"
```

---

## Audyt w kolekcjach `MutableFast` i przypadek mieszany (częste stany + opisy per język/kanał)

Kolekcje `Versioned` i `AppendOnly` są audytowane **zawsze**. Dla kolekcji `MutableFast` politykę audytu deklarujesz bezpośrednio w swojej definicji [`CollectionSchema`](../../schema.blood#L53-L61) przez pole `audit: AuditPolicy`:

- **`AuditPolicy.Default`** — bez audytu (idealne dla czystych liczników / stanów magazynowych aktualizowanych 1000×/s).
- **`AuditPolicy.AllWrites`** — audytuje każdy zapis w kolekcji (np. krytyczne ceny live z ERP).
- **`AuditPolicy.OnlyFields(["desc:*", "channel:*"])`** — audytuje zapis **wyłącznie wtedy, gdy faktycznie zmieniła się wartość** któregoś z pasujących pól (delta względem poprzedniego dokumentu).

### Co zrobić, jeśli masz jednocześnie częste stany z ERP oraz opisy per język lub kanał?

Masz dwa czyste wzorce — wybierz zależnie od wymagań:

1. **Wzorzec A (zalecany dla CMS / PIM z tłumaczeniami, draftami i akceptacjami): rozdziel po tempie zmian + `@ref`**
   - `prod:*` (`CollectionMode.Versioned`) trzyma opisy, warstwy `global → PL → PL/pl-PL`, akceptacje, drafty, podgląd `as_of` i jest **w 100% audytowany**.
   - `stock:*` (`CollectionMode.MutableFast`, `audit: AuditPolicy.Default`) trzyma stany z ERP w `O(1)` — nie tworzy rewizji, nie robi konfliktów `CAS` redaktorom i nie zaśmieca audytu.
   - Na odczycie łączysz je jednym zapytaniem (`GET /v1/entities/prod:1?include=stock`, `GET /v1/rendered/prod:1` lub `POST /v1/mget`).

2. **Wzorzec B (płaski feed PIM/ERP w jednej kolekcji `MutableFast`, bez warstw i workflow): `AuditPolicy.OnlyFields(...)`**
   ```blood
   schema_registry.register(CollectionSchema {
       name: "erp_catalog",             // Twoja dowolna nazwa kolekcji
       id_prefix: "item:",
       mode: CollectionMode.MutableFast,
       strict_fields: true,
       audit: AuditPolicy.OnlyFields(["desc:*", "channel:*"]),
       fields: [
           FieldSpec { pattern: "qty", field_type: FieldType.Int { min: 0, max: 100000 }, required: true, allow_tombstone: false },
           FieldSpec { pattern: "desc:*", field_type: FieldType.Text { min_len: 1, max_len: 500 }, required: false, allow_tombstone: false },
           FieldSpec { pattern: "channel:*", field_type: FieldType.Text { min_len: 1, max_len: 500 }, required: false, allow_tombstone: false },
       ],
   })
   ```
   Gdy ERP nadpisuje co minutę `{ qty: 97, desc:pl-PL: "Router 5G" }` (ten sam opis!), silnik widzi brak zmiany w `desc:*` i **nie generuje żadnego wpisu audytu**. Gdy redaktor zmieni `desc:pl-PL` lub `channel:b2b`, silnik natychmiast zapisuje `AuditEvent` z listą zmienionych pól (`changed=desc:pl-PL`).

---

[← Poprzedni: Tutorial 02. Frontend CMS i podgląd](02-cms-frontend-cache-and-preview.md) | [Spis tutoriali](README.md) | [Następny: Tutorial 04. Migracje między środowiskami i Ops →](04-migrations-releases-and-ops.md)
