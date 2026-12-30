# 13. Cykl życia kampanii na własnym schemacie

> **Uruchom:** `blood run -- example 13` *(lub `blood run -- example campaign`)*  
> **Kod:** [`example_13_campaign_lifecycle`](../../example_campaign.blood#L108-L151)

---

## Problem z życia

Letnia promocja zmienia nagłówek strony głównej i cenę oferty. Obie zmiany mają wejść razem, zniknąć razem po końcu promocji, a redakcja chce zobaczyć całą stronę, zanim dyrektor finansowy zaakceptuje cenę. Potem ktoś przesuwa start, a inną kampanię trzeba odwołać, gdy już działa.

---

## Najpierw schemat

Schemat to lista Twoich kolekcji i ich pól. Bez niego serwer odmawia zapisu z błędem `no_schema`. Przykład ma dwie kolekcje ([`ex13_schema`](../../example_campaign.blood#L28-L61)):

| Kolekcja | Pola |
| :--- | :--- |
| `offer` | `name` (tekst), `price` (kwota) |
| `page` | `headline` (tekst), `theme` (wygląd strony, opcjonalny), `offer` (odnośnik do oferty) |

Schemat i reguła „zmianę ceny akceptuje `cfo`” trafiają do serwera przez `ApiConfig` (`ex13_config`). We własnym serwerze ustawiasz to samo pole `schema` w konfiguracji, którą [`main.blood`](../../main.blood) przekazuje do `serve`.

---

## Co dzieje się krok po kroku

1. **Kampania od–do:** `POST /v1/campaigns` z `effective_at: 2000` i `effective_until: 3000`, potem po jednym `POST /v1/entities/{id}/releases` z `campaign_id` dla strony i oferty.
2. **Podgląd przed akceptacją:** `GET /v1/rendered/page:home?campaign=summer` pokazuje nowy nagłówek i nową cenę, choć cena czeka na `cfo`. Strona na żywo się nie zmienia.
3. **Przesunięcie:** `cfo` akceptuje cenę, a redaktor jednym `PATCH /v1/campaigns/summer` przesuwa całość na 2500–3500. Akceptacja zostaje ważna.
4. **Start i koniec:** o 2000 nic się nie dzieje, o 2500 wchodzą obie zmiany, o 3500 obie znikają. W prawdziwym serwerze `serve` sprawdza to co sekundę, tutaj przykład sam przestawia zegar.
5. **Odwołanie w trakcie:** redaktor dostaje `403`, a `admin` cofa działającą kampanię `flash` i wraca poprzedni nagłówek.

---

## Pokaz w przeglądarce

```bash
blood run -- campaign-demo 8080
```

Otwórz `http://127.0.0.1:8080`. To ten sam schemat na prawdziwym zegarze: po lewej strona, którą widzi klient, po prawej przyciski redaktora, dyrektora finansowego i administratora, pod spodem oś czasu z suwakiem, historia i lista wywołań API. Dane są tylko w pamięci, więc ponowne uruchomienie zaczyna pokaz od nowa.

Scenariusz na kilka minut:

1. **Zaplanuj kampanię**, potem **Podgląd kampanii**. Podgląd pokazuje całą stronę, a na żywo nic się nie zmienia.
2. Przesuń suwak w środek kampanii. Strona się nie zmieni, bo cena czeka na akceptację, a kampania wchodzi w całości albo wcale.
3. **Zaakceptuj cenę** i przesuń suwak przez początek i koniec kampanii.
4. **Zacznij za 5 s** i wróć do **Na żywo**. Kampania wejdzie sama.
5. **Popraw literówkę** w nazwie oferty, a potem **Odwołaj kampanię**. Kampania znika, poprawka zostaje.

Strona pokazu ([`examples/campaign-demo/index.html`](../../examples/campaign-demo/index.html)) to zwykły klient API, bez frameworka i budowania.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 13: Campaign lifecycle (schema, preview, move, end, revoke) ===
t=1000 live:             headline="Welcome" price=60.00
t=1000 ?campaign=summer: headline="Summer sale" price=45.00
t=1200 PATCH campaign:   {"campaign_id":"summer","name":"Summer","effective_at":2500,"effective_until":3500,"status":"open","rescheduled_releases":2}
t=2000 promoted=0:       headline="Welcome" price=60.00
t=2500 promoted=2:       headline="Summer sale" price=45.00
t=3500 promoted=2:       headline="Welcome" price=60.00
t=4000 flash is live:    headline="Flash sale" price=60.00
t=4100 revoke by admin:  {"campaign_id":"flash","status":"revoked","revoked_releases":0,"rolled_back_releases":1,"collisions":[]}
t=4100 after revoke:     headline="Welcome" price=60.00
```

---

## Gdzie szukać w kodzie

- Stan wydań i zegar: [`lifecycle.blood`](../../lifecycle.blood)
- Endpointy kampanii: [`api_campaigns.blood`](../../api_campaigns.blood)
- Zasady końca, przesuwania i odwołania: [`CONCEPTS.md`, sekcja 12](../CONCEPTS.md), [`ADR-017`](../DECISIONS.md)
- Przypadki brzegowe: [`campaign_lifecycle_tests.blood`](../../campaign_lifecycle_tests.blood)

---

[← Poprzedni: 10. Audyt i Tożsamość](10-audit-and-identity.md) | [Spis przykładów](README.md)
