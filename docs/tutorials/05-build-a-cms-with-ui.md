# Tutorial 05: Kompletny CMS od zera (Strony, Komponenty, Akceptacja cen, Przyszłe publikacje, Proste UI i Frontend)

W tym tutorialu zbudujesz na `bd` **kompletny, działający system CMS** spełniający pełną listę realnych wymagań:

1. **Użytkownicy:** `Editor` (redaktor) i `Admin` (administrator/akceptujący).
2. **Strony (`page:*`):** każda ma `title`, **unikalny `path`** (np. `/`, `/oferty/swiatlowod`) i `description`.
3. **Lista komponentów na stronie:** dowolna kolejność komponentów trzech typów: **Banner**, **Karuzela** oraz **Oferta z ceną**.
4. **Reguła akceptacji cen:** `Editor` może zmieniać i publikować wszystko (tytuły, opisy, banery, karuzele), **ale jeśli doda albo zmieni dowolną cenę (`comp:*.price`)**, publikacja musi uzyskać **akceptację `Admin`**.
5. **Publikacja od razu albo w przyszłości:** natychmiast na Live (`POST /v1/batch/apply`) albo zaplanowana na konkretną datę (`ReleaseChain` + `GET /v1/chains/{id}/armed?as_of=...`).
6. **Ustawienia globalne serwisu (`site:global`):** globalne SEO (`site_name`, `seo_title_suffix`, `default_og_image`) oraz plik **`robots.txt`**.
7. **Super proste UI w przeglądarce:** gotowy, 1-plikowy panel bez frameworków ([`examples/cms-ui/index.html`](../../examples/cms-ui/index.html)).
8. **Renderowanie stron w aplikacji frontowej:** odczyt po unikalnym `path` w 1 strzale + `/robots.txt` + render komponentów.

> **Kod tego tutorialu jest w 100% skompilowany i zweryfikowany testem automatycznym** w [`cms_tutorial_tests.blood`](../../cms_tutorial_tests.blood) (`blood test`).

---

## Architektura w skrócie

```mermaid
flowchart LR
    UI["Super proste UI\n(examples/cms-ui/index.html)\nEdytor / Admin"]
    FE["Aplikacja frontowa\n(Next.js / SSR / Express)\nGET /:path + /robots.txt"]
    GW["Bramka OIDC / BFF\nWstrzykuje X-Role + X-Actor-*"]
    BD["Serwer bd (Storage.Kv + BdApi)\n- page:* (strony + comp:*)\n- route:* (unikalny path -> @ref page)\n- site:global (SEO + robots.txt)\n- ApprovalRule: comp:*.price -> admin\n- ReleaseChain (przyszle publikacje)"]

    UI --> GW --> BD
    FE --> BD
```

---

## Krok 1: Model danych (Strony, Komponenty, Unikalny `path`, Globalne SEO)

W `bd` nie używasz kruchych tablic JSON (`components[2].price`) — każdy komponent ma własny stabilny klucz biznesowy (`comp:<id>.*`), a kolejność trzyma pole `components_order`:

| Encja | Tryb | Pola |
| :--- | :--- | :--- |
| **`page:fiber`** | `Versioned` | `title`, `path`, `description`, `components_order = "hero,slides,offer_pro"`, `comp:hero.type = "banner"`, `comp:hero.title`, `comp:hero.cta`, `comp:slides.type = "carousel"`, `comp:slides.items`, `comp:offer_pro.type = "offer"`, `comp:offer_pro.name`, **`comp:offer_pro.price = 99.99` (`Money`)** |
| **`route:oferty~swiatlowod`** | `Versioned` | `path = "/oferty/swiatlowod"`, **`page = @ref(page:fiber)`** — gwarancja unikalności `path` przez CAS + błyskawiczny lookup po URL! |
| **`site:global`** | `Versioned` | `site_name`, `seo_title_suffix`, `default_og_image`, `robots_txt` |

**Dlaczego taki model jest genialny?**
- Jedna reguła wildcard **`comp:*.price`** wyłapuje zmianę LUB dodanie ceny w **dowolnym** komponencie ofertowym na stronie — niezależnie od tego, czy na stronie jest 1 oferta, czy 20, i w jakiej kolejności stoją.
- Zmiana tekstu banera (`comp:hero.title`) i jednoczesna zmiana ceny (`comp:offer_pro.price`) dotyczą innych pól, więc `merge3` scala je bez konfliktów.
- `site:global` jest w trybie `Versioned`, więc każda edycja `robots.txt` ma pełną historię rewizji i audyt!

---

## Krok 2: Reguła „Edytor zmienia wszystko, ale cena wymaga akceptacji Admina”

Definiujesz jedną deklaratywną regułę [`ApprovalRule`](../../rules.blood) dla kolekcji `page`:

```blood
pub fn cms_price_approval_rules() -> Vec<ApprovalRule> {
    [
        ApprovalRule {
            id: "cms_price_change_requires_admin",
            version: 1,
            actions: ["publish"],
            selector: RuleSelector {
                types: ["page"],
                elements: [],
                tags: [],
                paths: ["comp:*.price"],
            },
            condition: .Some(RuleCondition.Changed { path: "comp:*.price" }),
            role: "admin",
        },
    ]
}
```

Jak to działa pod spodem w `rules.blood`:
- `RuleCondition.Changed { path: "comp:*.price" }` dopasowuje **każde pole** pasujące do globu `comp:*.price`, które zostało **dodane** (`None → Some(99.99)`), **zmienione** (`99.99 → 89.99`) lub **usunięte** (`99.99 → None`).
- Jeśli Edytor zmieni `title`, `description`, `comp:hero.title` albo `comp:slides.items`, delta **nie zawiera** żadnego `comp:*.price` → reguła nie odpala → **Edytor publikuje od razu (`200 OK`)!**
- Jeśli Edytor zmieni `comp:offer_pro.price` ALBO doda nową ofertę `comp:offer_vip.price` → `POST /v1/batch/plan` zwraca `required_roles: ["admin"]`, a `POST /v1/batch/apply` z `X-Role: Editor` jest **blokowane kodem `409 Conflict`**! Ten sam zapis z `X-Role: Admin` przechodzi **`200 OK`**.

---

## Krok 3: Konfiguracja silnie typowanego schematu (`BlockGroupSchema`), `BatchProfile` i `BdApi(ApiConfig)`

Zamiast luźnych pól tekstowych `comp:*`, definiujesz w [`SchemaRegistry`](../../schema.blood) **dyskryminowaną unię bloków (`BlockGroupSchema`)** — dokładnie jak `blocks` w PayloadCMS, ale zapisaną pod kluczami `comp:<id>.*` (dzięki czemu nadal działają rzadkie warstwy i18n, bezkonfliktowy `merge3` i wildcard `ApprovalRule` `comp:*.price`!). Dodatkowo `d.register_schema_fields(page_col)` automatycznie wyprowadza kolumny Batch z tego samego schematu:

```blood
pub fn cms_pages_schema() -> CollectionSchema {
    CollectionSchema {
        name: "page",
        id_prefix: "page:",
        mode: CollectionMode.Versioned,
        strict_fields: true,
        audit: AuditPolicy.Default,
        fields: [
            FieldSpec { pattern: "title", field_type: FieldType.Text { min_len: 1, max_len: 160 }, required: true, allow_tombstone: false },
            FieldSpec { pattern: "path", field_type: FieldType.Text { min_len: 1, max_len: 200 }, required: true, allow_tombstone: false },
            FieldSpec { pattern: "description", field_type: FieldType.Text { min_len: 0, max_len: 500 }, required: false, allow_tombstone: true },
            FieldSpec { pattern: "components_order", field_type: FieldType.Text { min_len: 0, max_len: 500 }, required: false, allow_tombstone: true },
        ],
        groups: [],
        keyed_maps: [],
        block_groups: [
            BlockGroupSchema {
                name: "layout",
                key_prefix: "comp:",
                order_field: "components_order",
                allowed_blocks: [
                    BlockSchema {
                        block_type: "banner",
                        strict_fields: true,
                        fields: [
                            FieldSpec { pattern: "title", field_type: FieldType.Text { min_len: 1, max_len: 160 }, required: true, allow_tombstone: false },
                            FieldSpec { pattern: "cta", field_type: FieldType.Text { min_len: 0, max_len: 80 }, required: false, allow_tombstone: true },
                        ],
                    },
                    BlockSchema {
                        block_type: "carousel",
                        strict_fields: true,
                        fields: [
                            FieldSpec { pattern: "items", field_type: FieldType.StringList { delimiter: "|", min_items: 1, max_items: 20 }, required: true, allow_tombstone: false },
                        ],
                    },
                    BlockSchema {
                        block_type: "offer",
                        strict_fields: true,
                        fields: [
                            FieldSpec { pattern: "name", field_type: FieldType.Text { min_len: 1, max_len: 120 }, required: true, allow_tombstone: false },
                            FieldSpec { pattern: "price", field_type: FieldType.Money { allow_negative: false }, required: true, allow_tombstone: false },
                        ],
                    },
                ],
            },
        ],
    }
}

pub fn cms_pages_profile() -> BatchProfile {
    let page_col = cms_pages_schema()
    let d = BatchDictionary.new("page:")
    d.id_column_label = "ID strony"
    d.list_label = "Strony"
    // Automatycznie rejestruje pola płaskie i pola bloków (w tym `comp:*.price` jako Money!) ze schematu:
    d.register_schema_fields(page_col)

    let reg = SchemaRegistry.new()
    reg.register(move page_col)

    BatchProfile {
        name: "pages",
        entity_type: "page",
        dict: move d,
        schema: .Some(move reg),
        validators: [
            ContentValidator.RequiredField { field: "title" },
            ContentValidator.RequiredField { field: "path" },
        ],
        rules: cms_price_approval_rules(),
    }
}
```

**Co gwarantuje silnik przy każdym zapisie (`422 SchemaViolation`):**
- Nieznany typ bloku (`comp:x1.type: kosmita`) → **`422`**.
- Literówka w polu bloku (`comp:hero.titele`) → **`422`**.
- Obce pole w złym typie bloku (np. `comp:hero.price` w `banner`) → **`422`**.
- Brak wymaganego pola (`offer` bez `price` albo pusta karuzela `items`) → **`422`**.
- Wiszące lub zduplikowane ID w `components_order` → **`422`**.

Podpinając ten sam `SchemaRegistry` globalnie do `cfg.schema = .Some(reg)` w [`BdApi`](../../api_http.blood), natychmiast dostajesz też endpoint **`GET /v1/schema?format=json|ts|zod`** dla frontendu!

Pełny kod obu profili (`cms_tut_pages_profile`, `cms_tut_settings_profile`), testów negatywnych `422` oraz atomowej rezerwacji unikalnej ścieżki (`reserve_unique_route`) znajdziesz w [`cms_tutorial_tests.blood`](../../cms_tutorial_tests.blood).

### Jak wymusić unikalny `path` (zero wyścigów)?

Przy tworzeniu strony rezerwujesz encję `route:<slug>` (gdzie `/` to `route:_root`, a `/oferty/swiatlowod` to `route:oferty~swiatlowod`) operacją **`publish_live_cas(..., expected: .None, ...)`**:

```blood
priv fn reserve_unique_route(path: str, page_id: str, scope_key: str, actor: str, now: u64) needs { Storage } fails { KernelError } {
    let rid = route_entity_id(path) // np. "route:oferty~swiatlowod"
    let m: Map<str, Val> = Map.new()
    m.insert("path", Val.Text(path.clone()))
    m.insert("page", Val.Ref(page_id.clone()))
    let rev = commit_rev(rid, scope_key, .None, move m, actor, now, "reserve unique route")?
    publish_live_cas(rid, scope_key, .None, rev, Role.Editor)? // CasConflict jeśli ścieżka już zajęta!
}
```

---

## Krok 4: Publikacja od razu vs w przyszłości (`ReleaseChain`)

### Wariant A — Publikacja od razu (`POST /v1/batch/apply`)

Edytor zmienia tytuł i baner (bez ceny) → **`200 OK` od ręki**:

```bash
curl -X POST "http://127.0.0.1:8080/v1/batch/apply?format=script&scope=PL&collection=pages" \
  -H "X-Role: Editor" \
  -H "X-Actor-Idp: corp-oidc" -H "X-Actor-Sub: ed-1" \
  -H "X-Idempotency-Key: cms-banner-1" \
  --data-binary $'Zmiana: Nowy baner\nfiber\n  title: Internet Swiatlowodowy 2027\n  comp:hero.title: Swiatlowod 1 Gb/s — Nowa Edycja\n'
```

Edytor próbuje zmienić cenę (`comp:offer_pro.price: 89,99`) → **`409 Conflict`**, bo reguła `cms_price_change_requires_admin` wymaga `Admin`. Admin wysyła (lub akceptuje w UI) tę samą zmianę z `X-Role: Admin` → **`200 OK`**!

### Wariant B — Publikacja w przyszłości (`ReleaseChain`)

Jeśli zmiana ma wejść w przyszłości (np. baner wiosenny o `t = 2000`, a obniżka ceny na `69.99` o `t = 3000`):
1. Dodajesz oba wydania do `ReleaseChain` dla `page:fiber` (z tą samą tablicą `cms_price_approval_rules()`!).
2. Wydanie banerowe (`rel-spring-banner`, `effective_at = 2000`) **nie wymaga podpisu Admina** — uzbraja się automatycznie.
3. Wydanie cenowe (`rel-may-price`, `effective_at = 3000`) **wymaga podpisu Admina z `PreviewToken`**:
   ```blood
   let prev = ch.preview("rel-may-price")?   // prev.missing[0].role == "admin"
   let _ = ch.approve(1520, ApprovalRequest {
       release_id: "rel-may-price",
       actor: "adm-1",
       role: "admin",
       token: prev.token,
   })?
   save_chain(ch, "PL")?
   ```
4. Zarówno redaktor w podglądzie, jak i aplikacja frontowa odczytują uzbrojony stan na dowolną chwilę `as_of`:
   ```bash
   curl "http://127.0.0.1:8080/v1/chains/page:fiber/armed?scope=PL&as_of=3500" \
     -H "X-Role: Editor"
   ```

---

## Krok 5: Ustawienia globalne serwisu (SEO + `robots.txt`)

Ustawienia globalne zapisujesz pod encją `site:global` przez tę samą bramkę (`?collection=settings`):

```bash
curl -X POST "http://127.0.0.1:8080/v1/batch/apply?format=script&scope=PL&collection=settings" \
  -H "X-Role: Admin" \
  -H "X-Actor-Idp: corp-oidc" -H "X-Actor-Sub: adm-1" \
  -H "X-Idempotency-Key: cms-settings-1" \
  --data-binary $'Zmiana: Global SEO & robots.txt\n+global\n  site_name: FiberNet\n  seo_title_suffix:  | FiberNet PL\n  default_og_image: https://cdn.example/og.png\n  robots_txt: User-agent: *\\nDisallow: /admin\n'
```

---

## Krok 6: Super proste UI w przeglądarce (`examples/cms-ui/index.html`)

W repozytorium gotowy jest **jeden lekki plik HTML + Vanilla JS (zero Node/npm/builda!)**:
- Plik: [`examples/cms-ui/index.html`](../../examples/cms-ui/index.html)

Co w nim znajdziesz (4 zakładki):
1. **Strony & Komponenty:** lista stron, formularz `title` / unikalny `path` / `description`, dodawanie i przestawianie komponentów **Banner**, **Karuzela**, **Oferta z ceną**, podgląd wygenerowanego skryptu `bd` oraz wybór **„Opublikuj od razu” vs „W przyszłości”**.
2. **Kolejka akceptacji:** gdy `Edytor` doda lub zmieni cenę, zmiana trafia do kolejki z czytelnym diffem `99.99 → 89.99 PLN`; po przełączeniu roli na **`Admin`** możesz ją zatwierdzić lub odrzucić.
3. **Ustawienia globalne:** formularz dla `site_name`, `seo_title_suffix`, `default_og_image` i `robots.txt`.
4. **Podgląd Aplikacji Frontowej:** pasek adresu (`/`, `/oferty/swiatlowod`, `/robots.txt`) oraz selektor czasu **`as_of`**, dzięki któremu od razu widzisz jak strona wygląda dziś i jak będzie wyglądała po dacie zaplanowanej publikacji.

Otwórz plik [`examples/cms-ui/index.html`](../../examples/cms-ui/index.html) w przeglądarce w **Trybie Demo** (działa od razu bez serwera) lub przełącz na **Tryb Live API**, wskazując swój lokalny serwer `bd` (za proxy/BFF dodającym CORS i nagłówki OIDC).

---

## Krok 7: Wygenerowane typy TypeScript + Zod i renderowanie w aplikacji frontowej

Dzięki `cfg.schema = .Some(reg)` w `BdApi`, jednym poleceniem (np. w `npm run gen:types` lub w CI) pobierasz **gotowe typy TypeScript (`PageLayoutBlock`) i walidatory Zod (`PageLayoutBlockSchema`)** prosto ze schematu w Bloodzie:

```bash
curl -sS "http://127.0.0.1:8080/v1/schema?format=ts"  > src/bd-types.ts
curl -sS "http://127.0.0.1:8080/v1/schema?format=zod" > src/bd-schemas.ts
curl -sS "http://127.0.0.1:8080/v1/schema"            > src/bd-schema.json # pod OpenAPI 3.1 / dynamiczny generator formularzy
```

Twoja aplikacja frontowa potrzebuje tylko dwóch tras — **`/robots.txt`** oraz **dynamicznej trasy `/:path*`** — i zero ręcznie przepisywanych typów:

```ts
// frontend/server.ts (np. Express / Next.js Route Handler / Astro SSR)
import type { PageLayoutBlock } from "./bd-types";
import { PageLayoutBlockSchema } from "./bd-schemas";

const BD = process.env.BD_INTERNAL_URL || "http://127.0.0.1:8080";

function toRouteEntityId(urlPath: string): string {
  const clean = urlPath.replace(/^\/+|\/+$/g, "");
  return clean === "" ? "route:_root" : `route:${clean.replace(/\//g, "~")}`;
}

// 1. Dynamiczny /robots.txt prosto z site:global
export async function getRobotsTxt(): Promise<string> {
  const res = await fetch(`${BD}/v1/entities/site:global?scope=PL`);
  const dto = await res.json();
  const field = dto.fields.find((f: any) => f.field === "robots_txt");
  return field?.value?.text ?? "User-agent: *\nAllow: /";
}

// 2. Renderowanie dowolnej strony po jej unikalnym `path` (1 strzał JSON Byte Skeleton!)
export async function loadPageForFrontend(urlPath: string) {
  const routeId = toRouteEntityId(urlPath);

  // Równolegle: (a) wyrenderowana trasa ze wklejoną stroną `page:*` + (b) globalne SEO `site:global`
  const [routeRes, siteRes] = await Promise.all([
    fetch(`${BD}/v1/rendered/${encodeURIComponent(routeId)}?scope=PL`),
    fetch(`${BD}/v1/entities/site:global?scope=PL`),
  ]);

  if (routeRes.status === 404) return null; // -> zwróć 404 w aplikacji frontowej!

  const rendered = await routeRes.json();
  const pageFields = rendered.fields.page.fields; // gotowe pola strony wklejone przez skeleton.blood!

  const siteDto = await siteRes.json();
  const site: Record<string, string> = {};
  for (const f of siteDto.fields) site[f.field] = f.value.text ?? "";

  // Odtwórz uporządkowaną listę komponentów z `components_order` i `comp:<id>.*`
  const order = (pageFields.components_order || "").split(",").filter(Boolean);
  const components = order.map((cid: string) => {
    const prefix = `comp:${cid}.`;
    const props: Record<string, string> = { id: cid };
    for (const [k, v] of Object.entries(pageFields)) {
      if (k.startsWith(prefix)) props[k.slice(prefix.length)] = String(v);
    }
    return props; // { id, type: "banner"|"carousel"|"offer", title/items/name/price... }
  });

  return {
    seo: {
      title: `${pageFields.title}${site.seo_title_suffix || ""}`,
      description: pageFields.description || "",
      ogImage: site.default_og_image || "",
    },
    components,
    cacheTags: routeRes.headers.get("Cache-Tag"), // gotowe pod CDN!
  };
}
```

A w komponencie React / Next.js / HTML renderujesz listę po `comp.type`:

```tsx
export function PageView({ data }: { data: Awaited<ReturnType<typeof loadPageForFrontend>> }) {
  if (!data) return <h1>404 — Nie znaleziono strony</h1>;
  return (
    <main>
      {data.components.map((c) => {
        if (c.type === "banner") {
          return (
            <section key={c.id} className="banner">
              <h1>{c.title}</h1>
              <p>{c.subtitle}</p>
              <a href="#">{c.cta}</a>
            </section>
          );
        }
        if (c.type === "carousel") {
          return (
            <section key={c.id} className="carousel">
              {(c.items || "").split("|").map((slide, i) => <div key={i}>{slide}</div>)}
            </section>
          );
        }
        if (c.type === "offer") {
          return (
            <article key={c.id} className="offer">
              <h2>{c.name}</h2>
              <strong>{c.price} PLN</strong>
            </article>
          );
        }
        return null;
      })}
    </main>
  );
}
```

---

## Jak zweryfikować cały scenariusz z tego tutorialu?

```bash
# Uruchom test end-to-end weryfikujący wszystkie 9 wymagań tego tutorialu:
blood test 'cms_poc.Tutorial 05 CMS end-to-end: Editor/Admin, components, price-only approval, future ReleaseChain, unique path, global SEO/robots.txt, frontend render'
```

---

[← Poprzedni: Tutorial 04. Migracje między środowiskami i Ops](04-migrations-releases-and-ops.md) | [Spis tutoriali](README.md) | [Kod UI (`examples/cms-ui/index.html`)](../../examples/cms-ui/index.html)
