# 06. Trwały `Storage.Kv` (LSM+WAL), atomowe paczki i odtwarzanie po awarii zasilania

> **Uruchom:** `blood run -- example 06` *(lub `blood run -- example storage`)*  
> **Kod:** [`example_06_storage_cas_and_batch`](../../examples.blood#L375-L429)

---

## Problem z życia

Silnik danych może być superszybki w RAM, ale w korporacji i startupie musi przetrwać:
- **masowy import wsadowy** (wszystko albo nic — zero „pół-zaimportowanej” tabeli po błędzie),
- **nagły brak miejsca na dysku (`ENOSPC`)**,
- **utratę zasilania (power-loss crash)** bez uszkodzenia bazy ani utraty zatwierdzonych transakcji.

Jednocześnie architektura `service Storage` w Bloodzie pozwala podmienić backend (`Storage.Memory` w testach, `Storage.Kv` na dysku, a docelowo adapter pod PostgreSQL / MongoDB) bez zmiany ani jednej linii logiki domenowej.

---

## Co dzieje się krok po kroku

Ten przykład działa na wbudowanym symulatorze dysku Blooda (`SimDisk` + `SimFs`), więc testuje prawdziwy kod zapisu plików LSM+WAL bez zostawiania śmieci na dysku:

```mermaid
flowchart TD
    S1["Sesja 1: Storage.Kv('/ex06_kv_db')\n1. ingest_live_batch(20 produktow) -> 1 atomowy WriteBatch\n2. Symulacja ENOSPC (brak miejsca) -> StorageError, WAL nietkniety"]
    CR["std.sim.Disk.crash(2026)\nNagla utrata zasilania!"]
    S2["Sesja 2: Zimny restart Storage.Kv('/ex06_kv_db')\nOdtworzenie WAL -> prod:0..prod:19 odzyskane w 100%"]

    S1 --> CR --> S2
```

1. **Atomowy wsad 20 rekordów (`ingest_live_batch`):**
   - Zamiast 20 osobnych `fsync`, wszystkie 20 rewizji (`prod:0` .. `prod:19`) oraz ich wskaźniki Live trafiają do **jednego atomowego `kv.WriteBatch`** (w benchmarku dyskowym `--release`: **10 000 rewizji w 97 ms**, czyli ~102 tys. rev/s!).
2. **Wstrzyknięcie awarii dysku (`ENOSPC`):**
   - Przełączamy `SimDisk` w tryb pełnego dysku (`space: 1`) i próbujemy zapisać `prod:999`.
   - Silnik zwraca czysty błąd `KernelError.StorageError` i **nie psuje istniejącego WAL**.
3. **Twarda awaria zasilania (`SimDisk.crash`) i zimny restart:**
   - Zrywamy zasilanie symulowanego dysku, po czym otwieramy `Storage.Kv` w nowej sesji.
   - `Storage.Kv` odtwarza dziennik WAL i bezbłędnie odczytuje `prod:0` (`SKU-0`) oraz `prod:19` (`29.99`).

---

## Rzeczywisty wynik uruchomienia

```text
=== Example 06: Storage.Kv Atomic Batch + SimFs Crash Recovery ===
Ingested 20 revisions atomically in 1 WriteBatch
Simulated ENOSPC caught cleanly as StorageError: true
After simulated power-loss crash -> WAL replay recovered:
  prod:0  sku="SKU-0"
  prod:19 price=29.99
```

---

## Co ten przykład udowadnia

1. **Ta sama logika działa na `Storage.Memory` i na trwałym `Storage.Kv`:** dzięki efektom algebraicznym Blooda (`needs { Storage }`) zmiana bazy to jedno `provide { Storage.Kv(dir) }`.
2. **Atomowość paczek:** `commit_batch` pakuje CAS, rewizje, refy, usunięcia, inwalidację cache, idempotentność i audyt w jedną transakcję WAL.
3. **Deterministyczne testy awarii:** błędy dysku (`ENOSPC`, `crash`) są testowane w każdym przebiegu `blood test` (zobacz też test wykrywania manipulacji 1 bajtem na dysku w [`audit_tests.blood`](../../audit_tests.blood)).

---

## Gdzie szukać w kodzie

- Scenariusz: [`example_06_storage_cas_and_batch`](../../examples.blood#L375-L429)
- Definicja efektu `service Storage` i implementacje `Storage.Memory` / `Storage.Kv`: [`storage.blood`](../../storage.blood)
- Benchmark dyskowy 10 000 rewizji (`blood run --release -- bench-kv`): [`main.blood`](../../main.blood)

---

[← Poprzedni: 05. Schema-as-Code i 3 tryby](05-schema-and-modes.md) | [Spis przykładów](README.md) | [Następny: 07. ReleaseChain i reguły akceptacji →](07-release-chain.md)
