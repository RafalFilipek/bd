# Jak zbudować konkretną rzecz

Każda część odpowiada na jedno pytanie i można czytać je osobno. Zakładam, że znasz [`START.md`](START.md). Zmienna `$H` to adres serwera, na przykład `http://127.0.0.1:8080`.

- [Schemat do przykładów](#schemat-do-przykładów)
- [Wybierz tryb kolekcji](#wybierz-tryb-kolekcji)
- [Podziel system na kolekcje](#podziel-system-na-kolekcje)
- [Rynki i języki](#rynki-i-języki)
- [Lista z filtrem i sortowaniem](#lista-z-filtrem-i-sortowaniem)
- [Własna reguła](#własna-reguła)
- [Zgoda na zmianę](#zgoda-na-zmianę)
- [Kampania](#kampania)
- [Uprawnienia i logowanie](#uprawnienia-i-logowanie)
- [Import i masowe zmiany](#import-i-masowe-zmiany)
- [Dwie osoby edytują to samo](#dwie-osoby-edytują-to-samo)
- [Powiadamianie innych systemów](#powiadamianie-innych-systemów)
- [Osobny projekt](#osobny-projekt)

## Schemat do przykładów

Polecenia w tym dokumencie działają na katalogu ze `START.md`, rozszerzonym o kilka rzeczy: `status` i `promo_price` w produkcie, indeks na cenie i kolekcję zgód. Żeby je uruchomić, zastąp treść `server/catalog.blood` i uruchom serwer ponownie. Dane zapisane w `START.md` zostają.

```
namespace bd_server

priv fn catalog_field(name: str, field_type: bd.FieldType, required: bool, indexed: bool) -> bd.FieldSpec {
    bd.FieldSpec {
        pattern: name.clone(),
        field_type: field_type.clone(),
        required,
        allow_tombstone: !required,
        indexed,
        unique: false,
        unique_per_scope: false,
    }
}

pub fn catalog_schema() -> bd.SchemaRegistry {
    let text = bd.FieldType.Text { min_len: 1, max_len: 120 }
    let money = bd.FieldType.Money { allow_negative: false }

    let category = bd.CollectionSchema.new("category", "category:", bd.CollectionMode.Versioned)
    category.fields.push(catalog_field("name", text, true, false))

    let product = bd.CollectionSchema.new("product", "product:", bd.CollectionMode.Versioned)
    product.fields.push(catalog_field("name", text, true, false))
    product.fields.push(catalog_field("price", money, true, true))
    product.fields.push(catalog_field("category", bd.FieldType.Ref { target_collection: "category" }, true, false))
    product.fields.push(catalog_field("status", text, false, true))
    product.fields.push(catalog_field("promo_price", money, false, false))

    let consent = bd.CollectionSchema.new("consent", "consent:", bd.CollectionMode.AppendOnly)
    consent.fields.push(catalog_field("granted", bd.FieldType.Bool, true, false))
    consent.fields.push(catalog_field("channel", text, true, false))

    let schema = bd.SchemaRegistry.new()
    schema.register(move category)
    schema.register(move product)
    schema.register(move consent)
    schema
}
```

Nowe pola nie są obowiązkowe, więc zapisany wcześniej produkt nadal jest poprawny. Ustaw mu status, bo przykład z filtrem go szuka:

```bash
curl -X PATCH "$H/v1/entities/product:runner" -H 'X-Roles: editor' -d '{"status":"active"}'
```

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
- `scope_chain` w zapisie mówi, skąd rynek bierze resztę pól: tu cenę i kategorię z `global`. Bez niego pierwszy zapis na rynku musiałby zawierać wszystkie wymagane pola.
- `?meta=origins` w odczycie pokazuje, z której warstwy pochodzi każde pole.

## Lista z filtrem i sortowaniem

Filtrować i sortować można tylko po polach, które mają w schemacie `indexed: true` albo `unique: true`. W tym przykładzie są to `status` i `price`.

```bash
curl -g "$H/v1/collections/product/entities?filter[status]=active&sort=price:asc&limit=20"
```

Opcja `-g` jest potrzebna tylko w `curl`, żeby przyjął nawiasy kwadratowe. Następną stronę pobierzesz z parametrem `cursor` z odpowiedzi.

`indexed` możesz dopisać także później, gdy dane już są. Serwer przy najbliższym starcie sam zbuduje indeks dla zapisanej treści ([szczegóły](CONCEPTS.md#2-schemat)).

## Własna reguła

Schemat sprawdza pojedyncze pola. Regułę, która porównuje pola ze sobą, dodaj w `server/main.blood`, w funkcji `configure`, pod linią ze schematem. Tu cena promocyjna nie może przekroczyć zwykłej.

```
cfg.add_validators("product", [
    bd.ContentValidator.Rule(bd.ContentRule {
        id: "promo_at_most_price",
        field: "promo_price",
        must: bd.Condition.Compare { left: "promo_price", op: bd.CompareOp.AtMost, right: bd.Operand.Field("price") },
        message: "Cena promocyjna {promo_price} jest wyższa niż zwykła {price}",
    }),
])
```

Serwer pilnuje tej reguły także dla zmian zaplanowanych na później. Przykład: jest poniedziałek, buty kosztują 299 zł, a na piątek ktoś zaplanował obniżkę do 199 zł.

| Co robisz w poniedziałek | Co się stanie |
| :--- | :--- |
| ustawiasz cenę promocyjną 179 zł | Zapis przechodzi. W piątek 179 zł nadal jest niższe niż 199 zł, więc obniżka wejdzie. |
| ustawiasz cenę promocyjną 249 zł | Zapis przechodzi, bo dziś 249 zł jest niższe niż 299 zł. W piątek promocja byłaby jednak droższa niż zwykła cena, więc serwer **wstrzymuje obniżkę**. Odpowiedź wymienia ją w nagłówku `X-Held-Releases`. |

**Co zrobić, żeby dziś było 249 zł, a w piątek wszystko weszło poprawnie?** Są dwa sposoby.

*Promocja ma obowiązywać tylko do piątku.* Dodaj ją jako nakładkę, czyli wartość widoczną od–do. Wystarczy jedno żądanie, a plan na piątek zostaje bez zmian. `$PIATEK` to ta sama chwila, w której wchodzi obniżka.

```bash
curl -X POST "$H/v1/entities/product:runner/overlays" -H 'X-Roles: editor' \
  -d "{\"overlay_id\":\"promo\",\"from_ts\":$(date +%s),\"to_ts\":$PIATEK,\"patch\":{\"promo_price\":\"249.00\"}}"
```

*Od piątku ma być nowa promocja, na przykład 179 zł.* Najpierw zmień cenę na dziś, a potem dopisz nową promocję do piątkowego planu (tu o nazwie `obnizka`). Drugie żądanie odblokuje plan i w piątek obie ceny wejdą razem.

```bash
curl -X PATCH "$H/v1/entities/product:runner" -H 'X-Roles: editor' \
  -d '{"promo_price":"249.00"}'

curl -X PATCH "$H/v1/entities/product:runner/releases/obnizka" -H 'X-Roles: editor' \
  -d '{"patch":{"promo_price":"179.00"}}'
```

Zachowaj tę kolejność. Gdy plan już zawiera promocję, a ktoś zmieni ją na dziś, plan czeka na decyzję, która wartość ma wejść. Podejmuje się ją przez `POST .../releases/{rid}/resolve-conflict`.

Z planu można też zrezygnować: `POST .../releases/{rid}/revoke`, z rolą `reviewer` albo `admin`. Jeśli poprawisz wstrzymany plan dopiero po terminie, trzeba podać mu nową datę.

W drugą stronę jest prościej. Gdy cena promocyjna 249 zł już jest, a ktoś dopiero planuje obniżkę do 199 zł, serwer od razu odmawia (`422`) i podaje powód. Można wtedy zaplanować obie ceny w jednej zmianie: zwykłą 199 zł i promocyjną 179 zł.

## Zgoda na zmianę

Możesz ustalić, że zmianę wybranego pola musi ktoś zatwierdzić. Tu każdą zmianę ceny zatwierdza osoba z rolą `cfo`. Kod dodaj w `server/main.blood`, w funkcji `configure`, pod linią ze schematem:

```
cfg.add_rules("product", [
    bd.ApprovalRule {
        id: "price_needs_cfo",
        version: 1,
        actions: ["publish"],
        selector: bd.RuleSelector { types: ["product"], elements: [], tags: [], paths: ["price"] },
        condition: .Some(bd.RuleCondition.Changed { path: "price" }),
        role: "cfo",
    },
])
```

1. Redaktor nie zmieni już ceny od razu: `PATCH` da `409 insufficient_approvals`. Planuje więc zmianę przez `POST /v1/entities/{id}/releases`.
2. Osoba z rolą `cfo` widzi ją w `GET /v1/approvals/inbox`, razem ze zmianami i polem `token`.
3. Zgoda to `POST /v1/entities/{id}/releases/{rid}/approve` z `{"role":"cfo","token":"..."}`.

Token pilnuje, żeby podpis dotyczył dokładnie tego, co ktoś widział. Jeśli `cfo` ogląda obniżkę do 199 zł, a redaktor zmieni ją w tym czasie na 99 zł, zgoda ze starym tokenem dostanie `409` i trzeba obejrzeć zmianę jeszcze raz. Redaktor znajdzie to samo w `GET /v1/entities/{id}/releases/{rid}/preview`, ale sama rola `cfo` tego adresu nie otworzy.

## Kampania

W kampanii wiele zmian ma wejść w tej samej chwili, a po jej końcu mają wrócić poprzednie wartości. W bd kampania nazywa się **grupą wydań** (`release group`). Tu kampania „lato” zmienia nazwy dwóch rzeczy na jedną godzinę.

**1. Utwórz grupę.** Podajesz jej identyfikator, start i koniec w sekundach od 1970 roku. Bez `effective_until` zmiany zostają na stałe.

```bash
START=$(( $(date +%s) + 3600 ))
KONIEC=$(( START + 3600 ))

curl -X POST "$H/v1/release-groups" -H 'X-Roles: editor' \
  -d "{\"release_group_id\":\"lato\",\"name\":\"Lato\",\"effective_at\":$START,\"effective_until\":$KONIEC}"
```

**2. Dodaj zmiany, wszystkie jednym żądaniem.**

```bash
curl -X POST "$H/v1/batch?release_group=lato" -H 'X-Roles: editor' -d '{"writes":[
  {"op":"patch","entity_id":"product:runner","data":{"name":"Runner na lato"}},
  {"op":"patch","entity_id":"category:buty","data":{"name":"Buty na lato"}}
]}'
```

To zwykły zapis wielu zmian. Parametr `release_group` mówi tylko, kiedy mają wejść: bez niego wchodzą od razu, a z nim razem ze startem kampanii. Możesz dodawać kolejne zmiany, dopóki kampania się nie zaczęła. Jeśli drugi raz zmieniasz tę samą rzecz, podaj obok `writes` inną nazwę, na przykład `"release_id":"lato-2"`.

**3. Obejrzyj kampanię przed startem.**

```bash
curl "$H/v1/entities/product:runner"                                          # klient nadal widzi „Runner”
curl -H 'X-Roles: editor' "$H/v1/entities/product:runner?release_group=lato"  # „Runner na lato”
curl -H 'X-Roles: editor' "$H/v1/release-groups/lato"                         # co jest w kampanii
```

**4. Start i koniec dzieją się same.** Nic nie trzeba uruchamiać. Zmiany wchodzą tylko wszystkie razem: jeśli jest ich dziesięć, a jedna czeka na zgodę, nie wejdzie żadna. Po końcu wracają poprzednie wartości.

| Potrzeba | Żądanie |
| :--- | :--- |
| Inna data startu lub końca | `PATCH /v1/release-groups/lato` z nowym `effective_at` lub `effective_until` |
| Odwołanie całej kampanii, przed startem lub w trakcie | `POST /v1/release-groups/lato/revoke`; gdy kampania już trwa, trzeba roli `reviewer` albo `admin` |

Kampanię ze zgodą na cenę, przesunięciem i odwołaniem zobaczysz po uruchomieniu `blood run bd_server.main -- example 12`.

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

Gdy to za mało, dodaj `AccessPolicy`: reguły według roli, kolekcji, zakresu i pola. Od tej chwili wszystko, na co nie ma reguły, jest zabronione, także zwykły odczyt. Przykład: `blood run bd_server.main -- example 11`.

## Import i masowe zmiany

Masz dwie drogi.

**Gotowe narzędzie.** Paczka [`script/`](../script/README.md) czyta tabelę skopiowaną z arkusza albo krótki skrypt, na przykład `cena = cena - 15%` dla wielu produktów. Pokazuje plan, a potem zapisuje wszystko albo nic. Zacznij od niej, jeśli zmiany robi człowiek.

**Własny program.** Wysyła wiele zapisów jednym żądaniem. Najpierw na sucho, żeby zobaczyć skutki i błędy:

```bash
curl -X POST "$H/v1/batch?dry_run=true" -H 'X-Roles: editor' -d '{"writes":[
  {"op":"put","entity_id":"category:kurtki","data":{"name":"Kurtki"}},
  {"op":"patch","entity_id":"product:runner","data":{"name":"Runner 2"}}
]}'
```

To samo żądanie bez `dry_run` zapisuje wszystko albo nic. Limit to 1000 zapisów w jednym zakresie. Dodaj nagłówek `X-Idempotency-Key`, a powtórzone żądanie niczego nie zapisze drugi raz. Żeby zmiany weszły później, razem, zobacz [Kampania](#kampania).

## Dwie osoby edytują to samo

Odczyt zwraca nagłówek `ETag`, na przykład `"v:3-9f86d081884c7d65"`. Odeślij go przy zapisie:

```bash
curl -X PATCH "$H/v1/entities/product:runner" -H 'X-Roles: editor' \
  -H 'If-Match: "v:3-9f86d081884c7d65"' -d '{"name":"Runner 3"}'
```

Jeśli ktoś zapisał coś w międzyczasie, dostaniesz `409` i nic nie nadpiszesz.

## Powiadamianie innych systemów

Wyszukiwarka, CDN albo wysyłka maili co chwilę pyta, co nowego:

```bash
curl -H 'X-Roles: reviewer' "$H/v1/outbox?after_seq=0&limit=100"
```

Odpowiedź zawiera zdarzenia w kolejności zapisu i `next_after_seq`. Zapamiętaj tę liczbę i podaj ją następnym razem jako `after_seq`.

`GET /v1/upcoming` pokazuje, co się zmieni w najbliższych 30 dniach, a `GET /v1/problems?collection=product`, co w danej kolekcji jest albo będzie niespójne.

## Osobny projekt

Twój system nie musi leżeć w tym repo. Może być osobną paczką Blood, która pobiera silnik z GitHuba jako bibliotekę. Przykład: katalog `sklep` z czterema plikami.

`package.blood` mówi, z czego projekt korzysta:

```
Package {
    name: "sklep"
    version: "0.1.0"
    entry: "sklep.main"
    deps: [
        Dep {
            name: "bd",
            source: .Git { url: "https://github.com/RafalFilipek/bd", branch: "main" },
            caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio],
        },
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] },
    ]
}
```

`workspace.blood` pozwala bibliotekom, z których korzysta silnik, sięgać do dysku, sieci i zegara:

```
Workspace {
    members: ["."]
    grants: [
        Grant { via: ["bd", "kv"], source: .Blood, caps: [.Fs] },
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] },
        Grant { via: ["http", "tls"], source: .Blood, caps: [.Fs] },
        Grant { via: ["http", "tls.io"], source: .Blood, caps: [.Fs, .Net] },
    ]
    toolchain: "0.0.28"
}
```

`main.blood` uruchamia serwer:

```
namespace sklep

pub fn main() fails { std.sys.IoError, bd.KernelError, http.RouteConflict } {
    provide { std.sys.Host } {
        let cfg = bd.ApiConfig.production()
        cfg.use_system_clock = true
        cfg.schema = .Some(catalog_schema())
        let start = bd.ServerStart { port: 8080, schema: cfg.schema.clone(), label: "sklep" }
        provide { bd.Storage.Kv("./dane"), bd.ReadCache.Memory(4096), bd.BdApiLive(cfg) } {
            bd.run_server(start)?
        }
    }
}
```

Czwarty plik to `catalog.blood` z [`START.md`](START.md#1-opisz-dane), tylko z `namespace sklep` w pierwszej linii. Potem:

```bash
blood pkg lock     # pobiera silnik i zapisuje jego dokładną wersję w package.lock
blood check
blood run
```

`run_server` buduje indeksy, dogania zaległe wydania i pilnuje zegara, więc nie musisz tego robić sam. Nowszą wersję silnika pobierzesz przez `blood pkg update bd`.

`ApiConfig.production()` odrzuca zapis bez tożsamości. Do prób na własnym komputerze użyj `ApiConfig.dev()`.

Ten przykład buduje przy każdym pull requeście [`server/check_guides.sh`](../server/check_guides.sh).
