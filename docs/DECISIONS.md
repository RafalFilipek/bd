# Decyzje architektoniczne

Tu jest tylko to, co obowiązuje dziś: co wybraliśmy, dlaczego i ile to kosztuje. Jak coś działa, opisuje [`CONCEPTS.md`](CONCEPTS.md), a dawne wersje decyzji są w historii gita.

**Kiedy dopisać decyzję:** gdy ktoś rozsądny wybrałby inaczej, a z samego kodu nie widać, czemu jest tak. Opis funkcji, lista zmian i wyniki testów tu nie trafiają. Gdy decyzja się zmienia, popraw jej wpis zamiast dodawać nowy. Numery są stałe, bo wskazuje na nie kod, więc po połączonych wpisach zostały luki.

---

## ADR-001: Rewizje i rzadkie delty zamiast kopii `Staged`/`Online`

- **Decyzja:** Zapis tworzy niemutowalną rewizję z samą zmianą. Rynek, język i wydanie to warstwy, które trzymają tylko pola różniące się od tego, co pod nimi.
- **Dlaczego:** Kopia całego katalogu na każde środowisko i rynek jest droga i szybko się rozjeżdża. Przy deltach zmiana jednej ceny w Polsce nie blokuje zmiany nagłówka globalnie, a konflikt dotyczy pojedynczego pola.
- **Koszt:** Treść trzeba złożyć. Dlatego głowa encji trzyma złożony stan swojego scope'u, a co 32 rewizje zapisuje się pełny stan.

## ADR-003: Płaskie `refs` zamiast `depth=N`

- **Decyzja:** Odczyt zwraca same ID odnośników. Na żądanie (`include=`) dokłada wskazane encje raz, w osobnej mapie `refs`, a `Cache-Tag` wymienia wszystkie. `POST /v1/mget` pobiera wiele encji naraz.
- **Dlaczego:** Rozwijanie w głąb powiela te same obiekty, tworzy cykle i sprawia, że zmiana jednej ceny unieważnia całą stronę. Klient sam dzieli dane na wolnozmienne (`include`) i szybkozmienne (`mget`).
- **Koszt:** Klient łączy `data` z `refs` sam. Kto chce gotowy dokument, bierze `GET /v1/rendered/{id}`.

## ADR-004: Baza za wąskim `service Storage` z jednym `commit`

- **Decyzja:** Rdzeń zna bazę tylko przez [`service Storage`](../storage.blood). Wszystko, co zmienia jeden zapis, idzie w jednym `Storage.commit`, razem z porównaniem wersji. Są dwa adaptery: `Storage.Memory` i `Storage.Kv`.
- **Dlaczego:** Ten sam rdzeń ma działać jako jedno binarium i na bazie firmowej, a awarię dysku da się zasymulować w testach.
- **Koszt:** Nowe zapytanie trzeba dodać w każdym adapterze. Adaptera PostgreSQL ani MongoDB jeszcze nie ma, więc przenośność jest założeniem, a nie sprawdzonym faktem.

## ADR-006: Rdzeń nie zna dziedziny

- **Decyzja:** Rdzeń nie wie, czym jest strona, oferta ani zgoda. Dostarcza schemat w kodzie i trzy tryby kolekcji: `Versioned`, `MutableFast` i `AppendOnly`. Import też dostaje nazwy kolumn i przedziałów z konfiguracji (`BatchProfile`). Przykładowe dziedziny są tylko w `examples.blood`.
- **Dlaczego:** Ten sam silnik ma obsłużyć CMS, PIM i zgody. Wyjątek dla jednej dziedziny szybko pociąga następne.
- **Koszt:** Drzewo stron, adresy i przekierowania aplikacja buduje sama, z pól `unique`, odnośników i `GET /v1/outbox`.

## ADR-009: Zgody zależą od zmiany i podpisują to, co ktoś widział

- **Decyzja:** Wymagane role wynikają z różnicy pól (`ApprovalRule`), a nie ze stałej liczby recenzentów. Podpis dotyczy konkretnej treści wydania i zestawu reguł. `PreviewToken` nie pozwala zatwierdzić czegoś innego niż pokazany podgląd.
- **Dlaczego:** Obniżka ceny o 30% i literówka to różne ryzyka. Flaga `approved` na dokumencie przeżywa późniejszą edycję, podpis pod treścią nie.
- **Koszt:** Gdy coś zmieni się po otwarciu podglądu, zgoda dostaje `409` i trzeba go odświeżyć.

## ADR-010: Cache odczytu poza bazą

- **Decyzja:** Gotowe odpowiedzi trzyma osobny [`service ReadCache`](../read_cache.blood), a nie `Storage`. Wpis pamięta encje, z których powstał, i chwilę, do której jest ważny. Podgląd nigdy nie korzysta z cache.
- **Dlaczego:** Cache w transakcji spowalniałby każdy zapis, a z bazą firmową i tak będzie osobnym systemem. Data ważności pozwala zmienić treść na czas bez czyszczenia o północy.
- **Koszt:** Cache jest w pamięci jednego procesu. Przy kilku instancjach unieważnienie trzeba rozesłać, a tego jeszcze nie ma.

## ADR-012: Import po kluczach biznesowych, z planem przed zapisem

- **Decyzja:** Tabela z arkusza i skrypt trafiają do tego samego silnika. Wiersze adresuje się kluczem (`price:1-6.amount`), a nie pozycją na liście. `plan` pokazuje różnicę i wszystkie błędy naraz, `apply` zapisuje całość w jednym `commit`.
- **Dlaczego:** Indeks w tablicy (`/prices/1`) wskazuje co innego, gdy ktoś wstawi wiersz. Osoba, która wkleja 200 ofert, musi zobaczyć skutek przed zapisem.
- **Koszt:** Własny język skryptu trzeba utrzymywać i opisać.

## ADR-014: Tożsamość z zewnątrz, audyt w tym samym zapisie

- **Decyzja:** `bd` nie ma kont. Zdarzenie zapisuje osobę z firmowego systemu logowania i osobę, w której imieniu działa (`on_behalf_of`). Wpis audytu powstaje w tym samym `commit` co zmiana i jest spięty skrótem z poprzednim wpisem tej encji.
- **Dlaczego:** Przy zgodach trzeba wykazać kto, kiedy i na czyją prośbę. Osobny dziennik może zgubić wpis, a drugi zbiór użytkowników rozjedzie się z firmowym.
- **Koszt:** `bd` wierzy nagłówkom `X-Actor-*`, więc musi stać za bramką, która je usuwa z żądań klienta i wstawia własne. Bramka robi też TLS, bo kryptografia Blood nie przeszła audytu. Skróty wykrywają zmianę wpisu, ale nie obronią przed kimś, kto przepisze całą bazę.

## ADR-016: Zagnieżdżony schemat, płaskie klucze w bazie

- **Decyzja:** Klient widzi zagnieżdżony JSON, a baza trzyma płaskie, stałe klucze (`seo.title`, `comp:hero.title`). Typy TypeScript, walidatory Zod i OpenAPI powstają z tego samego schematu.
- **Dlaczego:** Przy płaskich kluczach warstwy, konflikty i reguły zgód działają na poziomie pola także wewnątrz bloku. Zapis całego zagnieżdżonego obiektu by to zniszczył.
- **Koszt:** Każdy odczyt i zapis przechodzi przez tłumaczenie ([`projection.blood`](../projection.blood)), a bloki muszą mieć ID.

## ADR-017: Stan wydania z upływem czasu zmienia jedno miejsce

- **Decyzja:** Tylko [`lifecycle.blood`](../lifecycle.blood) wprowadza i kończy wydania. Robi to zegar serwera co sekundę, a zapis do encji najpierw rozlicza to, co zaległe. Odczyt dolicza zaległości sam. Koniec cofa tylko to, co wniosło wydanie. Łatka wydania jest zapisem intencji redaktora i nikt jej nie przelicza.
- **Dlaczego:** Wejście wydania nie może zależeć od tego, czy ktoś akurat zapisze encję, a historia, podgląd i odczyt na żywo muszą pokazywać to samo.
- **Koszt:**
  - Wejście wydania podnosi wersję encji, więc `If-Match` sprzed startu dostanie `409`.
  - Kampania `Atomic` zatwierdzona po terminie startuje w chwili ostatniej zgody, nie wstecz.
  - Członkowie kampanii wchodzą osobnymi zapisami. Jeśli unikalna wartość jednego jest już zajęta, to wydanie wraca do redaktora, a pozostałe wchodzą.

## ADR-018: Istnienie encji zmienia się jak każde pole

- **Decyzja:** Wydanie może encję wprowadzić, zmienić albo wycofać. Zwykłe wydanie nie przywraca wycofanej encji. Godziny działania to typ pola (`TimeRule`), a nie osobny mechanizm: rdzeń mówi, czy coś jest aktywne, i niczego nie ukrywa.
- **Dlaczego:** Kampanie, zgody, podgląd i cofnięcie działają wtedy tak samo dla nowej strony i dla zmiany ceny. Wycofanie jest decyzją, więc nie może go odwrócić przypadkowa zmiana pola.
- **Koszt:** Koniec wydania, które wprowadziło encję, zabiera też późniejsze poprawki. Tabela stref czasowych jest w repozytorium i trzeba ją odświeżać.

## ADR-019: Jeden moduł zapisu

- **Decyzja:** Zapis przez HTTP to `open_write`, zmiana i `OpenWrite.commit` ([`writes.blood`](../writes.blood)). Handler nie woła `Storage.commit`. Zmiana, indeksy, audyt, zdarzenie i odpowiedź dla `X-Idempotency-Key` idą razem. Nowy stan encji składają tylko funkcje `stage_*`, wspólne dla HTTP, importu i zegara. Bieżący czas podaje serwer, nigdy klient.
- **Dlaczego:** Gdy każda ścieżka składała zapis sama, wystarczyło pominąć jeden krok: hotfix przywracał wycofaną encję, a klucz idempotencji zapisywał się osobno od zmiany.
- **Koszt:** Równoległy zapis dostaje `409`, także dla szkiców i `MutableFast`. Import ma własne zatwierdzenie, bo obejmuje wiele encji.

## ADR-020: Model formalny sprawdza działające API

- **Decyzja:** Model opisuje to, co widzi czytelnik, inaczej niż liczy to silnik, i po każdej akcji jest porównywany z API HTTP. Każda zasada ma wersję modelu, w której jej brakuje, i test musi ją złapać.
- **Dlaczego:** Najgorsze błędy wydań wynikają z kolejności zdarzeń, której nikt nie wpisze w zwykły test. Poprzedni model sprawdzał kod, którego nic nie używało, więc niczego nie dowodził.
- **Koszt:** Zmiana zasad wydań zaczyna się od modelu. Świat w modelu jest mały (dwa wydania, jedna nakładka), dłuższe historie sprawdzają próby losowe. Równoległe zapisy i ważność cache nie mają modelu.

## ADR-021: Dane są spójne w całym planie, nie tylko w chwili zapisu

- **Decyzja:** Zapis odtwarza plan encji i sprawdza reguły w każdej przyszłej chwili ([`consistency.blood`](../consistency.blood)). O problemie dowiaduje się osoba, która zapisuje, zatwierdza albo cofa. Zegar niczego nie blokuje. Reguły i to, czy wolno zapisać mimo problemu, ustawia kolekcja, a import nie może ich pominąć.
- **Dlaczego:** Koniec wydania mógł pokazać dokument, którego nikt by nie zapisał. O północy nie ma kogo zapytać, a zatrzymanie końca zostawiłoby na żywo starą treść.
- **Koszt:** Klient obsługuje `422 inconsistent_plan` także przy zgodzie i cofnięciu, a zapis encji z planem czyta jej wydania i nakładki. Zmiana w scopie nadrzędnym nie sprawdza podrzędnych.
