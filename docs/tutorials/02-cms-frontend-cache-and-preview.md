# Tutorial 02: Podpięcie frontendu CMS (Next.js / SSR / BFF), CDN `Cache-Tag` i podgląd w przyszłości

W tym tutorialu podłączysz swój **frontend (Next.js, Astro, React, aplikację mobilną) oraz CDN** do `bd`, wykorzystując jego największe zalety:
1. Wybór właściwego endpointu odczytu (`/v1/entities` vs `/v1/mget` vs `/v1/rendered`).
2. Automatyczne unieważnianie CDN po `Cache-Tag` i przycinanie `max-age` pod przyszłe promocje.
3. Budowę panelu podglądu **„zobacz stronę za 2 tygodnie w wersji z draftu”** bez ryzyka wycieku cen do zwykłych użytkowników.
4. Wykorzystanie `FieldOrigin` i `Val.Tombstone` w edytorze treści.

---

## Krok 1: Który endpoint odczytu wybrać?

`bd` celowo nie ma nieograniczonego `?depth=5`. Zamiast tego daje **3 wyspecjalizowane endpointy**:

| Endpoint | Kiedy używać | Jak działa pod spodem | Cache |
| :--- | :--- | :--- | :--- |
| **`GET /v1/rendered/{id}?scope=...`** | **SSR, landing page, gotowy komponent strony** (np. tabela ofertowa) | Zero-parse **JSON Byte Skeletons** (`~473 ns` z cache `Storage` — 138× szybciej niż składanie od zera!), gotowy zagnieżdżony JSON w jednym strzale | `public` + `Cache-Tag` (dla Live) |
| **`GET /v1/entities/{id}?scope=...&include=...`** | **SPA, aplikacje z lokalnym store (Redux/TanStack Query), edytor CMS** | Zwraca znormalizowane `{ data, refs }` (zero duplikatów referencji!) oraz `FieldOrigin` każdego pola | `public` + `Cache-Tag` + `X-Materialized-Cache: HIT/MISS` |
| **`POST /v1/mget`** | **BFF / DataLoader / koszyk / lista kart** (gdy masz listę ID i chcesz pobrać je 1 strzałem) | Deduplikuje ID, zwraca `entities[]` + `missing[]` w jednym wywołaniu | zawsze `private, no-store` |

---

## Krok 2: Podstawowe wywołanie z BFF / Next.js (Live z CDN)

### Wariant A — Gotowy zagnieżdżony JSON (`GET /v1/rendered/{id}`)

```bash
curl -i "http://127.0.0.1:8080/v1/rendered/offer:table?scope=global,PL,PL/pl-PL"
```

Odpowiedź HTTP:
```http
HTTP/1.1 200 OK
Content-Type: application/json; charset=utf-8
Cache-Control: public, max-age=60, stale-while-revalidate=300
Cache-Tag: entity:offer:table,entity:prod:fiber
X-Materialized-Cache: HIT
```

```json
{
  "entity_id": "offer:table",
  "fields": {
    "headline": "Oferta Swiatlowodowa 2027",
    "row:pro.cta": "Zamow teraz",
    "row:pro.product": {
      "entity_id": "prod:fiber",
      "fields": {
        "name": "Swiatlowod 1 Gb/s",
        "price": "99.99"
      }
    }
  }
}
```

### Jak podpiąć CDN (Cloudflare / Fastly / Varnish)?

1. Przepuść nagłówki `Cache-Control` i `Cache-Tag` z `bd` na brzeg CDN.
2. Gdy ktoś zmieni produkt `prod:fiber` (np. przez `POST /v1/batch/apply` lub hotfix), Twój webhook / worker wysyła do CDN jedno żądanie: **`PURGE Cache-Tag: entity:prod:fiber`**.
3. Ponieważ `offer:table` (i każda inna strona używająca tego produktu!) ma w nagłówku `Cache-Tag` wpis `entity:prod:fiber`, CDN wyczyści **dokładnie te strony**, które z niego korzystają — bez czyszczenia całego serwisu!
4. **Bonus czasowy:** jeśli `prod:fiber` ma zaplanowaną promocję za 35 sekund, `bd` **sam przytnie `max-age=35`** w `Cache-Control`, więc stara cena nie „zostanie w cache” po północy.

---

## Krok 3: Wzorzec DataLoader w TypeScript / BFF (`POST /v1/mget`)

Jeśli Twój frontend przechowuje tylko ID referencji (np. z wyszukiwarki albo koszyka) i chce dociągnąć detale jedną paczką bez waterfalla:

```ts
// bff/bdClient.ts
export async function mgetEntities(ids: string[], scopes: string[]) {
  const res = await fetch(`${process.env.BD_INTERNAL_URL}/v1/mget`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ids,          // duplikaty zostaną zdeduplikowane po stronie bd
      scope: scopes // np. ["global", "PL", "PL/pl-PL"]
    }),
  });
  if (!res.ok) throw new Error(`bd mget failed: ${res.status}`);
  return res.json(); // { entities: [...], missing: [...], cache_tags: [...], cacheable: true }
}
```

> **Ważne:** `POST /v1/mget` zawsze zwraca `Cache-Control: private, no-store` — nadaje się idealnie do BFF/mikroserwisów, a publiczne cache'owanie na CDN realizuj na `GET /v1/entities/{id}` lub `GET /v1/rendered/{id}`.

---

## Krok 4: Zbuduj w UI „Podgląd w przyszłości + Draft” (`as_of` + `pin`)

Redaktor w Twoim CMS klika: **„Pokaż tabelę `offer:table` na dzień 1 maja (`t=2500`) z moim draftem rewizji `#6`”**.

Twój serwer BFF (po sprawdzeniu sesji pracownika!) wywołuje `bd`:

```bash
curl -i \
  "http://127.0.0.1:8080/v1/entities/offer:table?scope=global,PL,PL/pl-PL&include=row:pro.product&as_of=2500&pin=offer:table:6" \
  -H "X-Role: Editor"
```

Co dzieje się automatycznie po stronie `bd`:
1. **Bezpieczeństwo zegara:** jeśli zwykły użytkownik z przeglądarki spróbuje dopisać `?now=2500` albo `?as_of=2500` bez `X-Role: Editor` (wstrzykiwanego wyłącznie przez zaufany BFF/Gateway!), to:
   - `?now=...` jest **całkowicie ignorowane** (liczy się tylko autorytatywny `server_now` serwera `bd`),
   - `?as_of=...` lub `?pin=...` dla `Role.Viewer` zwraca **`403 Forbidden`**.
2. **Propagacja czasu w głąb grafu:** `as_of=2500` działa jednocześnie na `offer:table` **i** na dołączonym `prod:fiber` (redaktor widzi przyszłą cenę `79.99` w tym samym widoku!).
3. **Zero zatrucia cache:** odpowiedź ma zawsze **`Cache-Control: private, no-store`** i pomija cache `LiveSnapshot`.

---

## Krok 5: Wykorzystaj `FieldOrigin` w przyszłym UI redaktorskim

Każde pole w `GET /v1/entities/{id}` zwraca strukturę `origin`:

```json
{
  "field": "row:pro.price",
  "value": { "kind": "money", "money": "199.99" },
  "origin": { "scope_key": "PL", "source_label": "live", "rev_id": 2 }
}
```

Jak to wykorzystać w panelu edycji, żeby system był **czytelny dla redaktorów** (bez ręcznego Stagingu):
- Jeśli `origin.scope_key !== activeScope` (np. edytujesz `PL/pl-PL`, a pole przyszło z `global`) → pokaż pole jako **wyszarzone z etykietą „Dziedziczone z `global`”**.
- Jeśli `origin.scope_key === activeScope` → pokaż badge **„Nadpisane lokalnie”** + przycisk **„Przywróć / Ukryj”** (wysłanie `Val.Tombstone` albo `(wyczyść)` w TSV).
- Jeśli `origin.source_label` zaczyna się od `pin:` → podświetl zmienione komórki kolorem draftu.

---

[← Poprzedni: Tutorial 01. Własny katalog i Batch](01-own-domain-pim-and-batch.md) | [Spis tutoriali](README.md) | [Następny: Tutorial 03. System zgód RODO, BOK i OIDC →](03-consent-system-oidc-and-audit.md)
