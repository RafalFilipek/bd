# Pierwszy system na bd

Zbudujesz mały katalog: kategorie i produkty z ceną. Na końcu zaplanujesz obniżkę i zobaczysz ją, zanim wejdzie.

Potrzebujesz tego repozytorium, [Blood](https://blood-lang.org) `0.0.28` i `curl`.

## Instalacja Blood

Uruchom to poza katalogiem tego repo. Jeśli masz już Blood w tej wersji, pomiń ten krok.

```bash
git clone --depth 1 --branch v0.0.28 https://github.com/anomalyco/blood
sh blood/tools/install/install.sh --version 0.0.28
export PATH="$HOME/.blood/bin:$PATH"
blood --version
```

## Cztery słowa na start

| Słowo | Znaczenie | Przykład |
| :--- | :--- | :--- |
| Kolekcja | rodzaj danych opisany w schemacie | produkty |
| Encja | jedna rzecz w kolekcji | `product:runner` |
| Odnośnik | pole, które wskazuje inną encję | kategoria produktu |
| Wydanie | zmiana zaplanowana na datę | niższa cena od piątku |

## 1. Opisz dane

Silnik jest biblioteką o nazwie `bd`, a program, który ją uruchamia, leży w katalogu `server/`. Tam trafia Twój kod. Dodaj plik `server/catalog.blood`. Nazwy z silnika poprzedza `bd.`. Kategoria ma nazwę. Produkt ma nazwę, cenę i wskazuje kategorię.

```
namespace bd_server

priv fn catalog_field(name: str, field_type: bd.FieldType) -> bd.FieldSpec {
    bd.FieldSpec {
        pattern: name.clone(),
        field_type: field_type.clone(),
        required: true,
        allow_tombstone: false,
        indexed: false,
        unique: false,
        unique_per_scope: false,
    }
}

pub fn catalog_schema() -> bd.SchemaRegistry {
    let text = bd.FieldType.Text { min_len: 1, max_len: 120 }

    let category = bd.CollectionSchema.new("category", "category:", bd.CollectionMode.Versioned)
    category.fields.push(catalog_field("name", text))

    let product = bd.CollectionSchema.new("product", "product:", bd.CollectionMode.Versioned)
    product.fields.push(catalog_field("name", text))
    product.fields.push(catalog_field("price", bd.FieldType.Money { allow_negative: false }))
    product.fields.push(catalog_field("category", bd.FieldType.Ref { target_collection: "category" }))

    let schema = bd.SchemaRegistry.new()
    schema.register(move category)
    schema.register(move product)
    schema
}
```

`allow_tombstone: false` znaczy, że pola nie można usunąć. `CollectionMode.Versioned` włącza historię i planowanie. Inne tryby opisuje [`BUDOWANIE.md`](BUDOWANIE.md#wybierz-tryb-kolekcji).

## 2. Podłącz schemat i uruchom serwer

W [`server/main.blood`](../server/main.blood) funkcja `configure` ustawia Twój system. Zastąp jej treść:

```
priv fn configure(mut cfg: bd.ApiConfig) {
    cfg.schema = .Some(catalog_schema())
}
```

Potem sprawdź kod i uruchom serwer:

```bash
blood check
blood run bd_server.main -- serve 8080 ./dane
```

## 3. Zapisz i odczytaj

Nagłówek `X-Roles` mówi, jaką masz rolę. Lokalnie wpisujesz go sam, a na produkcji dodaje go bramka logowania.

```bash
API=http://127.0.0.1:8080/v1/entities

curl -X PUT "$API/category:buty" -H 'X-Roles: admin' \
  -d '{"name":"Buty"}'

curl -X PUT "$API/product:runner" -H 'X-Roles: admin' \
  -d '{"name":"Runner","price":"299.00","category":{"kind":"ref","ref_id":"category:buty"}}'

curl "$API/product:runner?include=category"
```

W odpowiedzi produkt jest w `data`, a jego kategoria w `refs`, pod kluczem `category:buty`. Kategoria musi powstać przed produktem, bo odnośnik nie może prowadzić donikąd. Ceny są tekstem, żeby żaden język po drodze ich nie zaokrąglił.

## 4. Zobacz, jak działają reguły

```bash
curl -X PATCH "$API/product:runner" -H 'X-Roles: admin' -d '{"price":"-5.00"}'
```

Serwer odpowie `422` i wskaże pole `price`. W bazie nic się nie zmieni.

## 5. Zaplanuj obniżkę

Cena spadnie za godzinę. Czas podaje się w sekundach od 1970 roku. Parametr `as_of` pokazuje produkt z wybranej chwili.

```bash
START=$(( $(date +%s) + 3600 ))

curl -X POST "$API/product:runner/releases" -H 'X-Roles: admin' \
  -d "{\"release_id\":\"obnizka\",\"effective_at\":$START,\"patch\":{\"price\":\"199.00\"}}"

curl "$API/product:runner"                                    # nadal 299.00
curl -H 'X-Roles: admin' "$API/product:runner?as_of=$START"   # już 199.00
```

O wybranej godzinie serwer sam zmieni cenę. Podgląd przyszłości wymaga roli, zwykły odczyt nie.

## Co dalej

- [Osobny projekt](BUDOWANIE.md#osobny-projekt): Twój system poza tym repo.
- [`BUDOWANIE.md`](BUDOWANIE.md): rynki i języki, zgody, uprawnienia, import i inne konkretne zadania.
- `GET /v1/openapi.json` na działającym serwerze: wszystkie adresy, razem z Twoimi kolekcjami.

Kroki 1 oraz 3–5 sprawdza test [`server/start_tests.blood`](../server/start_tests.blood). Gdy zmieniasz ten plik, zmień też test.
