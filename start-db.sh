#!/bin/sh
set -eu
umask 077
D=/home/docker-runtime/bin/docker
name=thuthu-day-zero-db
volume=thuthu-day-zero-data
if "$D" container inspect "$name" >/dev/null 2>&1 || "$D" volume inspect "$volume" >/dev/null 2>&1; then
    printf '%s\n' 'Existing container or volume: refusing to overwrite.' >&2
    exit 1
fi
image=$("$D" image inspect postgres:16 --format '{{.Id}}')
"$D" volume create --label project=thuthu-day-zero "$volume"
"$D" run --detach --name "$name" --label project=thuthu-day-zero \
    --network none --restart no --security-opt no-new-privileges \
    --memory 384m --pids-limit 100 --log-opt max-size=5m --log-opt max-file=2 \
    --mount "type=volume,source=$volume,target=/var/lib/postgresql/data" \
    --env POSTGRES_DB=thuthu --entrypoint /bin/sh "$image" -ec '
    export POSTGRES_PASSWORD="$(od -An -N32 -tx1 /dev/urandom | tr -d " \n")"
    exec docker-entrypoint.sh postgres -c listen_addresses= -c max_connections=15 -c shared_buffers=32MB -c log_min_error_statement=panic
    '
for i in $(seq 1 60); do
    if "$D" exec --user postgres "$name" sh -c 'test "$(cat /proc/1/comm)" = postgres && pg_isready -q -d thuthu'; then
        printf '%s\n' 'PostgreSQL ready on its private Unix socket.'
        exit 0
    fi
    sleep 1
done
printf '%s\n' 'PostgreSQL not ready.' >&2
exit 1
