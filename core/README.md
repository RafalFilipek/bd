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

Gdy opis list się zmieni, serwer przy starcie buduje je od nowa z treści i planu. Zatrzymaj wcześniej serwery ze starym opisem.

## Skąd wiadomo, że działa

- [`proof/`](proof): dowody w Lean, dla treści i planów dowolnej wielkości. Dotyczą reguł działania, nie samych linii kodu, i CI ich nie uruchamia.
- [`shop/checks/`](../shop/checks): prawdziwy serwer na prawdziwym Postgresie. Model w Blood wykonuje na nim każdy krok w każdym ze swoich stanów, narzędzie Blood sprawdza kolejność równoczesnych zapisów także przy zabijaniu serwera, a losowe historie i skrypty są porównywane z osobnym opisem. `shop/checks/run.sh` uruchamia całość.
- [`shop/checks/broken.py`](../shop/checks/broken.py): psuje kod na 31 sposobów i sprawdza, że testy łapią każdy.

## Czego nie ma

- **Logowania.** Autor jest z nagłówka `X-Author`, więc przed serwerem musi stać coś, co sprawdza, kto pyta. Serwer słucha tylko na `127.0.0.1`.
- **Szyfrowanego połączenia z Postgresem.** Biblioteka TLS w Blood nie przeszła audytu, więc serwer łączy się tylko z bazą na tej samej maszynie.
- **Zmiany modelu na istniejącej treści.** Reguła, która dojdzie później, nie sprawdza tego, co już jest zapisane.
- **Przeniesienia danych** z obecnego silnika.
- Filtrowania list po wartości nadpisanej dla rynku: listy znają wartość podstawową.
