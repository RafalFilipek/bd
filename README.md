# bd

bd to serwer danych, na którym budujesz własne systemy: CMS, katalog produktów, rejestr zgód, CRM. Ty opisujesz, jakie masz dane i jakie obowiązują reguły. bd je przechowuje, pilnuje reguł, pamięta historię i wystawia wszystko przez HTTP.

```
Twoje aplikacje        panel CMS, sklep, CRM, skrypt importu
        |  HTTP + JSON
        v
bd                     Twój schemat i reguły + silnik
        |
        v
Dane na dysku
```

**Co dostajesz od razu**

- Zapis, który łamie reguły, jest odrzucany z listą błędów i nazwami pól.
- Zmiana w danych z historią ma autora i datę, a starszą wersję można przywrócić.
- Zmianę można zaplanować na datę i obejrzeć, zanim wejdzie.
- Wybrane zmiany mogą wymagać czyjejś zgody.
- Jedna rzecz może mieć wersje na wiele rynków i języków, a każda trzyma tylko różnice.
- Wiele zapisów naraz wchodzi w całości albo wcale.

**Co budujesz sam:** ekrany, strony i adresy, przechowywanie plików, wysyłkę powiadomień. Silnik robi tylko to, czego nie da się dorobić z zewnątrz bez utraty spójności.

## Od czego zacząć

| Chcę | Czytam |
| :--- | :--- |
| postawić pierwszy system | [`docs/START.md`](docs/START.md) |
| zrobić konkretną rzecz: relacje, rynki, zgody, import | [`docs/BUDOWANIE.md`](docs/BUDOWANIE.md) |
| zmienić wiele rzeczy naraz z arkusza albo skryptem | [`script/README.md`](script/README.md) |
| zobaczyć nowe core na Postgresie, które ma zastąpić obecny silnik | [`core/README.md`](core/README.md) |
| zobaczyć działający kod | [`docs/examples/README.md`](docs/examples/README.md) |
| sprawdzić, jak dokładnie coś działa | [`docs/CONCEPTS.md`](docs/CONCEPTS.md) |
| wiedzieć, dlaczego tak, a nie inaczej | [`docs/DECISIONS.md`](docs/DECISIONS.md) |

Potrzebujesz [Blood](https://blood-lang.org) `0.0.28` ([instalacja](docs/START.md#instalacja-blood)).

```bash
blood run bd_server.main -- examples             # pokaz możliwości, w pamięci
blood run bd_server.main -- serve 8080 ./dane    # serwer; bez schematu odmawia zapisu, patrz START
blood check && blood test && blood lint         # sprawdzenie po zmianach w kodzie
```

Działający serwer opisuje swoje API pod `GET /v1/openapi.json`.

## Kod

Silnik to biblioteka `bd` w głównym katalogu. Program, który ją uruchamia, to osobna paczka [`server/`](server/main.blood). Własny system może też być [osobnym projektem](docs/BUDOWANIE.md#osobny-projekt).

| Część | Pliki |
| :--- | :--- |
| Program serwera | [`server/main`](server/main.blood) (tu podłączasz swój schemat), [`serve`](serve.blood) (start i zegar) |
| Dane i schemat | [`model`](model.blood), [`schema`](schema.blood), [`schema_export`](schema_export.blood), [`time_rule`](time_rule.blood), [`time_zones`](time_zones.blood), [`patches`](patches.blood), [`projection`](projection.blood) (zagnieżdżony JSON na płaskie pola i z powrotem) |
| Baza | [`storage`](storage.blood) (pamięć i dysk), [`index`](index.blood), [`collection_at`](collection_at.blood) (lista na wybraną chwilę), [`index_rebuild`](index_rebuild.blood) (indeksy po zmianie schematu), [`rehearsal`](rehearsal.blood) (baza dla `dry_run`), [`read_cache`](read_cache.blood) |
| Czas | [`engine`](engine.blood), [`temporal`](temporal.blood), [`lifecycle`](lifecycle.blood) (zasady startu i końca wydania), [`promoter`](promoter.blood) (jedyne miejsce, które je zapisuje), [`consistency`](consistency.blood), [`references`](references.blood) |
| Reguły | [`validators`](validators.blood), [`rules`](rules.blood) (zgody), [`access`](access.blood), [`audit`](audit.blood) |
| HTTP | [`writes`](writes.blood) (jedyna droga zapisu), [`gateway`](gateway.blood), [`api_http`](api_http.blood) (adresy), [`api_batch`](api_batch.blood), [`api_releases`](api_releases.blood), [`api_release_groups`](api_release_groups.blood), [`api_withdraw`](api_withdraw.blood), [`api_history`](api_history.blood), [`api_feeds`](api_feeds.blood), [`openapi`](openapi.blood) |

Paczka [`script/`](script/README.md) to osobne narzędzie do masowych zmian. Korzysta z silnika tylko przez HTTP.

Testy leżą obok kodu w plikach `*_tests.blood`. [`lifecycle_verify_tests.blood`](lifecycle_verify_tests.blood) i [`presence_verify_tests.blood`](presence_verify_tests.blood) to modele formalne porównywane z prawdziwym API po każdej akcji. `blood bench` uruchamia pomiary z [`server/bench.blood`](server/bench.blood).
