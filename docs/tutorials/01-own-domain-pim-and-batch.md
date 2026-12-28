# Tutorial 01: Własny katalog PIM / Logistyka od zera (Schema-as-Code + `BatchRegistry` + `curl`)

W tym tutorialu zbudujesz na `bd` **własny, niezależny system zarządzania strefami wysyłki kurierskiej** (`shipping_zones`) — bez dotykania ani jednej linii rdzenia `bd`. Zobaczysz:
1. Jak opisać swoją domenę w kodzie (`SchemaRegistry` + `BatchDictionary` + `RangeSeriesSpec` + `ContentValidator` + `ApprovalRule`).
2. Jak wstrzyknąć swój profil do warstwy HTTP przez `CmsApiWith(HttpApiConfig)` i zapisać stan na dysku w `Storage.Kv`.
3. Jak zasilić i aktualizować dane przez `curl` (tabela TSV z Excela, skrypt power-usera, `plan` → `apply` z `X-Idempotency-Key` i `X-Expected-Plan-Hash`).

---

## Krok 1: Zaprojektuj kolekcję i jej reguły (Schema-as-Code)

Załóżmy, że Twoja firma logistyczna zarządza **strefami wysyłki (`zone:`)**. Każda strefa ma:
- nazwę (`label`),
- maksymalną wagę paczki (`max_kg`, `Int` od `1` do `50000`),
- flagę przesyłki ekspresowej (`express`, `Bool`),
- **widełki stawek zależne od dystansu w km** (`0-50 km`, `51-200 km`, `201+ km`) — w `bd` to generyczna seria przedziałów **`RangeSeriesSpec`**, zapisana pod kluczami `rate:<od>-<do>.cost` (`Int`) i `rate:<od>-<do>.currency` (domyślnie `"PLN"`),
- pozycję sortowania (`order`).

Dodatkowo chcesz, żeby **każdy spadek stawki bazowej albo duża zmiana** albo błędny typ zostały zatrzymane zanim cokolwiek trafi na produkcję.

---

## Krok 2: Zdefiniuj `BatchProfile` w swoim pliku aplikacji

Stwórz w swoim projekcie (np. `my_logistics_profile.blood`) funkcję budującą [`BatchProfile`](../../batch_model.blood#L538-L545):

```blood
namespace cms_poc

pub fn my_shipping_zones_profile() -> BatchProfile {
    // 1. Słownik redaktorski (etykiety z Excela + aliasy do skryptów + RangeSeriesSpec)
    let d = BatchDictionary.new("zone:")
    d.id_column_label = "Kod strefy"
    d.list_label = "Strefy"
    d.add_column("Nazwa", "label", BatchColumnKind.Text)
    d.add_column("Limit kg", "max_kg", BatchColumnKind.Int)
    d.add_column("Ekspres", "express", BatchColumnKind.Bool)
    d.add_column("Stawki", "rates", BatchColumnKind.RangeSeries)
    d.add_column("Pozycja", "order", BatchColumnKind.OrderPos)

    // Generyczna seria przedziałów 0-based (od 0 km!)
    d.add_range_series(RangeSeriesSpec {
        field: "rates",
        subtable_label: "Strefy › Stawki",
        subtable_short_label: "Stawki",
        key_prefix: "rate:",
        value_sub_field: "cost",
        meta_sub_field: "currency",
        value_kind: BatchColumnKind.Int,
        from_col_label: "Od km",
        to_col_label: "Do km",
        value_col_label: "Stawka",
        meta_col_label: "Waluta",
        default_meta: "PLN",
    })

    // 2. SchemaRegistry (twarde typy pól + wildcard dla widełek rate:*.cost)
    let reg = SchemaRegistry.new()
    reg.register(CollectionSchema {
        name: "shipping_zone",
        id_prefix: "zone:",
        mode: CollectionMode.Versioned,
        strict_fields: false,
        fields: [
            FieldSpec { pattern: "label", field_type: FieldType.Text { min_len: 1, max_len: 120 }, required: false, allow_tombstone: true },
            FieldSpec { pattern: "max_kg", field_type: FieldType.Int { min: 1, max: 50000 }, required: false, allow_tombstone: true },
            FieldSpec { pattern: "express", field_type: FieldType.Bool, required: false, allow_tombstone: true },
            FieldSpec { pattern: "rate:*.cost", field_type: FieldType.Int { min: 0, max: 100000 }, required: false, allow_tombstone: true },
        ],
    })

    // 3. Kompletny profil wstrzykiwany do HTTP API
    BatchProfile {
        name: "shipping_zones",
        entity_type: "shipping_zone",
        dict: move d,
        schema: .Some(move reg),
        validators: [
            ContentValidator.IntRange { field: "max_kg", min: 1, max: 50000 },
        ],
        rules: [],
    }
}
```

> Ten dokładnie profil jest skompilowany i weryfikowany end-to-end w [`batch_tests.blood`](../../batch_tests.blood#L602-L742).

---

## Krok 3: Podepnij profil do serwera HTTP nad `Storage.Kv`

W punkcie startowym swojej usługi rejestrujesz jeden lub wiele profili w [`BatchRegistry`](../../batch_model.blood#L548-L578) i przekazujesz konfigurację do warstwy [`CmsApiWith`](../../api_http.blood#L1111):

```blood
pub fn serve_my_app(port: u16, db_dir: str) fails { KernelError, std.sys.IoError } {
    let registry = BatchRegistry.new()
    registry.register(my_shipping_zones_profile())
    // Możesz zarejestrować kolejne kolekcje w tym samym serwerze:
    // registry.register(my_warehouses_profile())
    // registry.register(my_products_profile())

    let cfg = HttpApiConfig {
        server_now: 1735420800,           // w produkcji: czas z zegara serwera
        identity_mode: IdentityMode.Strict, // Strict -> 401 bez nagłówków z bramki OIDC (w dev: IdentityMode.Dev)
        batch_registry: move registry,
    }

    provide { Storage.Kv(db_dir), CmsApiWith(cfg) } {
        http.serve(port)?
    }
}
```

**Dlaczego to ważne?**
- Gołe `CmsApi` bez wstrzykniętego rejestru zwraca `404` dla `/v1/batch/*` — nic nie działa „przypadkiem” na cudzej domenie.
- Możesz uruchomić wiele zupełnie różnych domen w jednej instancji `bd`, wybierając je w URL parametrem `?collection=<nazwa>`.

---

## Krok 4: Zasil system tabelą TSV (wzorzec `plan` → `apply`)

Twój zespół operacyjny wkleja w UI (albo zapisuje do pliku `taryfy.tsv`) tabelę z Excela — z główną tabelą `Strefy` i podtabelą `Strefy › Stawki`:

```tsv
Zmiana	LOG-42 Taryfy kurierskie

Strefy	dodaj lub zmień
Kod strefy	Nazwa	Limit kg	Ekspres	Stawki	Pozycja
eu-north	Europa Północna	30	tak	0-50: 15; 51-200: 29	początek
eu-south	Europa Południowa	25	nie		po:eu-north

Strefy › Stawki	zastąp
Kod strefy	Od km	Do km	Stawka
eu-south	0	100	22
eu-south	101	500	45
```

### 4a. Zawsze najpierw zrób `POST /v1/batch/plan` (dry-run bez zapisu)

```bash
curl -sS -X POST \
  "http://127.0.0.1:8080/v1/batch/plan?format=tsv&scope=PL&collection=shipping_zones" \
  -H "X-Role: Editor" \
  --data-binary @taryfy.tsv | jq .
```

Co dostajesz w odpowiedzi (`BatchPlanDto`):
- `"ok": true` (albo `422` + pełna lista wszystkich błędów komórek naraz z podpowiedziami Levenshteina po polsku!),
- `"entities": [...]` — dokładny diff **„było → będzie”** gotowy do wyświetlenia w tabeli podglądu w UI,
- `"plan_hash": "bp1:..."` — kryptograficzny odcisk palca tego planu (do bezpiecznego `apply`),
- `"required_roles"` — czy zmiana wymaga podpisu dodatkowej roli z `ApprovalRule`.

### 4b. Zatwierdź atomowo przez `POST /v1/batch/apply`

```bash
PLAN_HASH="bp1:..."   # wartość z kroku 4a

curl -sS -X POST \
  "http://127.0.0.1:8080/v1/batch/apply?format=tsv&scope=PL&collection=shipping_zones" \
  -H "X-Role: Editor" \
  -H "X-Idempotency-Key: LOG-42" \
  -H "X-Expected-Plan-Hash: ${PLAN_HASH}" \
  --data-binary @taryfy.tsv | jq .
```

Co gwarantuje to jedno wywołanie:
1. **Atomowość:** wszystkie strefy, rewizje, inwalidacja cache, rekord idempotentności, kopia źródłowego TSV i `AuditEvent` zapisują się w **jednym `Storage.commit_batch`**.
2. **Idempotentność (odporna na restart):** jeśli sieć przerwie i wyślesz ten sam request z `X-Idempotency-Key: LOG-42` drugi raz → dostaniesz `200 OK` z `"replayed": true` i zero duplikatów. Jeśli użyjesz tego samego klucza z **inną treścią** → dostaniesz `409 Conflict`.
3. **Ochrona przed wyścigiem (`X-Expected-Plan-Hash` + CAS):** jeśli ktoś w międzyczasie edytował `zone:eu-north` w bazie, `apply` odrzuci zapis kodem `409`, żebyś przypadkiem nie nadpisał cudzej zmiany.

---

## Krok 5: Szybka korekta skryptem power-usera (`?format=script`)

Następnego dnia paliwo drożeje i operator chce podnieść pierwszą stawkę `eu-north` (`0-50 km`) o `3 PLN` bez otwierania Excela:

```bash
curl -sS -X POST \
  "http://127.0.0.1:8080/v1/batch/apply?format=script&scope=PL&collection=shipping_zones" \
  -H "X-Role: Editor" \
  -H "X-Idempotency-Key: LOG-43" \
  --data-binary $'Zmiana: LOG-43 Korekta paliwowa\neu-north\n  rate:0-50.cost = rate:0-50.cost + 3\n'
```

Silnik:
- rozpoznaje, że `rate:0-50.cost` należy do `RangeSeriesSpec` typu `Int`,
- wylicza `15 + 3 = 18` jako `Val.Int(18)`,
- weryfikuje, czy przedziały nie nachodzą na siebie (gdyby ktoś spróbował dodać `40-100`, dostałby **`422 Unprocessable Entity`** z komunikatem `przedziały 0-50 oraz 40-100 nachodzą na siebie`).

---

## Krok 6: Odczyt z Twojej aplikacji / BFF

```bash
# Pojedyncza encja (z metadanymi FieldOrigin i Cache-Tag)
curl -sS "http://127.0.0.1:8080/v1/entities/zone:eu-north?scope=PL" | jq .

# Wiele stref naraz (DataLoader batching, deduplikacja + lista missing)
curl -sS -X POST "http://127.0.0.1:8080/v1/mget" \
  -H "Content-Type: application/json" \
  -d '{"ids":["zone:eu-north","zone:eu-south"],"scope":["PL"]}' | jq .
```

---

## Najczęstsze błędy na starcie

| Kod HTTP | Przyczyna | Jak naprawić |
| :---: | :--- | :--- |
| `404` na `/v1/batch/*` | Uruchomiłeś gołe `CmsApi` bez `BatchRegistry` lub podałeś złą nazwę `?collection=` | Użyj `CmsApiWith(cfg)` i zarejestruj profil o nazwie z `?collection=` |
| `400` na `/v1/batch/apply` | Brak nagłówka `X-Idempotency-Key` | Zawsze generuj deterministyczny klucz zmiany (np. numer ticketu / UUID z UI) |
| `409` na `/v1/batch/apply` | Wymagana rola z `ApprovalRule`, wyścig CAS albo inny plik pod tym samym kluczem idempotentności | Zrób ponownie `plan`, użyj nowego klucza idempotentności lub wyślij jako `Reviewer` |
| `422` na `/v1/batch/plan` | Błąd składni, typów, literówka kolumny lub nakładające się przedziały | Odczytaj tablicę `problems[]` w JSON — zawiera wiersz, kolumnę i podpowiedź PL |

---

[← Spis tutoriali](README.md) | [Następny: Tutorial 02. Frontend CMS, CDN i podgląd w przyszłości →](02-cms-frontend-cache-and-preview.md)
