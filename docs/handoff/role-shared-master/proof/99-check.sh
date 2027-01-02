#!/bin/bash
# 設計の確かめ。本番とつながらない一時的な PostgreSQL 16 を作り、終わったら止める。
# 使い方: bash 99-check.sh <空の作業場所（短いパス）>
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"; W="$1"; PORT=55439
mkdir -p "$W"
initdb -D "$W/data" -U postgres -A trust --locale=C -E UTF8 >/dev/null
postgres -D "$W/data" -p "$PORT" -k "$W" -c listen_addresses='' >"$W/log" 2>&1 &
PG=$!
trap 'kill "$PG"; wait "$PG" 2>/dev/null || true' EXIT
for _ in $(seq 30); do psql -h "$W" -p "$PORT" -U postgres -c 'select 1' >/dev/null 2>&1 && break; sleep 0.3; done
S() { psql -X -q -At -v ON_ERROR_STOP=1 -h "$W" -p "$PORT" -U postgres "$@"; }
A() { psql -X -q -At -h "$W" -p "$PORT" -U app -d postgres "$@" 2>&1; }
S <<'SQL'
CREATE ROLE app LOGIN;
CREATE TABLE public.tenants(id int primary key); INSERT INTO tenants VALUES (1),(3),(4);
CREATE TABLE public.permissions(id serial primary key, key text unique);
INSERT INTO permissions(key) VALUES ('a.view'),('b.view'),('c.view');
SQL
S -f "$HERE/01-tables.sql"
S <<'SQL'
GRANT USAGE ON SCHEMA public TO app;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO app;
SQL
OK=0; NG=0
t() { if [ "$2" = "$3" ]; then OK=$((OK+1)); echo "OK  $1"; else NG=$((NG+1)); echo "NG  $1 / 期待=$2 / 実際=$3"; fi; }
has() { case "$3" in *"$2"*) OK=$((OK+1)); echo "OK  $1";; *) NG=$((NG+1)); echo "NG  $1 / 実際=$3";; esac; }
eff() { { echo "SET app.tenant_id='$1';"; cat "$HERE/03-effective.sql"; echo ";"; } | A -v tid="$1" -v uid="$2" | sort | paste -sd, -; }
OP="SET app.is_operator='true';"
A -c "$OP INSERT INTO roles(code,name,system_key) VALUES ('sales','営業',NULL),('admin','システム管理者','admin'); INSERT INTO role_permissions(role_id,permission_id) VALUES (100001,1),(100001,2); INSERT INTO role_allowed_tenants VALUES (100002,1),(100002,4);" >/dev/null
t "共通の番号は100001から" "100001,100002" "$(S -c "select string_agg(id::text,',' order by id) from roles")"
has "同じ名前の共通は2つ作れない" "uq_roles_tenant_name" "$(A -c "$OP INSERT INTO roles(code,name) VALUES ('x','営業')")"
has "標準の権限は二重に入らない" "uq_role_permissions" "$(A -c "$OP INSERT INTO role_permissions(role_id,permission_id) VALUES (100001,1)")"
has "会社は共通の行を作れない" "row-level security" "$(A -c "SET app.tenant_id='1'; INSERT INTO roles(code,name) VALUES ('y','y')")"
t "会社は共通の名前を変えられない" "営業" "$(A -c "SET app.tenant_id='1'; UPDATE roles SET name='z' WHERE id=100001"; S -c "select name from roles where id=100001")"
A -c "SET app.tenant_id='1'; INSERT INTO roles(tenant_id,name) VALUES (1,'自社だけ')" >/dev/null
RID="$(S -c "select id from roles where tenant_id=1")"
t "他社のロールは見えない" "0" "$(A -c "SET app.tenant_id='3'; SELECT count(*) FROM roles WHERE tenant_id=1")"
has "他社のロールの番号は付けられない" "role_not_usable_by_tenant" "$(A -c "SET app.tenant_id='3'; INSERT INTO user_roles(tenant_id,user_id,role_id) VALUES (3,30,$RID)")"
has "許していない会社はシステム管理者を付けられない" "role_not_usable_by_tenant" "$(A -c "SET app.tenant_id='3'; INSERT INTO user_roles(tenant_id,user_id,role_id) VALUES (3,30,100002)")"
t "許した会社はシステム管理者を付けられる" "1" "$(A -c "SET app.tenant_id='4'; INSERT INTO user_roles(tenant_id,user_id,role_id) VALUES (4,40,100002) RETURNING 1")"
A -c "SET app.tenant_id='1'; INSERT INTO user_roles(tenant_id,user_id,role_id) VALUES (1,10,100001)" >/dev/null
A -c "SET app.tenant_id='4'; INSERT INTO user_roles(tenant_id,user_id,role_id) VALUES (4,41,100001)" >/dev/null
t "他社の割当は見えない" "0" "$(A -c "SET app.tenant_id='3'; SELECT count(*) FROM user_roles")"
t "会社の印が無い接続では割当が0件" "0" "$(A -c "SELECT count(*) FROM user_roles")"
t "自社用に変えていない会社は標準" "a.view,b.view" "$(eff 1 10)"
A -c "SET app.tenant_id='4'; INSERT INTO role_permission_customizations(tenant_id,role_id) VALUES (4,100001)" >/dev/null
t "自社の権限が0件でも標準に戻らない" "" "$(eff 4 41)"
A -c "SET app.tenant_id='4'; INSERT INTO role_permissions(role_id,tenant_id,permission_id) VALUES (100001,4,1)" >/dev/null
t "自社用に変えた会社は自社の分だけ" "a.view" "$(eff 4 41)"
A -c "$OP INSERT INTO role_permissions(role_id,permission_id) VALUES (100001,3)" >/dev/null
t "標準に足すと、変えていない会社に届く" "a.view,b.view,c.view" "$(eff 1 10)"
t "標準に足しても、自社用に変えた会社は変わらない" "a.view" "$(eff 4 41)"
echo "合格 $OK / 不合格 $NG"; [ "$NG" = 0 ]
