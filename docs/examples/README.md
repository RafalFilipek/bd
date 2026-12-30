# Przykłady

Każdy przykład uruchamia się jedną komendą, działa w pamięci i wypisuje wynik. Wszystkie sprawdza `blood test` ([`examples_tests.blood`](../../examples_tests.blood)).

```bash
blood run bd_server.main -- example 09    # jeden
blood run bd_server.main -- examples      # wszystkie po kolei
```

Przykłady poza `06` nie zależą od rodzaju bazy. Test uruchamia każdy w pamięci i na dysku i sprawdza, że wynik jest ten sam.

Dane w przykładach (oferty, strony, zgody) są zmyślone i silnik nic o nich nie wie. Własny system krok po kroku budujesz w [`START.md`](../START.md), a z przykładów najbliżej tego są `05` i `12`.

| # | Co pokazuje | Kod |
| :--- | :--- | :--- |
| `01` | **Warstwy.** Jedna encja na wiele rynków: każda warstwa trzyma tylko różnice, umie ukryć odziedziczone pole, a odczyt mówi, skąd pochodzi każda wartość. | [`examples.blood`](../../examples.blood) |
| `02` | **Równoległe zmiany.** Szkic, pilna poprawka i zapis, który nie widział najnowszej wersji. Zmiany różnych pól łączą się same, a tego samego pola dają konflikt. | [`examples.blood`](../../examples.blood) |
| `03` | **Podróż w czasie.** Stan na przyszłą chwilę razem z dołączonymi encjami, przypięta wersja i odmowa podglądu bez uprawnień. | [`examples.blood`](../../examples.blood) |
| `04` | **Odczyt i cache.** Odnośniki w `refs`, unieważnienie po zmianie dołączonej encji i wiele encji jednym `mget`. | [`examples.blood`](../../examples.blood) |
| `05` | **Schemat i trzy tryby kolekcji.** Literówka w nazwie pola odrzucona, szybkie nadpisywanie i dziennik, którego nie da się zmienić. | [`examples.blood`](../../examples.blood) |
| `06` | **Dysk.** Atomowy zapis, pełny dysk i utrata zasilania na symulowanym dysku. | [`examples.blood`](../../examples.blood) |
| `07` | **Kilka wydań jednej encji.** Dwa wydania, nakładka i pilne poprawki: kto co podpisuje, kiedy powstaje konflikt i co zostaje po cofnięciu wydania, które już działa. | [`example_releases.blood`](../../example_releases.blood) |
| `08` | **Cały graf w jednym odczycie.** `include=*` teraz i w przyszłości. | [`examples.blood`](../../examples.blood) |
| `09` | **Paczka zapisów.** Odmowa ze wszystkimi błędami naraz, próba na sucho i zapis, który usuwa encję i przepina odnośnik. | [`examples.blood`](../../examples.blood) |
| `10` | **Audyt.** Klient wyraża zgodę sam, potem ktoś cofa ją w jego imieniu. Oba wpisy są w spiętym skrótami dzienniku. | [`examples.blood`](../../examples.blood) |
| `11` | **Uprawnienia.** Zakaz zmiany jednego pola dla jednej grupy osób i opis API wygenerowany ze schematu. | [`examples.blood`](../../examples.blood) |
| `12` | **Grupa wydań na własnym schemacie.** Dwie encje zmieniają się razem od–do: podgląd przed zgodą, przesunięcie całości, koniec i odwołanie w trakcie. | [`example_release_group.blood`](../../example_release_group.blood) |

Zasady stojące za przykładami opisuje [`CONCEPTS.md`](../CONCEPTS.md).
