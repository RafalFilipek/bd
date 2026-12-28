# 10. Audyt Enterprise, podwójna tożsamość (`actor` + `on_behalf_of`) i łańcuch hashy

> **Uruchom:** `blood run -- example 10` *(lub `blood run -- example audit`)*  
> **Kod:** [`example_10_enterprise_audit_and_delegated_identity`](../../examples.blood#L785-L836)

---

## Problem z życia

Dział bezpieczeństwa (CMS) oraz dział compliance / RODO (system zgód) zadają twarde pytania:
1. **W CMS:** *kto zmienił treść, kto zlecił ją do publikacji, z jakiego biletu/kanału, i czy ktoś próbował ominąć uprawnienia?*
2. **W systemie zgód (najtrudniejszy przypadek!):**
   - **Dzień 1:** klient sam loguje się przez WWW i wyraża zgodę marketingową SMS (na dokładnej treści regulaminu v3).
   - **Dzień 2:** klient dzwoni na infolinię, a **konsultant BOK w jego imieniu** odznacza zgodę, podając ID nagrania rozmowy.
   - **Po roku (kontrola UODO / wniosek DSAR):** musisz jednym zapytaniem pokazać spójną historię klienta z **powiązaniem do firmowego systemu Identity (IdP / CIAM)** — nawet jeśli pracownik BOK odszedł z firmy lub zmienił nazwisko — oraz **udowodnić matematycznie, że nikt nie grzebał w logach na dysku**.

`bd` rozwiązuje to generycznie — **bez zaszywania tabel użytkowników ani modelu zgód w rdzeniu**.

---

## Co dzieje się krok po kroku

Scenariusz startuje w trybie produkcyjnym **`BdApi(ApiConfig.strict(1500))`**, który bez zweryfikowanych nagłówków tożsamości z bramki OIDC/API Gateway (`X-Actor-Idp` + `X-Actor-Sub`) odrzuca każdy zapis kodem **`401 Unauthorized`**.

```mermaid
sequenceDiagram
    participant Legal as Dzial Prawny (corp-oidc:emp-legal-3)
    participant Cust as Klient WWW (ciam:cust-7781)
    participant BOK as Konsultant BOK (corp-oidc:emp-402)
    participant BD as bd (BdApi strict + AuditLog)

    Legal->>BD: 1. commit_rev_audited("legal:marketing-sms") -> rev #1 (ticket LEG-2026-03)
    Cust->>BD: 2. Dzien 1: POST /v1/ledger/consent:cust-7781\nactor=ciam:cust-7781 | content_rev_ref=#1 | marketing_sms=true
    BOK->>BD: 3. Dzien 2: POST /v1/ledger/consent:cust-7781\nactor=corp-oidc:emp-402 | on_behalf_of=ciam:cust-7781\nticket=call-rec:20261229-99182 | marketing_sms=false
    Note over BD: Kazdy zapis atomowo dopisuje zapieczetowany AuditEvent<br/>(prev_hash -> event_hash) w tym samym WriteBatch!
    BD-->>Legal: 4. GET /v1/audit?principal_sub=cust-7781&verify=true\n-> Oba zdarzenia + chain_valid=true
```

### Jak wygląda wiązanie z zewnętrznym Identity (`PrincipalRef`)

Zamiast trzymać konta w `bd`, każde zdarzenie zapisuje dwa niezależne bloki tożsamości:

| Zdarzenie | `actor` *(kto kliknął)* | `on_behalf_of` *(w czyim imieniu)* | `auth_context` & `channel` | Dowód i wersja treści |
| :--- | :--- | :--- | :--- | :--- |
| **0. Cena live (`MutableFast`)** | `audit: AuditPolicy.AllWrites` w `CollectionSchema` | *(brak)* | `internal` | Świadomy audyt krytycznej kolekcji `MutableFast` |
| **1. Regulamin v3 (`Versioned`)** | `corp-oidc:emp-legal-3` („Katarzyna Legal”, `human`) | *(brak)* | `oidc:jwt:mfa`, `cms-ui` | `ticket_ref: "LEG-2026-03"`, tworzy `rev #1` |
| **2. Dzień 1 — zgoda klienta** | `ciam:cust-7781` („Klient #7781”, `customer`) | *(brak)* | `ciam:oidc:sms-mfa`, `self-service-web` | `content_rev_ref: #1`, `marketing_sms: true` |
| **3. Dzień 2 — wycofanie przez BOK** | `corp-oidc:emp-402` („Marek Nowak (BOK)”, `human`) | **`ciam:cust-7781`** („Klient #7781”, `customer`) | `corp-oidc:mfa+voice-otp`, `call-center` | `ticket_ref: "call-rec:20261229-99182"`, `content_rev_ref: #1`, `marketing_sms: false` |

### Zapytanie DSAR / Security jednym strzałem

```http
GET /v1/audit?principal_sub=cust-7781&verify=true
X-Role: Admin
```

- Parametr `principal_sub=cust-7781` szuka jednocześnie po `actor.subject` **oraz** po `on_behalf_of.subject` — zwraca oba zdarzenia chronologicznie.
- Parametr `verify=true` przelicza cały łańcuch hashy `prev_hash -> event_hash` (`ae1:...`) i zwraca `chain_valid: true` oraz aktualny `head_hash` (do ewentualnego kotwiczenia w zewnętrznym SIEM / WORM).
- Dostęp do `/v1/audit` i `/v1/audit/payload/{id}` (zarchiwizowane surowe pliki TSV/skrypty z Batch) mają wyłącznie `Reviewer` i `Admin` (`Viewer`/`Editor` dostają `403`, a odmowa sama trafia do audytu jako `outcome: "denied"`!).

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 10: Enterprise Audit Trail, Dual Identity & Hash-Chain Verification ===
Day 1 self-service grant (ciam:cust-7781, legal rev=#1): status=201
Day 2 call-center revoke (actor=corp-oidc:emp-402, on_behalf_of=ciam:cust-7781, call-rec:20261229-99182): status=201
GET /v1/audit?principal_sub=cust-7781&verify=true: status=200, chain_valid=true, events=4, head=ae1:1112019537441607970
```

---

## Co ten przykład udowadnia

1. **Spójność z firmowym IdP/CIAM bez kopiowania użytkowników:** niemutowalne `(idp, subject)` nigdy nie rozjeżdża się po zmianie nazwiska ani dezaktywacji konta, a snapshot `display` zostaje czytelny po latach.
2. **Pełna atomowość i odporność na manipulację:** w [`audit_tests.blood`](../../audit_tests.blood) osobny test na prawdziwym `Storage.Kv` + `SimFs` symuluje awarię zasilania, a następnie **podmienia 1 bajt w pliku na dysku** i udowadnia, że `verify_audit_chain()` natychmiast wykrywa naruszenie integralności.
3. **Fail-closed na bramce HTTP:** `BdApi(ApiConfig.strict(...))` blokuje anonimowe zapisy (`401`), odrzuca niespójną delegację bez `X-On-Behalf-Idp` (`400`) i zapisuje każdą odmowę w dzienniku audytowym.

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_10_enterprise_audit_and_delegated_identity`](../../examples.blood#L785-L836)
- `PrincipalRef`, `AuditContext`, `AuditEvent`, `verify_audit_chain`, `query_audit`: [`audit.blood`](../../audit.blood)
- Atomowe zapisy `commit_batch` i `append_ledger_audited`: [`storage.blood`](../../storage.blood)
- `BdApi`, `ApiConfig.strict`, `POST /v1/ledger/{id}`, `GET /v1/audit`, `GET /v1/audit/payload/{id}`: [`api_http.blood`](../../api_http.blood)
- Testy `401`, archiwizacji TSV i wykrywania manipulacji 1 bajtem na dysku: [`audit_tests.blood`](../../audit_tests.blood)
- Decyzja architektoniczna: [`ADR-014`](../DECISIONS.md)

---

[← Poprzedni: 09. Headless Batch / ImpEx](09-batch-impex.md) | [Spis przykładów](README.md)
