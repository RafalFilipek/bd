# Jak zbudować konkretną rzecz

Każda część odpowiada na jedno pytanie i można czytać je osobno. Zakładam, że znasz [`START.md`](START.md). Zmienna `$H` to adres serwera, na przykład `http://127.0.0.1:8080`.

- [Wybierz tryb kolekcji](#wybierz-tryb-kolekcji)
- [Podziel system na kolekcje](#podziel-system-na-kolekcje)
- [Rynki i języki](#rynki-i-języki)
- [Lista z filtrem i sortowaniem](#lista-z-filtrem-i-sortowaniem)
- [Własna reguła](#własna-reguła)
- [Zgoda na zmianę](#zgoda-na-zmianę)
- [Wiele zmian od–do](#wiele-zmian-oddo)
- [Uprawnienia i logowanie](#uprawnienia-i-logowanie)
- [Import i masowe zmiany](#import-i-masowe-zmiany)
- [Dwie osoby edytują to samo](#dwie-osoby-edytują-to-samo)
- [Powiadamianie innych systemów](#powiadamianie-innych-systemów)

## Wybierz tryb kolekcji

| Pytanie o dane | Tryb | Adres |
| :--- | :--- | :--- |
| Ważna jest historia, planowanie albo zgody? | `Versioned` | `/v1/entities/{id}` |
| Liczy się tylko bieżąca wartość, a zmienia się często? | `MutableFast` | `/v1/fast/{id}` |
| Wpisu nie wolno zmienić ani usunąć? | `AppendOnly` | `/v1/ledger/{id}` |

Gdy nie wiesz, wybierz `Versioned`.

## Podziel system na kolekcje

To propozycje na start, a nie wymagania. Silnik nie zna żadnej z tych nazw.

| System | `Versioned` | `MutableFast` | `AppendOnly` |
| :--- | :--- | :--- | :--- |
| CMS | strony, banery, menu | | |
| PIM | produkty, kategorie, cenniki | stany magazynowe | |
| Rejestr zgód | treść klauzuli | | udzielone i cofnięte zgody |
| CRM | firmy, osoby, szanse sprzedaży | | rozmowy i kontakty |

Kilka systemów może działać na jednym serwerze. Produkt z PIM wskażesz wtedy na stronie w CMS zwykłym odnośnikiem.

**Rejestr zgód** w praktyce: każda decyzja klienta to nowy wpis, a `content_rev_ref` wskazuje rewizję klauzuli, którą klient widział. Numer rewizji (`rev_id`) wraca w odpowiedzi na zapis klauzuli.

```bash
curl -X POST "$H/v1/ledger/consent:klient-7" -H 'X-Roles: editor' \
  -d '{"content_rev_ref":1,"data":{"granted":true,"channel":"web"}}'

curl -H 'X-Roles: editor' "$H/v1/ledger/consent:klient-7?latest=true"
```

## Rynki i języki

Treść wspólną zapisz w `global`, a na rynku tylko to, co jest inne.

```bash
curl -X PATCH "$H/v1/entities/product:runner?scope=PL&scope_chain=global,PL" \
  -H 'X-Roles: editor' -d '{"name":"Runner Polska"}'

curl "$H/v1/entities/product:runner?scope=global,PL"
```

- `scope` w zapisie to miejsce zapisu. W odczycie to lista warstw od ogólnej do szczegółowej.
- `scope_chain` w zapisie mówi, po czym rynek dziedziczy. Bez niego pierwszy zapis na rynku musiałby zawierać wszystkie wymagane pola.
- `?meta=origins` w odczycie pokazuje, z której warstwy pochodzi każde pole.

## Lista z filtrem i sortowaniem

Filtrować i sortować można tylko po polach, które mają w schemacie `indexed: true` albo `unique: true`.

```bash
curl -g "$H/v1/collections/product/entities?filter[status]=active&sort=price:asc&limit=20"
```

Opcja `-g` jest potrzebna tylko w `curl`, żeby przyjął nawiasy kwadratowe. Następną stronę pobierzesz z parametrem `cursor` z odpowiedzi.

## Własna reguła

Schemat sprawdza pojedyncze pola. Regułę, która porównuje pola ze sobą, dodaj do konfiguracji serwera. Tu cena promocyjna nie może przekroczyć zwykłej:

```
api_cfg.add_validators("product", [
    ContentValidator.Rule(ContentRule {
        id: "promo_at_most_price",
        field: "promo_price",
        must: Condition.Compare { left: "promo_price", op: CompareOp.AtMost, right: Operand.Field("price") },
        message: "Cena promocyjna {promo_price} jest wyższa niż zwykła {price}",
    }),
])
```

Reguła działa też w przyszłości: nie zapiszesz dziś czegoś, co złamie ją po starcie zaplanowanej zmiany. Szczegóły: [`CONCEPTS.md`, sekcja 6](CONCEPTS.md#6-spójność-w-całym-planie).

## Zgoda na zmianę

Reguła mówi, zmiana którego pola wymaga czyjego podpisu. Tu każda zmiana ceny wymaga roli `cfo`:

```
api_cfg.add_rules("product", [
    ApprovalRule {
        id: "price_needs_cfo",
        version: 1,
        actions: ["publish"],
        selector: RuleSelector { types: ["product"], elements: [], tags: [], paths: ["price"] },
        condition: .Some(RuleCondition.Changed { path: "price" }),
        role: "cfo",
    },
])
```

1. Redaktor nie zmieni już ceny od razu: `PATCH` da `409 insufficient_approvals`. Planuje więc zmianę przez `POST /v1/entities/{id}/releases`.
2. Osoba z rolą `cfo` widzi ją w `GET /v1/approvals/inbox`, razem ze zmianami i polem `token`.
3. Zgoda to `POST /v1/entities/{id}/releases/{rid}/approve` z `{"role":"cfo","token":"..."}`.

Token pilnuje, żeby podpis dotyczył dokładnie tego, co ktoś widział. Gdy treść się zmieni, trzeba pobrać go jeszcze raz. Redaktor znajdzie to samo w `GET /v1/entities/{id}/releases/{rid}/preview`, ale sama rola `cfo` tego adresu nie otworzy.

## Wiele zmian od–do

Kampania to grupa wydań: wspólny początek, wspólny koniec i dowolnie wiele encji.

```bash
curl -X POST "$H/v1/release-groups" -H 'X-Roles: editor' \
  -d "{\"release_group_id\":\"lato\",\"name\":\"Lato\",\"effective_at\":$START,\"effective_until\":$KONIEC,\"policy\":\"atomic\"}"

curl -X POST "$H/v1/entities/product:runner/releases" -H 'X-Roles: editor' \
  -d '{"release_group_id":"lato","release_id":"lato_runner","patch":{"name":"Runner na lato"}}'

curl -H 'X-Roles: editor' "$H/v1/entities/product:runner?release_group=lato"
```

Ostatnie zapytanie pokazuje produkt tak, jak będzie wyglądał w kampanii. Po końcu wracają poprzednie wartości. Polityka `atomic` znaczy, że zmiany wchodzą tylko wszystkie razem. Cały przebieg uruchomisz przez `blood run -- example 12`.

## Uprawnienia i logowanie

bd nie ma kont ani haseł. Przed serwerem stoi bramka, która loguje ludzi i wpisuje, kim są:

| Nagłówek | Znaczenie |
| :--- | :--- |
| `X-Actor-Idp`, `X-Actor-Sub` | skąd i kto |
| `X-Roles` | role po przecinku |
| `X-On-Behalf-Idp`, `X-On-Behalf-Sub` | w czyim imieniu, gdy na przykład konsultant działa za klienta |

**Bramka musi usuwać te nagłówki z żądań z zewnątrz.** Inaczej każdy może podać się za administratora. Na produkcji uruchamiaj `serve` z `--strict`: zapis bez tożsamości dostanie wtedy `401`.

Role wbudowane:

| Rola | Co może |
| :--- | :--- |
| `viewer` (domyślna) | czytać treść na żywo |
| `editor` | także podgląd i zapis |
| `reviewer` | także odwoływanie wydań i odczyt audytu |
| `admin` | wszystko, także pilne poprawki (`/hotfix`) |

Gdy to za mało, dodaj `AccessPolicy`: reguły według roli, kolekcji, zakresu i pola. Od tej chwili wszystko, na co nie ma reguły, jest zabronione, także zwykły odczyt. Przykład: `blood run -- example 11`.

## Import i masowe zmiany

Program importu czyta arkusz i wysyła zapisy jednym żądaniem. Najpierw na sucho, żeby zobaczyć skutki i błędy:

```bash
curl -X POST "$H/v1/batch?dry_run=true" -H 'X-Roles: editor' -d '{"writes":[
  {"op":"put","entity_id":"category:kurtki","data":{"name":"Kurtki"}},
  {"op":"patch","entity_id":"product:runner","data":{"name":"Runner 2"}}
]}'
```

To samo żądanie bez `dry_run` zapisuje wszystko albo nic. Limit to 1000 zapisów w jednym zakresie. Dodaj nagłówek `X-Idempotency-Key`, a powtórzone żądanie niczego nie zapisze drugi raz.

## Dwie osoby edytują to samo

Odczyt zwraca nagłówek `ETag`, na przykład `"v:3"`. Odeślij go przy zapisie:

```bash
curl -X PATCH "$H/v1/entities/product:runner" -H 'X-Roles: editor' \
  -H 'If-Match: "v:3"' -d '{"name":"Runner 3"}'
```

Jeśli ktoś zapisał coś w międzyczasie, dostaniesz `409` i nic nie nadpiszesz.

## Powiadamianie innych systemów

Wyszukiwarka, CDN albo wysyłka maili co chwilę pyta, co nowego:

```bash
curl -H 'X-Roles: reviewer' "$H/v1/outbox?after_seq=0&limit=100"
```

Odpowiedź zawiera zdarzenia w kolejności zapisu i `next_after_seq`. Zapamiętaj tę liczbę i podaj ją następnym razem jako `after_seq`.

`GET /v1/upcoming` pokazuje, co się zmieni w najbliższych 30 dniach, a `GET /v1/problems?collection=product`, co w danej kolekcji jest albo będzie niespójne.
