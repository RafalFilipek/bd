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
- **Koszt:** Klient łączy `data` z `refs` sam. `include=*` dołącza jeden poziom: to, co wymienia czytana encja.

## ADR-004: Baza za wąskim `service Storage` z jednym `commit`

- **Decyzja:** Rdzeń zna bazę tylko przez [`service Storage`](../storage.blood). Wszystko, co zmienia jeden zapis, idzie w jednym `Storage.commit`, razem z porównaniem wersji. Są dwa adaptery: `Storage.Memory` i `Storage.Kv`.
- **Dlaczego:** Ten sam rdzeń ma działać jako jedno binarium i na bazie firmowej, a awarię dysku da się zasymulować w testach.
- **Koszt:** Nowe zapytanie trzeba dodać w każdym adapterze. Adaptera PostgreSQL ani MongoDB jeszcze nie ma, więc przenośność jest założeniem, a nie sprawdzonym faktem.

## ADR-006: Rdzeń nie zna dziedziny

- **Decyzja:** Rdzeń nie wie, czym jest strona, oferta ani zgoda. Dostarcza schemat w kodzie i trzy tryby kolekcji: `Versioned`, `MutableFast` i `AppendOnly`. Do rdzenia trafia tylko to, czego nie da się zbudować na zewnątrz przez API bez utraty spójności, atomowości albo historii. Przykładowe dziedziny są tylko w przykładach.
- **Dlaczego:** Na tym samym silniku mają stanąć różne systemy. Wyjątek dla jednej dziedziny szybko pociąga następne.
- **Koszt:** Strony i adresy, pliki, import z arkusza, typy dla języka klienta i teksty panelu aplikacja buduje sama, z pól `unique`, odnośników, `POST /v1/batch`, `GET /v1/schema` i `GET /v1/outbox`.

## ADR-009: Zgody zależą od zmiany i podpisują to, co ktoś widział

- **Decyzja:** Wymagane role wynikają z różnicy pól (`ApprovalRule`), a nie ze stałej liczby recenzentów. Podpis dotyczy konkretnej treści wydania i zestawu reguł. `PreviewToken` nie pozwala zatwierdzić czegoś innego niż pokazany podgląd.
- **Dlaczego:** Obniżka ceny o 30% i literówka to różne ryzyka. Flaga `approved` na dokumencie przeżywa późniejszą edycję, podpis pod treścią nie.
- **Koszt:** Gdy coś zmieni się po otwarciu podglądu, zgoda dostaje `409` i trzeba go odświeżyć.

## ADR-010: Cache odczytu poza bazą

- **Decyzja:** Gotowe odpowiedzi trzyma osobny [`service ReadCache`](../read_cache.blood), a nie `Storage`. Wpis pamięta encje, z których powstał, i chwilę, do której jest ważny. Podgląd nigdy nie korzysta z cache.
- **Dlaczego:** Cache w transakcji spowalniałby każdy zapis, a z bazą firmową i tak będzie osobnym systemem. Data ważności pozwala zmienić treść na czas bez czyszczenia o północy.
- **Koszt:** Cache jest w pamięci jednego procesu. Przy kilku instancjach unieważnienie trzeba rozesłać, a tego jeszcze nie ma.

## ADR-012: Wiele encji naraz to jedno żądanie, a język zmian jest osobną paczką

- **Decyzja:** `POST /v1/batch` zapisuje wiele encji jednego zakresu: wszystkie albo żadną. Z `?release_group=ID` te same zmiany nie wchodzą od razu, tylko trafiają jako wydania do istniejącej grupy, też wszystkie albo żadna. Każdy zapis przechodzi te same sprawdzenia, co osobne żądanie, a odmowa wymienia wszystkie błędy. `dry_run=true` pokazuje skutek bez zapisu. Silnik nie czyta arkuszy ani skryptów: robi to paczka [`script/`](../script/README.md), która zna silnik tylko przez jego API HTTP.
- **Dlaczego:** Atomowości nie da się dorobić z zewnątrz, a języka tak. Paczka nie ma skrótów do danych, więc skrypt nie ominie żadnej zasady silnika, a inna aplikacja może mieć własny język.
- **Koszt:** Paczka obejmuje jeden zakres i do 1000 encji. Skrypt czyta dane przed zapisem, więc zapisuje z `if_match`; gdy ktoś zmieni rekord w międzyczasie, dostaje odmowę i trzeba uruchomić go jeszcze raz. Rekordów, do których skrypt tylko się odwołuje, `if_match` nie pilnuje: sprawdza je ponowny odczyt tuż przed zapisem. Zapis do grupy ma model formalny porównywany z API ([`batch_verify_tests.blood`](../batch_verify_tests.blood)), a skrypt model przerwań w trakcie zapisu ([`script_verify_tests.blood`](../script/script_verify_tests.blood)).

## ADR-014: Tożsamość z zewnątrz, audyt w tym samym zapisie

- **Decyzja:** `bd` nie ma kont. Zdarzenie zapisuje osobę z firmowego systemu logowania i osobę, w której imieniu działa (`on_behalf_of`). Wpis audytu powstaje w tym samym `commit` co zmiana i jest spięty skrótem z poprzednim wpisem tej encji.
- **Dlaczego:** Przy zgodach trzeba wykazać kto, kiedy i na czyją prośbę. Osobny dziennik może zgubić wpis, a drugi zbiór użytkowników rozjedzie się z firmowym.
- **Koszt:** `bd` wierzy nagłówkom `X-Actor-*`, więc musi stać za bramką, która je usuwa z żądań klienta i wstawia własne. Bramka robi też TLS, bo kryptografia Blood nie przeszła audytu. Skróty wykrywają zmianę wpisu, ale nie obronią przed kimś, kto przepisze całą bazę.

## ADR-016: Zagnieżdżony schemat, płaskie klucze w bazie

- **Decyzja:** Klient widzi zagnieżdżony JSON, a baza trzyma płaskie, stałe klucze (`seo.title`, `comp:hero.title`). Opis schematu w JSON i OpenAPI powstają z tego samego miejsca.
- **Dlaczego:** Przy płaskich kluczach warstwy, konflikty i reguły zgód działają na poziomie pola także wewnątrz bloku. Zapis całego zagnieżdżonego obiektu by to zniszczył.
- **Koszt:** Każdy odczyt i zapis przechodzi przez tłumaczenie ([`projection.blood`](../projection.blood)), a bloki muszą mieć ID.

## ADR-017: Stan wydania z upływem czasu zmienia jedno miejsce

- **Decyzja:** Zasady wejścia i końca wydań są tylko w [`lifecycle.blood`](../lifecycle.blood), a zapisuje je tylko [`promoter.blood`](../promoter.blood). Robi to zegar serwera co sekundę, a zapis do encji najpierw rozlicza to, co zaległe. Odczyt dolicza zaległości sam. Koniec cofa tylko to, co wniosło wydanie. Łatka wydania jest zapisem intencji redaktora i nikt jej nie przelicza.
- **Dlaczego:** Wejście wydania nie może zależeć od tego, czy ktoś akurat zapisze encję, a historia, podgląd i odczyt na żywo muszą pokazywać to samo.
- **Koszt:**
  - Wejście wydania podnosi wersję encji, więc `If-Match` sprzed startu dostanie `409`.
  - Grupa wydań `Atomic` zatwierdzona po terminie startuje w chwili ostatniej zgody, nie wstecz.
  - Członkowie grupy `Atomic` wchodzą i kończą się jednym zapisem, więc jedna zajęta unikalna wartość wstrzymuje całą grupę. Między terminem a przebiegiem zegara (do sekundy) odczyt pokazuje grupę tak, jakby weszła.
  - Encja, której nie da się wprowadzić, nie zatrzymuje pozostałych ani startu serwera. Zegar próbuje ponownie, a serwer wypisuje przyczynę.

## ADR-018: Istnienie encji zmienia się jak każde pole

- **Decyzja:** Wydanie może encję wprowadzić, zmienić albo wycofać. Zwykłe wydanie nie przywraca wycofanej encji. Godziny działania to typ pola (`TimeRule`), a nie osobny mechanizm: rdzeń mówi, czy coś jest aktywne, i niczego nie ukrywa.
- **Dlaczego:** Grupy wydań, zgody, podgląd i cofnięcie działają wtedy tak samo dla nowej encji i dla zmiany pola. Wycofanie jest decyzją, więc nie może go odwrócić przypadkowa zmiana pola.
- **Koszt:** Koniec wydania, które wprowadziło encję, zabiera też późniejsze poprawki. Tabela stref czasowych jest w repozytorium i trzeba ją odświeżać.

## ADR-019: Jeden moduł zapisu

- **Decyzja:** Zapis przez HTTP to `open_write`, zmiana i `OpenWrite.commit` ([`writes.blood`](../writes.blood)). Handler nie woła `Storage.commit`. Zmiana, indeksy, audyt, zdarzenie i odpowiedź dla `X-Idempotency-Key` idą razem. Nowy stan encji składają tylko funkcje `stage_*`, wspólne dla pojedynczego zapisu, paczki i zegara. Bieżący czas podaje serwer, nigdy klient.
- **Dlaczego:** Gdy każda ścieżka składała zapis sama, wystarczyło pominąć jeden krok: hotfix przywracał wycofaną encję, a klucz idempotencji zapisywał się osobno od zmiany.
- **Koszt:** Równoległy zapis dostaje `409`, także dla szkiców i `MutableFast`.

## ADR-020: Model formalny sprawdza działające API

- **Decyzja:** Model opisuje to, co widzi czytelnik, inaczej niż liczy to silnik, i po każdej akcji jest porównywany z API HTTP. Każda zasada ma wersję modelu, w której jej brakuje, i test musi ją złapać.
- **Dlaczego:** Najgorsze błędy wydań wynikają z kolejności zdarzeń, której nikt nie wpisze w zwykły test. Poprzedni model sprawdzał kod, którego nic nie używało, więc niczego nie dowodził.
- **Koszt:** Zmiana zasad wydań zaczyna się od modelu. Świat w modelu jest mały (dwa wydania, jedna nakładka), dłuższe historie sprawdzają próby losowe. Model działa na bazie w pamięci, a serwer na dysku, więc te same losowe historie idą przez API na obu i każda odpowiedź musi być taka sama ([`storage_match_tests.blood`](../storage_match_tests.blood)). Równoległe zapisy i ważność cache nie mają modelu.

## ADR-021: Dane są spójne w całym planie, nie tylko w chwili zapisu

- **Decyzja:** Zapis odtwarza plan encji i sprawdza reguły w każdej przyszłej chwili ([`consistency.blood`](../consistency.blood)). O problemie dowiaduje się osoba, która zapisuje, zatwierdza albo cofa. Zegar niczego nie blokuje. Reguły i to, czy wolno zapisać mimo problemu, ustawia kolekcja, a paczka nie może ich pominąć.
- **Dlaczego:** Koniec wydania mógł pokazać dokument, którego nikt by nie zapisał. O północy nie ma kogo zapytać, a zatrzymanie końca zostawiłoby na żywo starą treść.
- **Koszt:** Klient obsługuje `422 inconsistent_plan` także przy zgodzie i cofnięciu, a zapis encji z planem czyta jej wydania i nakładki. Zmiana w scopie nadrzędnym nie sprawdza podrzędnych.

## ADR-022: Odnośnik zawsze prowadzi do istniejącej encji

- **Decyzja:** Zapis, który dodaje odnośnik do nieistniejącej encji, jest odrzucany. Sprawdza to jeden moduł na całym zatwierdzeniu, tuż przed zapisem. Dla wydań i nakładek brak encji jest kolejnym problemem planu (ADR-021). Tak samo oceniane jest zniknięcie encji: zaplanowane wycofanie sprawdza treść, która na nią wskazuje teraz albo ma wskazywać w przyszłości, i jest odrzucane w dniu planowania. Model tych zasad jest porównywany z API ([`references_verify_tests.blood`](../references_verify_tests.blood)).
- **Dlaczego:** Usuwanie już pilnowało odnośników, a zapis nie, więc literówka w ID trafiała na żywo. Sprawdzanie pojedynczych pól przy zapisie nie pozwoliłoby utworzyć naraz encji, które wskazują na siebie.
- **Koszt:** Dane trzeba tworzyć od wskazywanych encji albo w jednej paczce. Dwa równoległe żądania, z których jedno usuwa encję, a drugie dodaje do niej odnośnik, mogą się minąć; pokaże to `GET /v1/problems`. Wycofanie czyta plany wszystkich encji, które coś zaplanowały, bo indeks odnośników zna tylko treść na żywo.

## ADR-023: Po awarii dysku serwer sam wraca do zapisu

- **Decyzja:** Baza odrzuca zapisy po pierwszym nieudanym. Zanim serwer przyjmie następny zapis, odpowie na `/health` albo wykona krok zegara, sprawdza dysk małym plikiem i dopiero gdy się uda, otwiera bazę ponownie. Do tego czasu odczyt działa, a zapis dostaje `503`.
- **Dlaczego:** Wcześniej po zwolnieniu miejsca zapisy dalej się nie udawały aż do restartu, a `/health` odpowiadał `ok`, więc nikt się o tym nie dowiadywał. Ponowne otwarcie bez sprawdzenia dysku mogłoby zabrać także odczyt.
- **Koszt:** Ponowne otwarcie odtwarza dziennik i wstrzymuje na ten czas żądania. Zapis, który skończył się `500`, może się potem okazać zapisany, więc klient powtarza go z `X-Idempotency-Key`.

## ADR-024: Indeksy buduje się od nowa przy każdej zmianie schematu

- **Decyzja:** Baza trzyma skrót schematu, dla którego zbudowano indeksy. Gdy serwer startuje z innym, czyści wszystkie indeksy i buduje je z treści, zanim przyjmie żądanie ([`index_rebuild.blood`](../index_rebuild.blood)). Powtórzone wartości w polu `unique` zatrzymują start. Osobno zapisany jest numer formatu danych: nieznany numer też zatrzymuje start.
- **Dlaczego:** Włączenie `indexed` na istniejących danych dawało pustą listę bez ostrzeżenia. Budowanie od zera daje ten sam wynik co indeksowanie zapis po zapisie i nie wymaga zgadywania, która zmiana schematu ma znaczenie.
- **Koszt:** Start po zmianie schematu trwa tym dłużej, im więcej jest treści, także gdy zmiana nie dotyczyła indeksów (zmierzone: 4454 encje w około 0,1 s). Aplikacja, która nie używa `run_server`, musi sama wywołać `require_indexes` przed pierwszym żądaniem.

## ADR-025: Silnik jest biblioteką, a serwer osobnym programem

- **Decyzja:** Paczka `bd` nie ma `main`. Program z `main` to paczka [`server/`](../server/main.blood), która ustawia schemat i woła `bd.run_server` ([`serve.blood`](../serve.blood)).
- **Dlaczego:** Blood nie pozwala dodać do zależności paczki, której `main` dostaje dostęp do całego systemu. Dopóki silnik miał `main`, żaden inny projekt nie mógł go użyć.
- **Koszt:** Komendy są dłuższe (`blood run bd_server.main -- serve`), a w kodzie aplikacji nazwy silnika mają przedrostek `bd.`.

## ADR-026: Nowe core powstaje obok obecnego silnika

- **Decyzja:** Paczka [`core/`](../core/README.md) zaczyna od nowa: treść to drzewo JSON w Postgresie, a szkic, plan, cofnięcie i zmiana masowa to jeden rodzaj rzeczy, zestaw zmian. Obecny silnik zostaje bez zmian, dopóki nowe core go nie zastąpi. Decyzje z numerami do ADR-025 dotyczą obecnego.
- **Dlaczego:** Obecny model płaskich pól ma limit zagnieżdżenia, a koszt zapisu rośnie z wielkością treści. Osobne mechanizmy wydań, nakładek i wycofań trzeba było uzgadniać parami i tam powstawały błędy.
- **Koszt:** Przez pewien czas są dwa silniki o różnych API, bez przenoszenia danych między nimi. Nowe core wymaga Postgresa.

## ADR-027: Zmianę modelu opisują kroki, które przechodzą też przez plan i szkice

- **Decyzja:** Aplikacja podaje listę kroków w języku zmian masowych. Serwer przy starcie stosuje brakujące kroki do treści, planu, szkiców i cofnięć, a potem sprawdza wszystko według nowych reguł. Dzieje się to w jednej transakcji, a gdy coś nie pasuje, serwer nie startuje. Program ze starym modelem może potem tylko czytać.
- **Dlaczego:** Zmiana samej opublikowanej treści zepsułaby zaplanowane promocje i szkice, które mówią starymi nazwami. Obietnica, że zaplanowany krok zawsze się uda, musi obowiązywać także po zmianie modelu.
- **Koszt:** Zapisy czekają, aż zmiana się skończy, a czas rośnie z wielkością treści i planu. Próba (`BD_REHEARSE=1`) mierzy go wcześniej bez zatrzymywania nikogo.
