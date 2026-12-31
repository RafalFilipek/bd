# Nowe core (`bd_core`)

Druga wersja silnika, na razie obok obecnej. Trzyma dane w Postgresie i zna jedno pojęcie: **zmianę** na drzewie JSON dowolnej głębokości. Szkic, plan, promocja od-do, zmiana masowa i cofnięcie to ten sam zestaw zmian.

Core daje: szybki zapis i odczyt, pracę w czasie, zgody i cofanie, wiele szkiców naraz, listy z filtrami i język zmian masowych. Model danych, reguły, rynki i uprawnienia należą do aplikacji. Przykładowa aplikacja to [`shop/`](../shop).

## Uruchomienie

Potrzebujesz Postgresa na tej samej maszynie i Blood w wersji z `workspace.blood`.

```bash
createdb bd_shop
BD_PORT=8080 PGPORT=5432 PGUSER=postgres blood run bd_shop.main
```

```bash
curl -X PUT  localhost:8080/v1/e/brand:a -H 'X-Author: import' -d '{"name":"A","active":true}'
curl -X PUT  localhost:8080/v1/e/offer:1 -H 'X-Author: import' -d '{"name":"Buty","status":"active","brand":"brand:a","price":"100","variants":[{"id":"r","sku":"S1","color":"red"}]}'
curl -X POST localhost:8080/v1/sets -H 'X-Author: ola' -d '{"title":"Lato","changes":[{"id":"offer:1","patch":{"price":"90"}}]}'
```

Ostatnie polecenie zwraca numer szkicu. Cena spada o mniej niż 20%, więc w tym sklepie potrzebna jest jedna zgoda: `POST /v1/sets/{nr}/approve` od innej osoby, a potem `POST /v1/sets/{nr}/publish`.

## Zmiana

Element listy ma `id` i po nim jest odnajdywany. Zmiana mówi tylko o tym, co wymienia: `{"variants":[{"id":"r","color":"blue"}]}` zmienia kolor jednego wariantu. `null` usuwa pole, `{"id":"r","$gone":true}` usuwa element, a `$after` ustawia go za innym.

| Adres | Co robi |
| --- | --- |
| `GET /v1/e/{id}` | treść; `?at=` na przyszłą chwilę, `?draft=` z nałożonym szkicem, `?for=` oczami wybranego czytelnika |
| `PATCH`, `PUT`, `DELETE /v1/e/{id}` | zmiana jednej encji; `If-Match` z wersją odrzuca zapis na nieaktualnej |
| `GET /v1/e/{id}/plan` | co się z nią jeszcze wydarzy |
| `POST /v1/sets`, `POST /v1/sets/{nr}/changes` | nowy szkic wielu encji, dopisanie do niego |
| `GET /v1/sets/{nr}` | przed i po, konflikty, ile zgód potrzeba |
| `POST /v1/sets/{nr}/approve`, `/publish`, `/withdraw`, `/undo`, `/split` | zgoda, publikacja, zdjęcie z planu, cofnięcie, wydzielenie części |
| `POST /v1/list` | lista z filtrami, wyszukiwaniem, sortowaniem i stronami; `at` pokazuje przyszłą datę |
| `POST /v1/batch` | skrypt zmian masowych |

Publikacja przyjmuje `?at=` (od kiedy), `?until=` (do kiedy, potem wraca to, co było), `?dry_run=1` (sama próba) i `?accept=1` (zapisz mimo konfliktu). Czas to milisekundy od 1970 roku.

## Skrypt zmian masowych

```text
in offer where status is "active", price above 100, some variant(color is "red")
  price = price - 15%
  variants[color is "red"].prices[*].amount = round(amount * 0.9, 0) - 0.01
change offer:b
  price = @offer:a.price + 20
create offer:c like offer:a
  name = "C"
delete offer:d
```

`{"title":"Lato","script":"…"}` tworzy szkic. `?publish=1` publikuje od razu, a z `&at=` w przyszłości.

- Prawa strona i warunki widzą stan sprzed skryptu, więc kolejność linii nie ma znaczenia. Dwie linie o tym samym miejscu to błąd.
- `where` działa na polach, dla których aplikacja ma listę. Warunki w `[...]` działają na każdym polu elementu.
- Kwota jest zaokrąglana do groszy, połówka od zera, chyba że skrypt użyje `round`.
- Jeden skrypt zmienia do 20 tys. encji, wszystkie albo żadną.

## Własna aplikacja

Aplikacja dostarcza usługę [`Rules`](engine.blood): co jest błędem, na co wskazuje treść, jakie nazwy są unikalne, ile zgód potrzeba, jakie są listy i komu wolno publikować bez zgody. Potem woła `bd_core.run_server`. [`shop/model.blood`](../shop/model.blood) opisuje model i reguły jako dane, a [`shop/variants.blood`](../shop/variants.blood) pokazuje rynek i segment jako jeden wzorzec.

Gdy opis list się zmieni, serwer przy starcie buduje je od nowa z treści i planu.

## Zmiana modelu, gdy treść już jest

Zmieniasz model w kodzie i dopisujesz krok, który prowadzi do niego starą treść. Krok to skrypt w języku zmian masowych, o całych kolekcjach:

```text
in offer
  rename variants[*].color to colour
  remove old_note
in offer where unit is null
  unit = "szt"
```

Aplikacja oddaje listę kroków w `Rules.steps()`, od najstarszego. Przykład jest w [`shop/next.blood`](../shop/next.blood). Przy starcie serwer wykonuje kroki, których baza jeszcze nie przeszła, w jednej transakcji:

- Krok zmienia opublikowaną treść, plan, szkice, promocje w toku i to, co przywróci cofnięcie. Podgląd przyszłej daty pokazuje to samo co przed zmianą, tylko w nowym modelu. Konflikt w szkicu pozostaje konfliktem.
- Potem wszystkie reguły są sprawdzane na całej treści, teraz i po każdym zaplanowanym kroku. Dzieje się tak także wtedy, gdy dochodzi sama reguła, bez kroku.
- Gdy coś nie pasuje, serwer nie startuje, wypisuje, co i gdzie, a w bazie nic się nie zmienia.

Najpierw zrób próbę. `BD_REHEARSE=1` wykonuje to samo na kopii w bazie, wypisuje wynik i kończy, a działający serwer w tym czasie normalnie pisze:

```bash
BD_REHEARSE=1 PGPORT=5432 PGUSER=postgres blood run bd_shop.main
```

W czasie właściwej zmiany odczyt działa, a zapisy czekają. Serwer ze starym modelem po zmianie tylko czyta: na zapis odpowiada `503 {"error":"old_program"}`, a uruchomiony ponownie ze starymi krokami nie wystartuje. Żaden zapis nie ginie.

Przy 10 tys. ofert po 260 pól zapisy czekały 13 s, a gdy każda oferta miała też 4 zaplanowane zmiany, 25 s. Odczyt w tym czasie nie zwalniał. Próba pokazuje, ile to potrwa u ciebie.

Dobrze wiedzieć:

- `rename` działa najpierw, `remove` na końcu, a linie z `=` pomiędzy nimi. Używają nowych nazw i widzą jeszcze pola do usunięcia.
- Kroku, który już przeszedł przez bazę, nie wolno zmieniać. Serwer to wykryje i odmówi startu, więc dopisz nowy.
- Wartość policzona w kroku jest liczona raz. Późniejsza zmiana ceny nie przeliczy pola, które powstało z ceny.
- `Rules.version()` musi się zmienić razem z modelem, regułami i listami. Sklep liczy ją z danych, a przy zmianie samego kodu reguł trzeba podnieść `CODE` w `shop/model.blood`.
- Kto wysyłał zapisy ze starymi nazwami pól, musi przejść na nowe razem z serwerem.

## Skąd wiadomo, że działa

- [`proof/`](proof): dowody w Lean, dla treści i planów dowolnej wielkości. Dotyczą reguł działania, nie samych linii kodu, i CI ich nie uruchamia.
- [`shop/checks/`](../shop/checks): prawdziwy serwer na prawdziwym Postgresie. Model w Blood wykonuje na nim każdy krok w każdym ze swoich stanów, narzędzie Blood sprawdza kolejność równoczesnych zapisów także przy zabijaniu serwera, a losowe historie i skrypty są porównywane z osobnym opisem. Sklep po zmianie modelu żyje dalej obok bliźniaka ze starym modelem i w każdej chwili musi mieć tę samą treść. `shop/checks/run.sh` uruchamia całość.
- [`shop/checks/broken.py`](../shop/checks/broken.py): psuje kod na 44 sposoby i sprawdza, że testy łapią każdy.

## Czego nie ma

- **Logowania.** Autor jest z nagłówka `X-Author`, więc przed serwerem musi stać coś, co sprawdza, kto pyta. Serwer słucha tylko na `127.0.0.1`.
- **Szyfrowanego połączenia z Postgresem.** Biblioteka TLS w Blood nie przeszła audytu, więc serwer łączy się tylko z bazą na tej samej maszynie.
- **Zmiany `id` encji albo elementu listy w kroku modelu**, dzielenia jednej kolekcji na dwie i kroków, które czytają inną encję.
- **Przeniesienia danych** z obecnego silnika.
- Filtrowania list po wartości nadpisanej dla rynku: listy znają wartość podstawową.
