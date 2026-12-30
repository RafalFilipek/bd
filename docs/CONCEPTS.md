# Jak działa `bd`

Tu sprawdza się szczegóły działania. Jeśli dopiero poznajesz `bd`, zacznij od [`START.md`](START.md), a po gotowe sposoby na konkretne zadania zajrzyj do [`BUDOWANIE.md`](BUDOWANIE.md).

Silnik przechowuje dane, pilnuje ich spójności i mówi, jak wyglądają w dowolnej chwili. Nie wie, czym są te dane. Dokładny kształt żądań i odpowiedzi daje działający serwer: `GET /v1/openapi.json`. Uzasadnienia wyborów są w [`DECISIONS.md`](DECISIONS.md), a przykłady do uruchomienia w [`examples/README.md`](examples/README.md).

## Słowniczek

| Słowo | Znaczenie | W API |
| :--- | :--- | :--- |
| Kolekcja | rodzaj danych opisany w schemacie | `/v1/collections/{col}/entities` |
| Encja | jedna rzecz w kolekcji, na przykład `product:runner` | `/v1/entities/{id}` |
| Zakres | warstwa dla rynku lub języka, trzyma tylko różnice | `?scope=` |
| Rewizja | zapisana zmiana, której nie da się już poprawić | `.../history` |
| Szkic | zmiana odłożona na bok, nie widać jej na żywo | `.../drafts`, a w odczycie `?overlay=` |
| Wydanie | zmiana zaplanowana na datę | `.../releases` |
| Grupa wydań | wydania wielu encji ze wspólnym początkiem i końcem | `/v1/release-groups` |
| Nakładka | wartości widoczne tylko od–do, na przykład cena na weekend | `.../overlays` |
| Odnośnik | pole, które wskazuje inną encję | `{"kind":"ref","ref_id":"..."}` |

Uwaga na słowo `overlay`: w parametrze `?overlay=` oznacza **szkic**, a w adresie `.../overlays` **nakładkę** czasową.

## 1. Encje, zakresy i wersje

Pliki: [`model.blood`](../model.blood), [`engine.blood`](../engine.blood)

- **Encja** ma ID z prefiksem kolekcji (`node:a`) i pola.
- **Zakres (`scope`)** to warstwa, na przykład `global`, `PL`, `PL/pl-PL`. Warstwa trzyma tylko pola, które różnią się od warstw pod nią. Odczyt podaje kolejność: `?scope=global,PL,PL/pl-PL`. Usunięcie odziedziczonego pola też jest zapisem (`null` w `PATCH`).
- **Rewizja** jest niezmienna i zawiera samą zmianę. Historia, porównanie i przywrócenie: `GET .../history`, `GET .../diff`, `POST .../restore`.
- **Wersja (`v:3`)** rośnie przy każdej zmianie encji w zakresie i służy do wykrywania równoległych zapisów.
- Kwoty są dokładnymi liczbami dziesiętnymi. W JSON są tekstem.

## 2. Schemat

Pliki: [`schema.blood`](../schema.blood), [`index.blood`](../index.blood), [`schema_export.blood`](../schema_export.blood)

Aplikacja opisuje kolekcje w `SchemaRegistry` i podaje je w `ApiConfig`. Bez schematu serwer odmawia zapisu.

| Tryb kolekcji | Adres | Zapis | Co daje |
| :--- | :--- | :--- | :--- |
| `Versioned` | `/v1/entities/{id}` | nowa rewizja | warstwy, szkice, wydania w czasie, zgody, historia |
| `MutableFast` | `/v1/fast/{id}` | nadpisanie | szybko zmienne dane bez historii, dalej sprawdzane schematem |
| `AppendOnly` | `/v1/ledger/{id}` | dopisanie | dziennik zdarzeń, którego nie da się zmienić |

Zapis pod adresem innego trybu kończy się odmową `400 mode_mismatch`.

Typy pól: `Text`, `Int`, `Money`, `Bool`, `Enum`, `StringList`, `DateTime`, `Ref`, `RefList`, `Json` i `TimeRule` (sekcja 8).

- **Struktury:** grupa pól (`GroupSchema`), mapa po kluczu (`KeyedMapSchema`) i uporządkowana lista bloków różnych rodzajów (`BlockGroupSchema`) z podlistami. Klient widzi zagnieżdżony JSON, a silnik trzyma płaskie klucze, więc warstwy, konflikty i reguły działają na pojedynczym polu także wewnątrz bloku.
- **`Json`** to dowolny obiekt albo lista, do której silnik nie zagląda, z jednym wyjątkiem: obiekt z `ref_id` jest odnośnikiem do encji, a `field` obok wskazuje jedno jej pole. Takie odnośniki działają jak `Ref`: są w `used-by` i w `refs`. Co znaczy reszta, na przykład tekst z formatowaniem, wie aplikacja.
- **Odnośnik** musi wskazywać dozwoloną kolekcję i encję, która jest na żywo (sekcja 6).
- **`unique`** (globalnie albo w zakresie) i **`indexed`** działają w tej samej transakcji co zapis. Lista `GET /v1/collections/{col}/entities` filtruje i sortuje tylko po polach z indeksem. Na rynku można szukać także po wartości odziedziczonej z `global`. Lista zna ją z chwili, gdy ostatnio zmienił się rynek, więc późniejsza zmiana w `global` nie poprawia listy rynku.
- **Zmiana schematu** na istniejących danych: serwer pamięta, dla jakiego schematu zbudował indeksy. Przykład: masz 500 produktów i dopisujesz `indexed` do pola `name`. Przy następnym starcie, zanim przyjmie pierwsze żądanie, serwer czyta całą treść i buduje indeksy od nowa, więc filtr po `name` od razu widzi wszystkie 500. Przerwana budowa zaczyna się od początku. Gdy dopiszesz `unique`, a dwa produkty mają tę samą nazwę, serwer nie wystartuje i wypisze, które to encje. Wróć wtedy do poprzedniego schematu, popraw treść i spróbuj ponownie.
- Inne zmiany schematu nie poprawiają zapisanej treści. Encje, które nie spełniają nowych reguł, na przykład nie mają nowego wymaganego pola, pokazuje `GET /v1/problems`.
- `GET /v1/schema` oddaje schemat jako JSON, z którego aplikacja może zbudować typy albo formularz.

## 3. Zapis

Pliki: [`writes.blood`](../writes.blood), [`api_batch.blood`](../api_batch.blood), [`projection.blood`](../projection.blood)

Każdy zapis przechodzi tę samą drogę: tożsamość, uprawnienia, powtórzone żądanie, wersja, schemat i walidatory, zgody, spójność planu. Potem zmiana, indeksy, audyt, zdarzenie i odpowiedź idą do bazy w jednym zatwierdzeniu.

| Wywołanie | Co robi |
| :--- | :--- |
| `PUT /v1/entities/{id}` | cała treść encji w zakresie |
| `PATCH /v1/entities/{id}` | tylko wysłane pola; bloki i mapy przyjmują `upsert`, `remove`, `order` |
| `DELETE /v1/entities/{id}` | wycofanie; historia zostaje |
| `POST /v1/entities/{id}/drafts` | szkic; braki wracają w `publish_blockers` i nie blokują zapisu |
| `POST /v1/entities/{id}/hotfix` | pilna poprawka obok czekających wydań |
| `POST /v1/entities/{id}/overlays` | nakładka: `overlay_id`, `from_ts`, `to_ts`, `patch` i opcjonalny `priority`; gdy dwie ustawiają to samo pole, wygrywa wyższy |
| `POST /v1/batch` | wiele encji jednego zakresu: wszystkie albo żadna |
| `PUT`, `PATCH /v1/fast/{id}` | treść encji w kolekcji `MutableFast` |
| `POST /v1/ledger/{id}` | nowy wpis w kolekcji `AppendOnly`: `{ "data": {...}, "content_rev_ref": 12 }`, gdzie nieobowiązkowe `content_rev_ref` wskazuje rewizję treści, której wpis dotyczy |

- **Równoległe zapisy:** `If-Match: "v:3"` odrzuca zapis (`409`), gdy ktoś zmienił encję w międzyczasie. `If-Match: *` zmienia tylko encję, która istnieje, i nigdy jej nie tworzy.
- **Powtórzenia:** `X-Idempotency-Key` sprawia, że to samo żądanie wysłane drugi raz dostaje tę samą odpowiedź i niczego nie zmienia. Inna treść pod tym samym kluczem to `409`.
- **Błędy schematu** wracają wszystkie naraz: `errors: [{ path, code, message }]`.

### Wiele encji naraz

```json
POST /v1/batch?scope=global&dry_run=true
{ "writes": [
  { "op": "put",    "entity_id": "node:c", "data": { "name": "C" } },
  { "op": "patch",  "entity_id": "node:a", "if_match": "v:1", "data": { "next": { "kind": "ref", "ref_id": "node:c" } } },
  { "op": "delete", "entity_id": "node:b" }
] }
```

- Każdy zapis przechodzi te same sprawdzenia, co osobny `PUT`, `PATCH` albo `DELETE`. Usunięcie i wartości `unique` ocenia się według stanu po całej paczce, więc można w niej przepiąć odnośniki albo zamienić wartości miejscami.
- Odmowa to `422 batch_refused` z listą wszystkich odrzuconych zapisów i powodem każdego.
- `dry_run=true` niczego nie zapisuje i pokazuje zmiany pole po polu. `version_before` z odpowiedzi można odesłać jako `if_match`, żeby zapisać dokładnie to, co się widziało. Próba przechodzi cały zapis na bazie, która go zapomina ([`rehearsal.blood`](../rehearsal.blood)), więc widzi też wydanie, którego termin właśnie minął. Nie sprawdza powtórzonych wartości `unique`: te wychodzą dopiero przy zapisie jako `409`.
- Paczka ma do 1000 zapisów, a encja może w niej być raz.

Bez `release_group` zmiany wchodzą od razu. Z `?release_group={cid}` to samo żądanie dodaje je do grupy wydań (sekcja 5) i nic nie zmienia się przed jej startem.

Import z arkusza i skrypty obsługuje osobna paczka [`script/`](../script/README.md), która wysyła takie żądanie. Tak samo może działać synchronizacja z innym systemem.

## 4. Odczyt

Pliki: [`gateway.blood`](../gateway.blood), [`temporal.blood`](../temporal.blood), [`read_cache.blood`](../read_cache.blood)

- **`GET /v1/entities/{id}`** oddaje treść i same ID odnośników. `include=pole1,pole2` dokłada wskazane encje raz, w mapie `refs`, a `include=*` wszystkie, które wymienia czytana encja. Dołączona encja oddaje swoje odnośniki jako same ID: kolejny poziom pobierz przez `mget`.
- **`POST /v1/mget`** pobiera do 500 encji naraz i wymienia brakujące w `missing`.
- **`GET /v1/fast/{id}`** oddaje bieżącą wartość z kolekcji `MutableFast`.
- **`GET /v1/ledger/{id}`** oddaje wpisy z kolekcji `AppendOnly`, a z `?latest=true` tylko ostatni. Wymaga roli, która może pisać, albo `Reviewer`, `Admin` lub `Auditor`.
- **Dowolna chwila:** `as_of` pokazuje przeszłość i przyszłość, a `overlay`, `pin` i `release_group` dokładają szkic, konkretną rewizję albo grupę wydań przed zgodą. Ten sam wybór obejmuje dołączone encje. Taki podgląd wymaga uprawnienia i nie trafia do cache.
- **Lista na wybraną chwilę** filtruje, sortuje i stronicuje według stanu z tej chwili ([`collection_at.blood`](../collection_at.blood)). Czyta przy tym całą kolekcję, więc jest do podglądu, nie do ruchu. Lista bez `as_of` korzysta z indeksów, które zegar dogania do sekundy po terminie.
- **`ETag`** to `"v:3-9f86d081884c7d65"`. Druga część zmienia się z każdą zmianą odpowiedzi, także w dołączonej encji i w zakresie nadrzędnym. Odesłana w `If-None-Match` daje `304`. Pierwsza to wersja najbardziej szczegółowego zakresu z `scope`, więc cały `ETag` nadaje się na `If-Match` przy zapisie do niego. `v:0` znaczy, że ten zakres nie ma jeszcze własnej treści.
- **`Cache-Control`** pozwala trzymać odpowiedź minutę i podawać starą przez kolejne pięć w trakcie odświeżania. Zaplanowana zmiana skraca cały ten czas. Dla listy liczy się każda zmiana w kolekcji, także encji, której na liście jeszcze nie ma.
- **Błąd odczytu** dołączonej encji albo pozycji listy kończy całą odpowiedź błędem. Pomijana jest tylko encja, której nie widać na żywo.
- **Skąd pochodzi pole:** `?meta=origins` podaje zakres, źródło i rewizję każdego pola.
- **Kto na to wskazuje:** `GET /v1/entities/{id}/used-by`.
- **Cache:** gotowa odpowiedź pamięta encje, z których powstała, i chwilę, do której jest ważna, więc zmiana dowolnej z nich ją unieważnia. `Cache-Control` kończy się najpóźniej przy następnej zaplanowanej zmianie, a `Cache-Tag` wymienia encje dla CDN.

## 5. Wydania w czasie

Pliki: [`lifecycle.blood`](../lifecycle.blood), [`promoter.blood`](../promoter.blood), [`temporal.blood`](../temporal.blood), [`api_release_groups.blood`](../api_release_groups.blood)

Na jednej encji może czekać wiele zmian naraz. Każde wydanie to osobna, rzadka łata z własnym terminem i własnymi zgodami. Wydanie kładzie swoje wartości, gdy wchodzi, i zabiera tylko swoje, gdy się kończy. **Grupa wydań** łączy wydania wielu encji: mają wspólny początek i koniec, a przy polityce `atomic` wchodzą i kończą się jednym zapisem: wszystkie albo żadne.

| Niezmiennik | Co to znaczy |
| :--- | :--- |
| **`K2-1` (bramka)** | Wchodzi tylko wydanie z kompletem zgód i bez konfliktu. Wydania nie czekają na siebie nawzajem: późniejsze wejdzie także wtedy, gdy wcześniejsze nie ma zgody, i nie wniesie jego treści, bo zawiera tylko własne pola. Wspólny start daje grupa `Atomic`. |
| **`K2-2` (poprawka obok wydania)** | Zapis innych pól nie rusza zatwierdzonego wydania, także gdy w międzyczasie weszło wcześniejsze. Zapis pola, które wydanie ustawia, daje konflikt: redaktor decyduje, co ma być, i zgody zbiera się od nowa. Nowych zgód wymaga też zmiana samych reguł. |
| **`K2-3` (nakładka)** | Nakładka zakrywa pola tylko w swoim oknie `[from_ts, to_ts)`. Zapis zrobiony pod nią trafia do treści, a wartość z nakładki nie. `PUT`, który powtarza wartość z nakładki, zostawia więc treść pod nią i wymienia takie pola w `kept_under_overlay`; żeby zmienić je na stałe, wyślij `PATCH` z tym polem. |
| **`K2-4` / `K3-3` (koniec i cofnięcie)** | Znikają tylko wartości tego wydania. Poprawka zrobiona ręcznie i treść późniejszego wydania zostają. |
| **`K2-4.2` (przeszłość)** | Odczyt przeszłej chwili nigdy się nie zmienia. Wydanie zatwierdzone po terminie wchodzi w chwili zgody, nie wstecz. |
| **`K3-1` (zegar)** | Odczyt pokazuje to samo przed przebiegiem zegara i po nim, a `next_transition` mówi, do kiedy odpowiedź jest ważna. |
| **`K2-5` (ręka wygrywa)** | Ręczne wycofanie encji albo jej ręczny powrót kończy wydania, które na niej leżały. Ich koniec nie przywróci skasowanej treści ani nie ruszy nowej. |

### Wywołania

Wydanie przechodzi `Pending → Armed → Entered → Ended`. Jeśli jego koniec minie, zanim zdąży wejść, dostaje stan `Expired`. Zasady są w [`lifecycle.blood`](../lifecycle.blood), a zapisuje je wyłącznie [`promoter.blood`](../promoter.blood): co sekundę w `serve`, przed każdym zapisem do encji i w CLI `promote-due`.

| Potrzeba | Wywołanie | Zasada |
| :--- | :--- | :--- |
| Wiele zmian od–do | `POST /v1/release-groups` z `effective_at` i `effective_until` | po końcu wracają wartości sprzed grupy |
| Dodanie wielu zmian do grupy | `POST /v1/batch?release_group={cid}` | wszystkie albo żadna; każdy zapis staje się wydaniem w grupie, o nazwie z `release_id` (domyślnie identyfikator grupy); `delete` to wycofanie ze startem grupy; grupa musi istnieć i być jeszcze otwarta |
| Dodanie jednej zmiany do grupy | `POST /v1/entities/{id}/releases` z `release_group_id` | bez `effective_at` bierze start grupy; grupa musi być jeszcze otwarta |
| Przesunięcie całości | `PATCH /v1/release-groups/{cid}` z nowym `effective_at` | czekające wydania przesuwają się o tyle samo, akceptacje zostają; gdy grupa już działa: `409 release_group_started` |
| Zmiana lub usunięcie końca | `PATCH /v1/release-groups/{cid}` z `effective_until` (`null` usuwa) | działa także, gdy grupa już weszła |
| Podgląd przed akceptacją | `?release_group={cid}` w `GET` encji i liście kolekcji, `release_group` w `mget` | wymaga prawa do podglądu, odpowiedź nie trafia do cache |
| Odwołanie | `POST /v1/release-groups/{cid}/revoke` | czekające wydania są rozbrajane, działające cofane |
| Nowa encja od wybranego dnia | `POST /v1/entities/{id}/releases` z całą treścią w `patch` | do startu odczyt daje `404`, a podgląd (`?as_of=`, `?release_group=`) już ją pokazuje |
| Wycofanie w wybranym dniu | `POST /v1/entities/{id}/releases` z `withdraw` (`true` albo `{kind, redirect_hint}`) zamiast `patch` | z `effective_until` encja sama wraca |
| Wycofanie od razu | `DELETE /v1/entities/{id}` | `409 entity_in_use`, gdy wskazują na nią inne żywe encje; `?force=true` to pomija |
| Co się wkrótce zmieni | `GET /v1/upcoming` (`until`, `limit`) | wszystkie starty i końce wydań oraz nakładek po czasie; `ready: false` znaczy, że zmiana czeka na akceptację albo rozwiązanie konfliktu |
| Co jest albo będzie niespójne | `GET /v1/problems` (`collection`, `scope`, `limit`, `cursor`) | reguły łamane teraz lub w zaplanowanej chwili, z przyczyną i wartościami pól |
| Co się zmieniło, dla innych systemów | `GET /v1/outbox` (`after_seq`, `limit`) | zdarzenia w kolejności zapisu; odbiorca pamięta ostatni `seq`; rola `Reviewer` lub `Admin` |

`redirect_hint` silnik tylko przechowuje dla aplikacji.

Wydanie, które wprowadziło encję, przy swoim końcu zabiera ją całą, razem z późniejszymi poprawkami, i zamyka wydania zaplanowane na niej. Wycofana encja wraca przez wydanie z całą treścią, `PUT` albo przywrócenie wersji: wydanie zmieniające tylko kilka pól jej nie przywraca i czeka.

Wydanie zmienia dokładnie te pola, które w nim zapisano, także gdy ich wartość jest dziś taka sama jak na żywo. Dzięki temu można zaplanować powrót do obecnej treści po innym wydaniu. Gdy ktoś w międzyczasie zmieni to samo pole na żywo, wydanie czeka na decyzję (`resolve-conflict`).

Pole poprawione ręcznie w trakcie grupy zostaje takie, jak je poprawiono: koniec ani odwołanie go nie cofa. Odwołanie wymienia takie pola w `collisions`.

Grupa `Atomic` czeka na wszystkich członków. Wydanie odwołane pojedynczo nadal ją wstrzymuje, a gdy jednemu członkowi minie koniec, zanim wejdzie, nie wchodzi już żaden. Wspólny zapis pozwala jej członkom zamienić się wartościami `unique`.

**Zgody na nakładkę** liczą się od treści, którą nakładka zakryje w swoim oknie, a nie od dzisiejszej: przy wydaniu podnoszącym cenę ze 100 na 150 nakładka 90 to obniżka o 40%. Zmiana planu unieważnia podpisy nakładki, która jeszcze czeka. Zatwierdzona zostaje zatwierdzona, tak jak wydanie.

**Zajęta wartość `unique`.** Ktoś może zająć wartość, którą ma dopiero wnieść wydanie albo nakładka. W chwili startu:

- wydanie wraca do redaktora z konfliktem, a jego grupa `Atomic` czeka razem z nim,
- nakładka przestaje być zatwierdzona, a `GET .../releases` podaje pole w `blocked`; po zwolnieniu wartości wystarczy ją zatwierdzić od nowa,
- inne encje wchodzą normalnie.

Wartości, którą nakładka tylko zakrywa, nikt nie może zająć, więc zawsze jest do czego wrócić.

## 6. Spójność w całym planie

Plik: [`consistency.blood`](../consistency.blood), testy: [`consistency_tests.blood`](../consistency_tests.blood)

Treść zmienia się także wtedy, gdy nikt nie siedzi przy ekranie: wydania i nakładki zaczynają się i kończą. Dlatego każdy zapis encji, która ma coś zaplanowane, odtwarza jej plan do końca i sprawdza schemat oraz walidatory w każdej chwili, w której treść się zmieni. Silnik nie wie, czego dotyczą reguły: może to być cena, liczba miejsc albo wymagany link.

1. **Zapis nie może dodać nowego problemu.** Problemy, które już były, go nie blokują, więc zepsutą treść da się poprawiać krok po kroku.
2. **Czekające wydanie, które przestało pasować, zostaje wstrzymane.** Zapis przechodzi i wymienia je w nagłówku `X-Held-Releases`, a w `GET /v1/outbox` pojawia się `release.held`. Zapis, który usunie przyczynę, zatwierdza je z powrotem bez nowych zgód. Jeśli jego termin w tym czasie minął, nie wejdzie samo z opóźnieniem: trzeba mu podać nową datę.
3. **Każdy inny problem wraca do osoby, która zapisuje,** jako `422 inconsistent_plan`. Dotyczy to końca działającego wydania, cofnięcia, zgody i nakładki.

```json
{
  "error": "inconsistent_plan",
  "message": "'event:a' would break a rule at 300, release_end of 'big': booked: 80 booked, but only 50 seats: raise seats or lower booked",
  "problems": [{
    "entity_id": "event:a", "scope_key": "global", "at": 300,
    "causes": [{ "kind": "release_end", "id": "big" }],
    "path": "booked", "code": "validator_failed",
    "message": "80 booked, but only 50 seats: raise seats or lower booked",
    "params": [{ "key": "rule", "value": "booked_within_seats" }, { "key": "field:booked", "value": "80" }, { "key": "field:seats", "value": "50" }]
  }],
  "accept": "ap1:…"
}
```

`at` mówi kiedy, `causes` przez co, `path` i `params` co poprawić. `until` pojawia się, gdy późniejsza zaplanowana zmiana sama usuwa problem.

O tym, czy można zapisać mimo problemu, decyduje kolekcja: `cfg.set_problem_policy("event", ProblemPolicy.Refuse)` nie pozwala nigdy, a domyślne `Confirm` pozwala powtórzyć zapis z nagłówkiem `X-Accept-Problems` i kodem z `accept`. Kod pasuje tylko do tych problemów, które ktoś widział. Zgoda trafia do audytu.

**Koniec wydania nigdy nie jest blokowany**, bo stara treść zostałaby na żywo. Zaakceptowane problemy, a także treść, która przestała pasować po zmianie reguł, pokazują `GET /v1/problems?collection=...`, lista wydań i podgląd wydania. Lista wydań mówi też w `waits_for`, na co czeka każde z nich.

### Odnośniki

Plik: [`references.blood`](../references.blood), testy: [`references_tests.blood`](../references_tests.blood)

- **Zapis** nie może dodać odnośnika do encji, której nie ma. Odpowiedź to `422` z kodem `ref_not_found`, polem i ID. Zepsute wcześniej odnośniki nie blokują innych poprawek.
- **Paczka** jest oceniana jako całość, więc dwie nowe encje mogą wskazywać na siebie nawzajem.
- **Wydanie** może wskazywać encję, która pojawi się najpóźniej razem z nim, na przykład w tej samej grupie. Brak jest zwykłym problemem planu: `inconsistent_plan` z chwilą, w której odnośnik będzie prowadził donikąd.
- **Szkic** przyjmuje taki odnośnik i wymienia go w `publish_blockers`.
- **Zakresy:** encja musi być na żywo w zapisywanym zakresie, w `global` albo w zakresie z `?scope_chain=`.
- **Usunięcie** wskazywanej encji zatrzymuje `409 entity_in_use`. Po `?force=true` zepsute odnośniki pokazuje `GET /v1/problems`.

- **Zaplanowane wycofanie** jest sprawdzane już przy planowaniu. Przykład: artykuł poleca ofertę X, a ktoś planuje wycofać X na 1 września. Zapis dostaje `422 inconsistent_plan`, w `problems` stoi artykuł, a w `causes` `reference_end` z ID oferty. Wyjścia są trzy: usunąć odnośnik wcześniej, zaplanować usunięcie odnośnika i wycofanie w jednej grupie `Atomic` albo świadomie zapisać z `X-Accept-Problems`.
- **W drugą stronę** działa tak samo: nie da się dodać odnośnika do encji, która ma zaplanowane zniknięcie, chyba że sam odnośnik zniknie najpóźniej razem z nią.

### Ograniczenia

Zmiana w scopie nadrzędnym nie sprawdza podrzędnych, a scope podrzędny jest sprawdzany razem z odziedziczoną treścią tylko przy `?scope_chain=`, według jej stanu z chwili zapisu. Dla grupy `Atomic` plan jest liczony dwa razy: gdy wchodzi w terminie i gdy nie wchodzi wcale.

## 7. Reguły, uprawnienia i audyt

Pliki: [`validators.blood`](../validators.blood), [`rules.blood`](../rules.blood), [`access.blood`](../access.blood), [`audit.blood`](../audit.blood)

- **Walidatory (`ContentValidator`)** sprawdzają cały dokument: pole wymagane, wymagane pod warunkiem, długość, zakres, dozwolone wartości. Własna reguła (`ContentRule`) składa się z `when`, `must`, `field` i `message`, a jej warunki porównują pole z polem albo z wartością (`Present`, `Equals`, `Compare`, `All`, `Any`, `Not`). W `message` można wstawić wartości: `{booked} booked, but only {seats} seats`. Porównanie pomija brakujące pole, bo o wymagalności mówi schemat.
- **Zgody (`ApprovalRule`)** wynikają ze zmiany: reguła wskazuje pola i warunek (`Changed`, `PctChange`, `AfterEquals`), a pasująca zmiana wymaga podpisu danej roli. Podpis dotyczy treści, którą ktoś widział: podgląd wydania zwraca `PreviewToken`, a zmiana wydania, bazy albo reguł go unieważnia. Co czeka na podpis, pokazuje `GET /v1/approvals/inbox`.
- **Uprawnienia (`AccessPolicy`)** mówią, kto może czytać, podglądać, pisać i zatwierdzać: według ról i cech osoby, kolekcji, zakresu i pola. Zakaz wygrywa z pozwoleniem, a brak reguły to odmowa (`403`).
- **Audyt** powstaje w tym samym zatwierdzeniu co zmiana. Zapisuje, kto to zrobił (`actor`), w czyim imieniu (`on_behalf_of`), skąd i dlaczego. Wpisy encji są spięte skrótem SHA-256, więc zmiana wpisu na dysku wychodzi przy `GET /v1/audit?verify=true`. Odmowy też trafiają do audytu.
- **Tożsamość** przychodzi w nagłówkach `X-Actor-*` z bramki, która loguje ludzi. `serve --strict` odrzuca zapis bez nich (`401`).

## 8. Reguła czasu (`TimeRule`)

Pole typu `TimeRule` mówi, kiedy coś działa. Rdzeń odpowiada tylko na dwa pytania: czy teraz działa i kiedy to się zmieni. Co z tego wynika (widoczny blok, otwarty salon, aktywna infolinia), decyduje aplikacja.

```json
{
  "from": "2026-12-01T00:00:00Z",
  "until": "2027-01-01T00:00:00Z",
  "time_zone": "Europe/Warsaw",
  "weekly": [{ "days": ["mon", "tue", "wed", "thu", "fri"], "from": "08:00", "to": "18:00" }]
}
```

Wystarczy jeden z kluczy `from`, `until`, `weekly`. Okno, którego `to` nie jest późniejsze niż `from`, kończy się następnego dnia, a `24:00` to koniec dnia. Godziny są godzinami z zegara na ścianie, więc nie przesuwają się przy zmianie czasu.

Odczyt w postaci zagnieżdżonej zwraca treść bez zmian, a obok niej odpowiedzi dla encji i dla tego, co dołączono w `refs`:

```json
"time_rules": { "hours:helpline": { "open": { "active": true, "changes_at": 1798736400 } } }
```

- Odpowiedź liczy się na chwilę odczytu, więc `?as_of=` pokazuje, co będzie działać w przyszłości. Bez `changes_at` stan już się nie zmieni.
- Odpowiedź w cache i jej `max-age` kończą się najpóźniej w chwili `changes_at`. Reguła nie potrzebuje zegara serwera ani zapisu.
- **Wspólny harmonogram to zwykła encja** z polem `TimeRule`, na którą wskazują inne. Jej zmianę planuje się i akceptuje jak każdą inną.
- `GET /v1/upcoming` pokazuje zaplanowane zmiany treści, a nie godziny z reguł: te powtarzają się co tydzień.
- Strefy podaje się nazwą IANA albo regułą POSIX. [`time_zones.blood`](../time_zones.blood) zna obecne reguły stref (wydanie 2026f), a nie ich dawne zmiany; gdy kraj zmieni zasady, tabelę trzeba wygenerować od nowa.

Kod: [`time_rule.blood`](../time_rule.blood), testy: [`time_rule_tests.blood`](../time_rule_tests.blood).

## 9. Baza i pewność działania

Pliki: [`storage.blood`](../storage.blood), [`index_rebuild.blood`](../index_rebuild.blood), [`durability_tests.blood`](../durability_tests.blood), [`lifecycle_verify_tests.blood`](../lifecycle_verify_tests.blood)

Rdzeń zna bazę tylko przez `service Storage`. Są dwa adaptery: `Storage.Memory` i `Storage.Kv` (na dysku, z dziennikiem zapisów). Wszystko, co zmienia jedno żądanie, idzie w jednym `Storage.commit`.

**Gdy dysk odmówi zapisu.** Przykład: o 12:00 kończy się miejsce, o 12:20 ktoś je zwalnia.

| Kiedy | Zapis | Odczyt | `GET /health` |
| :--- | :--- | :--- | :--- |
| do 12:00 | działa | działa | `200`, `"status":"ok"` |
| pierwszy zapis po 12:00 | `500 storage_error` | działa | |
| do 12:20 | `503 storage_unavailable`, nic nie zapisano | działa | `503`, `"status":"storage_unavailable"` |
| po 12:20 | działa, bez restartu | działa | `200`, `"status":"ok"` |

Po `500` nie wiadomo, czy zapis się udał: zapisał się w całości albo wcale. Powtórz go z tym samym `X-Idempotency-Key`, wtedy na pewno wejdzie raz. Zapis potwierdzony odpowiedzią `2xx` przetrwa awarię.

**Wersja danych.** Katalog z danymi ma numer formatu. `bd`, które nie zna tego numeru, nie uruchomi się i niczego w nim nie zmieni.

- **Model formalny** sprawdza zasady wydań w każdym osiągalnym stanie i po każdej akcji porównuje się z prawdziwym API. Modele z usuniętą jedną zasadą pilnują, że sprawdzenie coś łapie.
- **Losowe historie** sprawdzają scalanie zmian i długie ciągi wydań.
- **Symulowany dysk** wstrzykuje pełny dysk, błąd zapisu i nagłą utratę zasilania. Test psuje po kolei każdą operację zapisu na dysku, a potem odcina zasilanie i sprawdza, że nic potwierdzonego nie zginęło.
- **Każdy pull request** przechodzi `blood check`, `blood lint` i `blood test` ([`ci.yml`](../.github/workflows/ci.yml)).

## 10. Czego tu nie ma

Silnik daje mechanizmy, a system buduje aplikacja przez API: strony, adresy i przekierowania, pliki i obrazki (encja trzyma adres pliku), typy dla konkretnego języka programowania, teksty i układ panelu, wysyłkę powiadomień (źródłem jest `GET /v1/outbox`).
