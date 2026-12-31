# bd_script: masowe zmiany danych

Ta paczka zmienia wiele rekordów w `bd` naraz: z tabeli skopiowanej z arkusza albo z krótkiego skryptu. Najpierw pokazuje, co się zmieni, a potem zapisuje wszystko albo nic. Działa obok silnika i rozmawia z nim tylko przez API HTTP, więc obowiązują ją te same zasady, co każdą aplikację.

## Pierwsza zmiana

Załóżmy, że Twoja aplikacja ma w `bd` kolekcję `offer` z polami `name` i `price` oraz mapą `prices` (cena w kolejnych miesiącach umowy). Jej API działa pod `http://127.0.0.1:8080`.

Jeśli chcesz przejść ten przykład u siebie, dodaj plik `server/offer.blood` i podłącz `offer_schema()` tak, jak `catalog_schema()` w [`START.md`](../docs/START.md#2-podłącz-schemat-i-uruchom-serwer):

```
namespace bd_server

priv fn offer_field(name: str, field_type: bd.FieldType, required: bool) -> bd.FieldSpec {
    bd.FieldSpec {
        pattern: name.clone(),
        field_type: field_type.clone(),
        required,
        allow_tombstone: !required,
        indexed: false,
        unique: false,
        unique_per_scope: false,
    }
}

pub fn offer_schema() -> bd.SchemaRegistry {
    let text = bd.FieldType.Text { min_len: 1, max_len: 120 }
    let money = bd.FieldType.Money { allow_negative: false }

    let offer = bd.CollectionSchema.new("offer", "offer:", bd.CollectionMode.Versioned)
    offer.fields.push(offer_field("name", text, true))
    offer.fields.push(offer_field("price", money, true))
    offer.keyed_maps.push(bd.KeyedMapSchema {
        name: "prices",
        key_prefix: "price:",
        strict_fields: true,
        fields: [offer_field("amount", money, true), offer_field("unit", text, false)],
    })

    let schema = bd.SchemaRegistry.new()
    schema.register(move offer)
    schema
}
```

**1. Powiedz, jak nazywają się kolumny.** `kolumny.json`:

```json
{
  "table": "Oferty",
  "id_column": "Kod",
  "columns": { "Nazwa": "name", "Cena": "price", "Ceny": "prices" },
  "ranges": [{
    "map": "prices", "table": "Oferty › Ceny",
    "value": "amount", "value_column": "Kwota",
    "from_column": "Od miesiąca", "to_column": "Do miesiąca",
    "unit": "unit", "unit_column": "Jednostka", "default_unit": "zł/mies."
  }]
}
```

Bez tego pliku kolumny nazywają się tak, jak pola w schemacie. `ranges` jest potrzebne tylko dla przedziałów, takich jak „miesiące 1-6”.

**2. Wklej tabelę z arkusza** do `ceny.tsv` (kolumny rozdziela tabulator):

```tsv
Zmiana	Cennik

Oferty	dodaj lub zmień
Kod	Nazwa	Cena	Ceny
love-24	Love 24	100,00	1-6: 30; 7-24: 60
love-12	Love 12	120	
```

**3. Zobacz plan, potem zapisz.** Polecenia uruchamia się z głównego katalogu repozytorium:

```bash
blood run bd_script.main -- plan  ceny.tsv --collection offer --columns kolumny.json --header "X-Role: Editor"
blood run bd_script.main -- apply ceny.tsv --collection offer --columns kolumny.json --header "X-Role: Editor"
```

```text
Zmiana: Cennik
+ offer:love-12 (nowy)
    name: „Love 12”
    price: 120
+ offer:love-24 (nowy)
    name: „Love 24”
    price: 100.00
    price:1-6.amount: 30
    price:7-24.amount: 60
Zapisano, rekordów: 2.
```

`plan` niczego nie zapisuje. `--header` trafia do każdego żądania: tu podaje rolę, a za bramką logowania to, czego ona wymaga. `blood build bd_script.main -o bd_script` robi z tego jeden plik do uruchamiania.

## To samo skryptem

Skrypt przydaje się, gdy ceny się liczy, a nie przepisuje. `lato.txt`:

```text
Zmiana: Letnia obniżka

love-24
  cena = cena - 15%

love-12
  cena = @love-24.cena + 20

+love-36 like love-24
  nazwa: Love 36
  cena: 79,99
```

```text
Zmiana: Letnia obniżka
~ offer:love-12
    price: 120 -> 105.00
~ offer:love-24
    price: 100.00 -> 85.00
+ offer:love-36 (nowy)
    name: „Love 36”
    price: 79.99
    price:1-6.amount: 30
    price:7-24.amount: 60
Uwaga, linia 4: ponowne uruchomienie zmieni pole „price” jeszcze raz
Zapisano, rekordów: 3.
```

`love-12` kosztuje 105, bo `@love-24.cena` to cena po obniżce (85), a nie sprzed niej (100). Kolejność wpisów nie ma znaczenia.

| Zapis | Znaczenie |
| --- | --- |
| `love-24` | zmień istniejący rekord; wcięte linie pod spodem mówią co |
| `+love-36` | utwórz rekord, a jeśli już jest, zmień go |
| `+love-36 like love-24` | utwórz na wzór innego rekordu |
| `-love-12` | wycofaj rekord |
| `* if umowa = 24` | zmień wszystkie rekordy, które spełniają warunek |
| `pole: wartość` | wpisz wartość |
| `pole = wzór` | policz: `cena - 15%`, `@love-24.cena + 20` |
| `$nazwa` | bez wcięcia nazywa zestaw zmian, z wcięciem wstawia go do rekordu |
| `# tekst` | komentarz |

Warunek `* if` patrzy na wartości **po** zmianie. Dlatego „obniż o 15% wszystko powyżej 110 zł” nie zadziała: oferta za 120 zł po obniżce kosztuje 102 zł i przestaje spełniać warunek. Skrypt to wykryje i odmówi. Oprzyj warunek na polu, którego ten blok nie zmienia.

W tabeli pusta komórka znaczy „bez zmian”, wiersz `*` podaje wartości domyślne dla pozostałych, a komórka może zawierać wzór, na przykład `= -15%`. Tryb w pierwszym wierszu to `zmień`, `dodaj lub zmień` albo `usuń`; tabela przedziałów ma też `zastąp`.

## Zmiana, która wchodzi później

Kampania ma ruszyć 1 września o północy, w całości. Najpierw utwórz w `bd` grupę wydań z tą datą, a potem zapisz do niej skrypt:

```bash
curl -X POST http://127.0.0.1:8080/v1/release-groups -H "X-Role: Editor" \
  -d '{"release_group_id": "jesien", "effective_at": 1819749600}'
blood run bd_script.main -- apply jesien.txt --collection offer --columns kolumny.json --header "X-Role: Editor" --release-group jesien
```

`effective_at` to sekundy od 1970 roku. Do tej chwili czytelnicy widzą stare dane, a potem wszystkie nowe naraz. Jeśli któraś zmiana wymaga zgody, czeka na nią cała grupa; polecenie wypisze, czyjej zgody brakuje.

Wzory liczą się z danych w chwili uruchomienia skryptu, a nie w dniu startu kampanii. Gdy cena zmieni się w międzyczasie, `cena - 15%` nie przeliczy się samo.

## Czego możesz być pewien

- **Wszystko albo nic.** Jeden błąd w pliku zatrzymuje cały zapis, a polecenie wypisuje wszystkie znalezione błędy z numerem linii lub komórki.
- **Nie nadpiszesz cudzej zmiany.** Jeśli ktoś zmieni rekord między odczytem a zapisem, zapis jest odrzucany. Uruchom polecenie jeszcze raz, żeby policzyć plan od nowa.
- **Ten sam plik nie zapisze się dwa razy.** Po zerwanym połączeniu możesz spokojnie powtórzyć polecenie. Żeby celowo powtórzyć obniżkę o 15%, podaj nowy `--key`.
- **Literówka nie przejdzie po cichu.** Nieznane pole lub rekord to błąd, zwykle z podpowiedzią: „nieznane pole „cna”; czy chodziło o „cena”?”.

Pierwsze trzy zasady sprawdza [`script_verify_tests.blood`](script_verify_tests.blood): model przechodzi wszystkie kolejności zdarzeń, a prawdziwy kod z prawdziwym silnikiem jest przerywany w każdym miejscu rozmowy. Test zawiera też popsute wersje modelu i musi każdą złapać.

## Ograniczenia

- Jedno uruchomienie to jedna kolekcja, jeden zakres (`--scope`) i do 1000 zmienionych rekordów.
- Zmienia tylko kolekcje z historią (tryb `Versioned`) i tylko rekordy, które mają treść w podanym zakresie.
- Rekord, do którego skrypt tylko się odwołuje (`@love-24.cena`), jest sprawdzany tuż przed zapisem, ale nie w samym zapisie. Zmiana dokładnie w tym momencie może umknąć.
- Adres musi zaczynać się od `http://`, bo TLS w Blood nie przeszedł audytu. Do zdalnego serwera połącz się tunelem, na przykład `ssh -L 8080:localhost:8080 serwer`.

Polecenie kończy się kodem `0`, gdy się udało, `1`, gdy się nie udało, i `2`, gdy źle je wywołano. `--json` daje wynik dla innego programu. Uruchom je bez argumentów, żeby zobaczyć wszystkie opcje.
