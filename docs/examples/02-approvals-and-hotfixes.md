# 02. Akceptacje, cofnięcia, draft na zaakceptowanej wersji i hotfix (`CAS` + `merge3`)

> **Uruchom:** `blood run -- example 02` *(lub `blood run -- example workflow`)*  
> **Kod:** [`example_02_workflow_and_merge`](../../examples.blood#L76-L136)

---

## Problem z życia

W dużych zespołach codziennością są cztery zderzające się sytuacje:
1. Wersja `R2` ma już komplet podpisów (np. 2/2 akceptacje) i czeka na piątkową publikację, ale jeden z recenzentów nagle zauważa błąd VAT i **cofa swój podpis**.
2. Ktoś inny chce już przygotować kolejną kampanię (`R3`) **bazującą na zatwierdzonej, ale jeszcze nieopublikowanej `R2`** — nie może zepsuć `R2`, ani „odziedziczyć za darmo” jej akceptacji.
3. W międzyczasie na produkcji pojawia się literówka i zespół ops robi **pilny hotfix (`H1`) bezpośrednio na Live**.
4. Kiedy w piątek ktoś klika „Opublikuj `R2`”, system musi **zablokować ślepe nadpisanie hotfixa** i dokładnie rozstrzygnąć: czy zmiany można scalić automatycznie, czy kolidują na tym samym polu.

---

## Co dzieje się krok po kroku

```mermaid
flowchart LR
    R1["R1 (Live)\nheadline='Spring Offers'\nrow:pro.price=199.00"]
    R2["R2 (Approved 2/2, zamrozone)\nrow:pro.price=229.00"]
    R3["R3 (Draft na R2, 0/2)\nrow:pro.cta='Summer Deal'"]
    H1["H1 (Hotfix na Live)\nheadline='Spring Offers 2027'"]
    H2["H2 (Hotfix na Live)\nrow:pro.price=189.00"]

    R1 --> R2
    R2 --> R3
    R1 --> H1
    H1 --> H2
```

1. **Polityka akceptacji:** dla `offer:q2` ustawiamy `ApprovalPolicy.strict(2, 0)` — normalna publikacja wymaga **2 podpisów** (`Role.Reviewer`), a awaryjny hotfix przez `Role.HotfixPublisher` może przejść od razu (`0` dodatkowych podpisów).
2. **Publikacja bazy `R1`:** `alice` tworzy `R1`, `rev_anna` i `rev_marek` podpisują, `publish_live_cas` publikuje `R1` na Live.
3. **Cofnięcie akceptacji (revoke):** `bob` tworzy `R2` (zmiana `row:pro.price` → `229.00`). Po 2 podpisach `rev_marek` wywołuje `revoke_rev("check VAT")`:
   - próba publikacji `R2` **natychmiast kończy się błędem `InsufficientApprovals`**,
   - po sprawdzeniu VAT `rev_marek` ponownie podpisuje `R2` → `R2` wraca do stanu `2/2` (zamrożone).
4. **Draft `R3` na zamrożonej `R2`:** `carol` tworzy `R3` z `parent = Some(R2)` dodając `row:pro.cta = "Summer Deal"`.
   - `R2` pozostaje nietknięte (`2/2` podpisy),
   - `R3` startuje z czystym licznikiem **`0/2` podpisów** (nowa rewizja nie dziedziczy cudzych podpisów!).
5. **Hotfix `H1` + ochrona CAS:** `ops` publikuje hotfix literówki w `headline` (`H1` → Live). Próba opublikowania `R2` z nieaktualnym oczekiwaniem `expected = R1` (`publish_live_cas`) zostaje **odrzucona błędem `CasConflict`** — hotfix nie zginie.
6. **3-way merge na poziomie pojedynczych pól (`merge3`):**
   - `merge3(base=R1, live=H1, target=R2)` → **`Clean`** (hotfix zmienił `headline`, a `R2` zmieniło `row:pro.price`).
   - Gdy pojawia się drugi hotfix `H2` zmieniający to samo pole `row:pro.price = 189.00`, `merge3(base=R1, live=H2, target=R2)` → **`Conflict` dokładnie na polu `row:pro.price`** (z wartościami base/live/target dla UI).

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 02: Approvals, Revoke, Draft-on-Approved, Hotfix & CAS ===
Publish blocked immediately after revoke: true
Frozen R2 approvals=2/2 vs branched draft R3 approvals=0/2
Stale CAS publish rejected after hotfix:  true
3-way merge (headline hotfix vs price R2): clean=true
3-way merge (price hotfix vs price R2):    conflict_field='row:pro.price'
```

---

## Co ten przykład udowadnia

- **Nie potrzebujesz ciężkiego „Stagingu”:** wersjonowanie działa jak lekki Git na polach dokumentu.
- **Cofnięcie akceptacji działa natychmiast** (również dla zaplanowanych publikacji — sprawdza to także przykład 07 i weryfikacja modelu).
- **Hotfix nigdy nie zostaje po cichu skasowany** — `publish_live_cas` wymusza jawne sprawdzenie `expected_live` i automatyczny LCA `merge3`.

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_02_workflow_and_merge`](../../examples.blood#L76-L136)
- `approve_rev`, `revoke_rev`, `publish_live_cas`, `publish_hotfix`, `merge3`: [`engine.blood`](../../engine.blood)
- Formalna weryfikacja stanu akceptacji i wydań (model checking): [`chain_verify_tests.blood`](../../chain_verify_tests.blood)

---

[← Poprzedni: 01. Warstwy](01-layered-overlays.md) | [Spis przykładów](README.md) | [Następny: 03. Podgląd w przyszłości →](03-time-travel-preview.md)
