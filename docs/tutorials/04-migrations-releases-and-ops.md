# Tutorial 04: Migracje między środowiskami (`DEV → STAGE → PROD`), wydania i Ops

W tym tutorialu zobaczysz, jak na co dzień **migrować zmiany między środowiskami**, **kolejkować przyszłe wydania z regułami akceptacji** oraz **bezpiecznie utrzymywać `bd` na produkcji**.

---

## Krok 1: Migracje między środowiskami jako GitOps (`DEV → STAGE → PROD`)

W klasycznym Hybrisie migracja danych między środowiskami to ręczne wrzucanie plików ImpEx w konsoli (bez podglądu diffu i bez gwarancji, że na PROD ktoś nie zmienił tego samego rekordu).

W `bd` migracje danych mogą działać **dokładnie tak jak migracje kodu — przez Pull Request i CI/CD**:

```mermaid
flowchart LR
    GIT["Repozytorium migracji\nmigrations/2026-12-30-winter.tsv\n(lub .script)"]
    CI["CI na Pull Requescie\nPOST /v1/batch/plan na STAGE/PROD\n-> diff + 0 bledow + lista rol"]
    REV["Akceptacja w PR\n(Reviewer / CFO)"]
    CD["CD po merge\nPOST /v1/batch/apply\nX-Idempotency-Key: git-sha\nX-Expected-Plan-Hash: bp1:..."]

    GIT --> CI --> REV --> CD
```

### Etap A — Weryfikacja w CI na Pull Requescie (bez zapisu!)

Na każdym PR-ze pipeline wysyła plik migracji na `POST /v1/batch/plan` wobec docelowego środowiska:

```bash
RES=$(curl -sS -w "\n%{http_code}" -X POST \
  "${TARGET_BD_URL}/v1/batch/plan?format=tsv&scope=PL&collection=shipping_zones" \
  -H "X-Role: Reviewer" \
  --data-binary @migrations/2026-12-30-winter.tsv)

HTTP_CODE=$(echo "$RES" | tail -n1)
BODY=$(echo "$RES" | sed '$d')

if [ "$HTTP_CODE" != "200" ]; then
  echo "Migracja odrzucona (HTTP $HTTP_CODE):"
  echo "$BODY" | jq '.problems'
  exit 1
fi

echo "Plan OK! plan_hash=$(echo "$BODY" | jq -r '.plan_hash')"
echo "$BODY" | jq '{summary_create, summary_update, summary_delete, warnings}'
```

**Co daje ten krok?**
- Jeśli w pliku migracji jest literówka nazwy kolumny, błędny typ, wisząca referencja `@ref` albo nakładający się przedział — **CI failuje zanim PR zostanie zmergowany**, podając dokładny numer wiersza i kolumny.
- Reviewer w PR widzi dokładnie, ile rekordów zostanie utworzonych/zmienionych/usuniętych oraz czy zadziałały reguły `ApprovalRule`.

### Etap B — Idempotentne wdrożenie w CD (`POST /v1/batch/apply`)

Po merge'u pipeline CD aplikuje ten sam plik, używając **deterministycznego klucza idempotentności** (np. nazwy pliku + SHA commita) i `X-Expected-Plan-Hash` z etapu planowania:

```bash
curl -fS -X POST \
  "${TARGET_BD_URL}/v1/batch/apply?format=tsv&scope=PL&collection=shipping_zones" \
  -H "X-Role: Reviewer" \
  -H "X-Actor-Idp: ci-oidc" \
  -H "X-Actor-Sub: github-actions-deploy" \
  -H "X-Actor-Kind: service" \
  -H "X-Channel: ci-cd" \
  -H "X-Ticket-Ref: PR-412" \
  -H "X-Idempotency-Key: mig-2026-12-30-winter-v1" \
  -H "X-Expected-Plan-Hash: ${EXPECTED_PLAN_HASH}" \
  --data-binary @migrations/2026-12-30-winter.tsv
```

- **Retry w CD jest w 100% bezpieczny:** powtórzone uruchomienie joba z tym samym `X-Idempotency-Key` zwraca `"replayed": true` i nie dubluje rewizji.
- **Ktoś zmienił produkcję w międzyczasie?** `X-Expected-Plan-Hash` + CAS natychmiast zatrzyma wdrożenie kodem `409 Conflict`, zamiast po cichu nadpisać hotfix.
- **Pełny ślad audytowy:** dokładna treść zmergowanego pliku migracji zostaje automatycznie zarchiwizowana pod `GET /v1/audit/payload/batch:mig-2026-12-30-winter-v1`.

---

## Krok 2: Planowanie zmian na przyszłość

Kolejne zmiany jednej encji to osobne wydania. Każde ma swój termin i swoje zgody. Serwer musi mieć schemat encji (`ApiConfig.schema`, konfiguracja w [tutorialu 05](05-build-a-cms-with-ui.md)), a w tym przykładzie także regułę, że spadek ceny podpisuje `cfo`. Terminy to sekundy uniksowe, tutaj skrócone dla czytelności:

```bash
# Obniżka od t=1000
curl -sS -X POST "http://127.0.0.1:8080/v1/entities/offer:main/releases?scope=PL" -H "X-Role: Editor" \
  -d '{"release_id":"may","effective_at":1000,"patch":{"price":"80.00"}}'

# Podgląd: co się zmieni, kto musi podpisać i token do zgody
curl -sS "http://127.0.0.1:8080/v1/entities/offer:main/releases/may/preview?scope=PL" -H "X-Role: Editor"

# Zgoda dokładnie na to, co było na podglądzie
curl -sS -X POST "http://127.0.0.1:8080/v1/entities/offer:main/releases/may/approve?scope=PL" -H "X-Roles: cfo" \
  -d '{"role":"cfo","token":"pt1:..."}'

# Oferta tak, jak będzie wyglądała o t=1200
curl -sS "http://127.0.0.1:8080/v1/entities/offer:main?scope=PL&as_of=1200" -H "X-Role: Editor"
```

`Cache-Control: max-age` odpowiedzi na żywo kończy się z chwilą następnej zaplanowanej zmiany. Cały przebieg z konfliktem i cofnięciem pokazuje [przykład 07](../examples/07-releases-and-rules.md).

---

### Kampania na wielu encjach

`serve` sam wprowadza i kończy zaplanowane wydania co sekundę, więc nie potrzebujesz do tego crona.

```bash
# Kampania z początkiem i końcem
curl -sS -X POST "http://127.0.0.1:8080/v1/campaigns" -H "X-Role: Editor" \
  -d '{"campaign_id":"summer","name":"Lato","effective_at":2000,"effective_until":3000,"policy":"Atomic"}'

# Zmiana nagłówka jako część kampanii
curl -sS -X POST "http://127.0.0.1:8080/v1/entities/page:home/releases" -H "X-Role: Editor" \
  -d '{"campaign_id":"summer","release_id":"summer_page","patch":{"headline":"Lato"}}'

# Cała strona tak, jak będzie wyglądała w kampanii, jeszcze przed akceptacją
curl -sS "http://127.0.0.1:8080/v1/rendered/page:home?campaign=summer" -H "X-Role: Editor"

# Przesunięcie całej kampanii i usunięcie jej końca
curl -sS -X PATCH "http://127.0.0.1:8080/v1/campaigns/summer" -H "X-Role: Editor" \
  -d '{"effective_at":2500,"effective_until":null}'
```

Zasady końca, przesuwania i odwołania: [`CONCEPTS.md`, sekcja 12](../CONCEPTS.md).

---

## Krok 3: Checklista produkcyjna i bezpieczeństwo (Ops)

Przed wrzuceniem `bd` na produkcję przejdź przez poniższą checklistę:

1. **Tryb kompilacji i uruchomienia:**
   - Zawsze buduj binarkę w trybie `--release` (`-O3`).
   - Uruchamiaj na trwałym `Storage.Kv` (katalog na szybkim SSD/NVMe z włączonym `fsync`), nigdy `Storage.Memory`.
2. **Sieć i bramka (uwaga na status pre-alpha Blood `0.0.26`):**
   - `bd` nasłuchuje **wyłącznie na prywatnym interfejsie (`127.0.0.1` / sieć wewnętrzna)**.
   - Terminacja TLS, weryfikacja tokenów OIDC/JWT oraz rate-limiting stoją na dojrzałej bramce (Caddy / Envoy / NGINX / ALB) — nie polegaj na nieaudytowanym `pkg/tls` Blooda.
   - Uruchamiaj warstwę HTTP w trybie **`IdentityMode.Strict`** (`401` bez nagłówków z bramki) i upewnij się, że bramka strippuje wszystkie nagłówki `X-Actor-*`, `X-On-Behalf-*`, `X-Role` przychodzące od klienta.
3. **Healthcheck i monitoring:**
   - Liveness / readiness probe: `GET /health` (`200 OK`).
   - Okresowy job weryfikacji integralności audytu: `GET /v1/audit?verify=true` (jako konto serwisowe `Reviewer`/`Admin`) — sprawdzaj `chain_valid == true` i **kotwicz `head_hash` co godzinę w zewnętrznym WORM / SIEM** (np. S3 Object Lock / Cloud Logging), żeby nawet pełny dostęp `root` do dysku nie pozwolił na podmianę historii audytu.
4. **Backup `Storage.Kv`:**
   - Ponieważ `Storage.Kv` korzysta z LSM+WAL (katalog `./cms_data`), wykonuj spójne snapshoty wolumenu (LVM / ZFS / EBS Snapshot) lub zatrzymuj zapisy na moment kopii katalogu i weryfikuj odtworzony backup komendą `GET /v1/audit?verify=true`.
5. **Bramka jakości przed każdym wydaniem Twoich profili Schema-as-Code:**
   ```bash
   blood check && blood lint && blood test
   ```
   Twoje schematy (`SchemaRegistry`), profile (`BatchProfile`) i reguły akceptacji (`ApprovalRule`) są zwykłym kodem w Bloodzie — kompilator, linter i testy weryfikują je **zanim cokolwiek trafi na serwer**.

---

[← Poprzedni: Tutorial 03. System zgód RODO i OIDC](03-consent-system-oidc-and-audit.md) | [Spis tutoriali](README.md) | [Przykłady (`docs/examples/`)](../examples/README.md)
