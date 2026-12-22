#!/usr/bin/env bash
# What one rolled-back transaction can't show: sessions fighting over the same film. Expects PG*
# variables for a migrated database. Exits non-zero if anything was sold twice.
set -euo pipefail
cd "$(dirname "$0")/.."
q() { psql -X -q -t -A -v ON_ERROR_STOP=1 "$@"; }

film=$(q -c "insert into work (kind, title, released) values ('film', 'Contested', 2025)
             returning work_id")
q -c "insert into licensor (licensor_name) values ('Race') on conflict do nothing"
q -c "insert into acquisition (licensor_id, work_id, territory_id, media_id, period)
      select min(licensor_id), $film, territory_id_of('WORLD'), media_id_of('ALLMEDIA'),
             '[2025-01-01,2040-01-01)' from licensor"

# Eight buyers, five rounds. Each wants pay television in an overlapping region for the same year,
# so at most one per round can win.
buyer() {
    for round in 1 2 3 4 5; do
        case $(($1 % 4)) in
            0) place=EUROPE ;; 1) place=NORDICS ;; 2) place=SE ;; *) place=WORLD ;;
        esac
        q -c "do \$\$ begin perform sign_deal(create_deal(1, 'EUROPE', '[{\"work\": $film,
              \"territory\": \"$place\", \"media\": \"PAYTV\", \"from\": \"$((2025 + round))-01-01\",
              \"to\": \"$((2026 + round))-01-01\", \"exclusive\": true}]'));
              exception when exclusion_violation then null; end \$\$" || echo "unexpected failure"
    done
}
pids=()
for n in 1 2 3 4 5 6 7 8; do buyer "$n" & pids+=("$!"); done
for pid in "${pids[@]}"; do wait "$pid"; done
won=$(q -c "select count(distinct deal_id) from claim
            where work_id = $film and country_id = territory_id_of('SE')")

# Forty lapsed holds, four sweepers. Every hold must be swept exactly once.
q -c "do \$\$ begin
          for i in 0 .. 39 loop
              perform offer_deal(create_deal(2, 'UK', jsonb_build_array(jsonb_build_object(
                  'work', $film, 'territory', 'GB', 'media', 'AIRLINE',
                  'from', date '2026-01-01' + i * 30, 'to', date '2026-01-31' + i * 30,
                  'exclusive', true))), 1, '2025-01-01');
          end loop; end \$\$"
counts=$(mktemp)
pids=()
for _ in 1 2 3 4; do
    (while n=$(q -c "select expire_holds('2025-06-01', 1)") && [ "$n" -gt 0 ]; do echo "$n"; done \
        >> "$counts") & pids+=("$!")
done
for pid in "${pids[@]}"; do wait "$pid"; done
swept=$(wc -l < "$counts" | tr -d ' ')
rm -f "$counts"
events=$(q -c "select count(*) from deal_event as e join deal_line as l using (deal_id)
               where l.work_id = $film and e.to_status = 'expired'")
broken=$(q -c "select count(*) from integrity_error")

echo "race: 40 attempts at 5 exclusive years, $won sold; 40 lapsed holds, $swept swept," \
    "$events recorded; $broken integrity errors"
[ "$won" = 5 ] && [ "$swept" = 40 ] && [ "$events" = 40 ] && [ "$broken" = 0 ]
