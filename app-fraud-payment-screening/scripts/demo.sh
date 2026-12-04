#!/usr/bin/env bash
# Starts the API on a fresh SQLite file with 500 synthetic customers and walks through one scam and one review.
# Demo keys only: they exist in this script's environment and nowhere else.
set -euo pipefail
cd "$(dirname "$0")/.."
hash() { printf "%s" "$1" | shasum -a 256 | cut -d' ' -f1; }
export Auth__Staff__web__KeySha256=$(hash web-demo-key) Auth__Staff__web__Roles__0=channel
export Auth__Staff__amara__KeySha256=$(hash amara-demo-key) Auth__Staff__amara__Roles__0=analyst
export Auth__Staff__callum__KeySha256=$(hash callum-demo-key) Auth__Staff__callum__Roles__0=senior
DB="${TMPDIR:-/tmp}/screening-demo.db"
rm -f "$DB" "$DB-wal" "$DB-shm"
export ConnectionStrings__Screening="Data Source=$DB" ASPNETCORE_URLS=http://127.0.0.1:5187 Logging__LogLevel__Default=Warning
dotnet run -c Release --project src/Screening.Api > "${TMPDIR:-/tmp}/screening-demo.log" 2>&1 &
API=$!
trap 'kill $API 2>/dev/null' EXIT
for _ in $(seq 1 90); do curl -sf http://127.0.0.1:5187/health >/dev/null && break; sleep 1; done

URL=http://127.0.0.1:5187
post() { curl -s -X POST "$URL$2" -H "X-Api-Key: $1" -H "Content-Type: application/json" -H "Idempotency-Key: ${4:-$RANDOM$RANDOM}" -d "$3"; echo; }

# Customer 7's usual payee and the seeded directory, straight from the database the API just created.
read -r SORT ACC KIND NAME < <(sqlite3 -separator ' ' "$DB" "select PayeeSortCode, PayeeAccountNumber, PayeeKind, PayeeName from Payments where CustomerId = 7 group by PayeeAccountNumber order by count(*) desc limit 1")
read -r MSORT MACC < <(sqlite3 -separator ' ' "$DB" "select SortCode, AccountNumber from Directory where HolderName not like '%Ltd' and SortCode <> '401276' order by Id desc limit 1")

echo "## 1. Usual payment to a payee customer 7 pays often"
post web-demo-key /payments "{\"customerId\":7,\"sortCode\":\"$SORT\",\"accountNumber\":\"$ACC\",\"payeeName\":\"$NAME\",\"payeeKind\":\"$KIND\",\"amount\":45.00,\"reference\":\"DINNER\",\"channel\":\"Mobile\",\"newDevice\":false}"
echo "## 2. Confirmation of Payee with an initial"
post web-demo-key /cop/check "{\"sortCode\":\"$SORT\",\"accountNumber\":\"$ACC\",\"name\":\"${NAME:0:1} ${NAME#* }\",\"kind\":\"$KIND\"}"
echo "## 3. 'Move your money to a safe account in your own name'"
OUT=$(post web-demo-key /payments "{\"customerId\":7,\"sortCode\":\"$MSORT\",\"accountNumber\":\"$MACC\",\"payeeName\":\"Margaret Price\",\"payeeKind\":\"Personal\",\"amount\":9400.00,\"reference\":\"SAFE ACCOUNT\",\"channel\":\"Web\",\"newDevice\":true}" demo-safe-1)
echo "$OUT"
echo "## 4. The channel retries with the same Idempotency-Key"
post web-demo-key /payments "{\"customerId\":7,\"sortCode\":\"$MSORT\",\"accountNumber\":\"$MACC\",\"payeeName\":\"Margaret Price\",\"payeeKind\":\"Personal\",\"amount\":9400.00,\"reference\":\"SAFE ACCOUNT\",\"channel\":\"Web\",\"newDevice\":true}" demo-safe-1 | cut -c1-120
CASE=$(echo "$OUT" | sed -E 's/.*"caseId":([0-9]+).*/\1/')
echo "## 5. Analyst proposes confirming fraud; the same analyst cannot approve"
post amara-demo-key "/cases/$CASE/assign" '{"version":0}' >/dev/null
post amara-demo-key "/cases/$CASE/propose" '{"version":1,"action":"ConfirmFraud","note":"Customer called: told by caller claiming to be bank security"}' >/dev/null
curl -s -o /dev/null -w "approve as analyst -> HTTP %{http_code}\n" -X POST "$URL/cases/$CASE/approve" -H "X-Api-Key: amara-demo-key" -H "Content-Type: application/json" -d '{"version":2}'
echo "## 6. A senior approves"
post callum-demo-key "/cases/$CASE/approve" '{"version":2}' | sed -E 's/"signals":\[[^]]*\]/"signals":[...]/'
echo "## 7. Another customer now tries to pay the same account"
post web-demo-key /payments "{\"customerId\":12,\"sortCode\":\"$MSORT\",\"accountNumber\":\"$MACC\",\"payeeName\":\"Margaret Price\",\"payeeKind\":\"Personal\",\"amount\":60.00,\"reference\":\"TICKETS\",\"channel\":\"Mobile\",\"newDevice\":false}"
echo "## 8. Summary"
curl -s "$URL/reports/summary" -H "X-Api-Key: amara-demo-key"; echo
