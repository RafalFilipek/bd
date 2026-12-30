# 07. Kilka wydań jednej oferty, reguły akceptacji (`ApprovalRule`), `PreviewToken` i cofnięcie po starcie

> **Uruchom:** `blood run -- example 07` *(lub `blood run -- example releases`)*  
> **Kod:** [`example_releases.blood`](../../example_releases.blood)

---

## Problem z życia

Na jednej ofercie rzadko czeka tylko jedna zmiana. Tu spotyka się ich pięć:

- dziś na żywo jest `price = 100.00` i `headline = "Fiber 1Gb"`,
- wydanie `may` (`t = 1000`) obniża cenę o 20%, a spadek o co najmniej 10% wymaga zgody **CFO**,
- wydanie `june` (`t = 2000`) zmienia nagłówek, co wymaga zgody **`editor_lead`**,
- nakładka `weekend` (`t = 500..1500`) dodaje tylko `badge = "WEEKEND"`,
- w międzyczasie ktoś dopisuje pilnie `promo_note`, a potem zmienia `headline`, czyli pole, które ustawia też `june`.

Na koniec, już po starcie `may`, trzeba je cofnąć tak, żeby pilne poprawki zostały.

---

## Co dzieje się krok po kroku

1. **Podpis dotyczy tego, co widać na podglądzie.** Podgląd wydania zwraca `PreviewToken`. Gdy ktoś zmieni `june` po otwarciu podglądu, zgoda ze starym tokenem dostaje `409`.
2. **Poprawka innego pola nie rusza zgód.** Po dopisaniu `promo_note` i dodaniu nakładki oba wydania są nadal zatwierdzone.
3. **Wydanie wchodzi samo.** O `t = 1050` czytelnik widzi nową cenę, plakietkę z nakładki i dopisaną notatkę.
4. **Poprawka tego samego pola to konflikt.** Zmiana `headline` zatrzymuje `june`. Redaktor mówi, co ma być (`resolve-conflict` z `seen_pred`, czyli wersją, którą widział), a `editor_lead` podpisuje jeszcze raz.
5. **Cofnięcie oddaje tylko to, co zmieniło wydanie.** `revoke` wydania `may` przywraca `price = 100.00`. Notatka i poprawiony nagłówek zostają, a `june` wchodzi w swoim czasie.

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 07: Releases, ApprovalRules, PreviewToken & rollback ===
t=27   june approved with the token from before its edit: 409
t=30   may waits for: cfo (token pt1:13105726150915384503)
t=110  still approved: may=true june=true
t=1050 headline="Fiber 1Gb" price="80.00" badge="WEEKEND" promo_note="No hidden costs"
t=1150 june collided on headline; approved again: false
t=1300 headline="Emergency Fiber" price="100.00" badge="WEEKEND" promo_note="No hidden costs"
t=2000 headline="Emergency Summer Fiber" price="100.00" promo_note="No hidden costs"
```

---

## Gdzie szukać w kodzie

- Reguły i `PreviewToken`: [`rules.blood`](../../rules.blood), walidatory treści: [`validators.blood`](../../validators.blood)
- Przebieg wydania: [`lifecycle.blood`](../../lifecycle.blood), odczyt w czasie: [`temporal.blood`](../../temporal.blood)
- Model formalny tych zasad: [`lifecycle_verify_tests.blood`](../../lifecycle_verify_tests.blood)

---

[← Poprzedni: 06. Storage.Kv i awaria](06-kv-storage-and-crash.md) | [Spis przykładów](README.md) | [Następny: 08. JSON Byte Skeletons →](08-json-skeletons.md)
