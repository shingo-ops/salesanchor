#!/usr/bin/env python3
"""ADR-1097 便1b: Promtail の伏せ字の試験（design.md §2-1・K1・K2・K3・K18）。

(a) 形の試験と (b) Python の試験は docker 不要。(c) は本物の grafana/promtail:3.6.11 を使う。
"""

import collections
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CONFIG = os.path.join(ROOT, "monitoring", "promtail", "promtail.yml")
DESIGN = os.path.join(ROOT, "docs", "handoff", "log-retention-archive", "design.md")
IMAGE = "grafana/promtail:3.6.11"
JOBS = ["docker", "nginx_error", "ssh_auth", "containers"]
MARKER = "promtail-redact-marker line 1"

sys.path.insert(0, os.path.join(ROOT, "monitoring", "log-archive"))

import rx  # noqa: E402

LONG44 = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEfGh"
HEX64 = "0123456789abcdef" * 4
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcDEF123_-x"
REQUIRED = [
    ("R1", "post https://discord.com/api/webhooks/123456789012345678/AbCdEf-_123xyz sent", "post https://discord.com/api/webhooks/123456789012345678/*** sent"),
    ("R1", "url=https%3A%2F%2Fdiscordapp.com%2Fapi%2Fv10%2Fwebhooks%2F1234%2FAbCd123", "url=https%3A%2F%2Fdiscordapp.com%2Fapi%2Fv10%2Fwebhooks%2F1234%2F***"),
    ("R2", '{"password": "p@ss w,o&r\'d"}', '{"password": "***"}'),
    ("R2", '{\\"token\\": \\"abc123\\"}', '{\\"token\\": \\"***\\"}'),
    ("R3", "secret='Abc 123'", "secret='***'"),
    ("R4", "DB_PASS=Hunter2xyz&next=1", "DB_PASS=***"),
    ("R4", "設定password=abc123", "設定password=***"),
    ("R4", "password=abc12345\u3000rest", "password=***"),
    ("R4", "password=abc12345\u00a0rest", "password=***"),
    ("R4", "password=abc12345\u000brest", "password=***"),
    ("R4", "pa\u017fsword=Abc12345", "pa\u017fsword=***"),
    ("R4", "api_\u212aey=Abc12345", "api_\u212aey=***"),
    ("R5", "invite_token=abc123&x=1", "invite_token=***&x=1"),
    ("R5", "変更token=a1b2c3d4e5f6", "変更token=***"),
    ("R6", "META_TOKEN: EAA" + "x" * 25, "META_TOKEN: ***"),
    ("R7", "認証pwd=abc12345", "認証pwd=***"),
    ("R8", "GET /cb?access_token=AbC%2B123&x=1 HTTP/1.1", "GET /cb?access_token=***&x=1 HTTP/1.1"),
    ("R8", "GET /cb?code_verifier=AbCdEfGhIjKlMnOpQrStUvWxYz0123456789AbCdEfG HTTP/1.1", "GET /cb?code_verifier=*** HTTP/1.1"),
    ("R8", "next=%2Fcb%3Fcode%3Dxyz123%26state%3D1", "next=%2Fcb%3Fcode%3D***%26state%3D1"),
    ("R9", "postgresql://app:Pa55word@db_host:5432/x", "postgresql://app:***@db_host:5432/x"),
    ("R10", "Authorization: Bearer abc.def-ghi_123456", "Authorization: Bearer ***"),
    ("R11", "Authorization: AbCdEfGhIjKlMnOpQr", "Authorization: ***"),
    ("R12", "sent with bearer AbCdEfGhIjKlMnOpQr", "sent with bearer ***"),
    ("R13", "jwt " + JWT, "jwt ***"),
    ("R14", "key sk-proj-ABCDEFGHIJKLMNOPQRSTUV", "key ***"),
    ("R14", "key AIza" + "A" * 35, "key ***"),
    ("R14", "key ghp_" + "a" * 36, "key ***"),
    ("R15", "redis-cli -h redis -a S3cretPass1 ping", "redis-cli -h redis -a *** ping"),
    ("R15", "--password=Abcd1234 --x", "--password=*** --x"),
    ("R16", "Cookie: sid=abc; csrftoken=def", "Cookie: ***"),
    ("R16", "Set-Cookie: a=b; Path=/", "Set-Cookie: ***"),
    ("R17", "(b'set-cookie', b'sid=abc; Path=/')", "(b'set-cookie', b'***')"),
    ("R18", "X-Hub-Signature-256: sha256=" + HEX64, "X-Hub-Signature-256: sha256=***"),
    ("R19", "[dist] spreadsheetId 検証 OK: " + LONG44 + " / title=x", "[dist] spreadsheetId 検証 OK: *** / title=x"),
    ("R19", "spreadsheet_id=" + LONG44 + " owners=x", "spreadsheet_id=*** owners=x"),
]
MAY_CHANGE = [
    ("password: required", "password: ***"),
    ("cookie: missing", "cookie: ***"),
    ("password: str = Field(...)", "password: *** = Field(...)"),
    ("GET /x?page_token=abc HTTP/1.1", "GET /x?page_token=*** HTTP/1.1"),
    ('{"token": "missing"}', '{"token": "***"}'),
    ('token="expired"', 'token="***"'),
    ('refresh: "true"', 'refresh: "***"'),
    ("max_token=100", "max_token=***"),
    ("next_token=None", "next_token=***"),
    ("pwd: command not found", "pwd: *** not found"),
    ("Authorization: token required", "Authorization: token ***"),
    ("Cookie: missing from request headers", "Cookie: ***"),
]
MUST_KEEP = [
    "token: /var/lib/x", "csrf token: missing", "Invalid token: expired",
    "sudo: ubuntu : TTY=pts/0 ; PWD=/home/ubuntu ; USER=root ; COMMAND=/usr/bin/ls",
    "spreadsheet sync ok", "spreadsheet_id=abcdefghij0123456789abcd x",
    "GET /cb?code_challenge=AbCd HTTP/1.1",
    "task-celery-worker-heartbeat-check ok", "disk-usage-collector-0123456789abcdef ok", "risk-assessment-pipeline-abcdefghijklmnop",
]

NORMAL = [
    # sshd の syslog 行
    "2026-12-29T12:00:01.000001+09:00 host1 sshd[101]: Connection from 192.0.2.1 port 50001 on 192.0.2.10 port 22",
    "2026-12-29T12:00:02.000002+09:00 host1 sshd[102]: Connection closed by 192.0.2.2 port 50002 [preauth]",
    "2026-12-29T12:00:03.000003+09:00 host1 sshd[103]: Received disconnect from 192.0.2.3 port 50003:11: disconnected by user",
    "2026-12-29T12:00:04.000004+09:00 host1 sshd[104]: Disconnected from user ubuntu 192.0.2.4 port 50004",
    "2026-12-29T12:00:05.000005+09:00 host1 sshd[105]: pam_unix(sshd:session): session opened for user ubuntu(uid=1000) by (uid=0)",
    "2026-12-29T12:00:06.000006+09:00 host1 sshd[106]: pam_unix(sshd:session): session closed for user ubuntu",
    "2026-12-29T12:00:07.000007+09:00 host1 sshd[107]: Invalid user admin from 192.0.2.7 port 50007",
    "2026-12-29T12:00:08.000008+09:00 host1 sshd[108]: Connection closed by invalid user test 192.0.2.8 port 50008 [preauth]",
    "2026-12-29T12:00:09.000009+09:00 host1 sshd[109]: Starting session: command for ubuntu from 192.0.2.9 port 50009 id 0",
    "2026-12-29T12:00:10.000010+09:00 host1 sshd[110]: Close session: user ubuntu from 192.0.2.10 port 50010 id 0",
    "2026-12-29T12:00:11.000011+09:00 host1 sshd[111]: Transferred: sent 4000, received 3000 bytes",
    "2026-12-29T12:00:12.000012+09:00 host1 sshd[112]: Server listening on 0.0.0.0 port 22.",
    "2026-12-29T12:00:13.000013+09:00 host1 sshd[113]: Server listening on :: port 22.",
    "2026-12-29T12:00:14.000014+09:00 host1 sshd[114]: error: maximum authentication attempts exceeded for root from 192.0.2.14 port 50014 ssh2 [preauth]",
    "2026-12-29T12:00:15.000015+09:00 host1 sshd[115]: Disconnecting authenticating user root 192.0.2.15 port 50015: Too many authentication failures [preauth]",
    "2026-12-29T12:00:16.000016+09:00 host1 sshd[116]: banner exchange: Connection from 192.0.2.16 port 50016: invalid format",
    "2026-12-29T12:00:17.000017+09:00 host1 sshd[117]: Unable to negotiate with 192.0.2.17 port 50017: no matching host type found",
    "2026-12-29T12:00:18.000018+09:00 host1 sshd[118]: Timeout before authentication for 192.0.2.18 port 50018",
    "2026-12-29T12:00:19.000019+09:00 host1 sshd[119]: Received signal 15; terminating.",
    "2026-12-29T12:00:20.000020+09:00 host1 sshd[120]: User child is on pid 2020",
    "2026-12-29T12:00:21.000021+09:00 host1 sshd[121]: Connection reset by 192.0.2.21 port 50021 [preauth]",
    "2026-12-29T12:00:22.000022+09:00 host1 sshd[122]: ssh_dispatch_run_fatal: Connection from 192.0.2.22 port 50022: message authentication incorrect [preauth]",
    "2026-12-29T12:00:23.000023+09:00 host1 sshd[123]: drop connection #10 from 192.0.2.23:50023 on 192.0.2.10:22 past MaxStartups",
    # Go の記録行
    "2026/12/29 12:00:01 server: started/1: listening on 127.0.0.1:9001",
    "2026/12/29 12:00:02 worker: queue/2: job finished in 12ms",
    "2026/12/29 12:00:03 worker: queue/3: job finished in 15ms",
    "2026/12/29 12:00:04 proxy: upstream/4: dial tcp 192.0.2.4:80: connect: connection refused",
    "2026/12/29 12:00:05 proxy: upstream/5: retrying after 2s",
    "2026/12/29 12:00:06 store: flush/6: wrote 1024 bytes",
    "2026/12/29 12:00:07 store: flush/7: wrote 2048 bytes",
    "2026/12/29 12:00:08 health: check/8: all targets up",
    "2026/12/29 12:00:09 x: y/9: context deadline exceeded",
    "2026/12/29 12:00:10 gc: cycle/10: freed 12 MB",
    "2026/12/29 12:00:11 gc: cycle/11: freed 14 MB",
    "2026/12/29 12:00:12 config: reload/12: no changes",
    "2026/12/29 12:00:13 config: reload/13: applied 3 changes",
    "2026/12/29 12:00:14 http: handler/14: request took 210ms",
    "2026/12/29 12:00:15 http: handler/15: client closed the connection",
    "2026/12/29 12:00:16 sync: run/16: 42 rows updated",
    "2026/12/29 12:00:17 sync: run/17: 0 rows updated",
    "2026/12/29 12:00:18 timer: tick/18: interval 30s",
    "2026/12/29 12:00:19 dns: lookup/19: no such host example.invalid",
    "2026/12/29 12:00:20 shutdown: signal/20: received terminated",
    "2026/12/29 12:00:21 shutdown: drain/21: 5 requests in flight",
    "2026/12/29 12:00:22 shutdown: done/22: bye",
    "2026/12/29 12:00:23 server: started/23: version 1.2.3",
    # nginx の受け付け行
    '192.0.2.1 - - [29/Dec/2026:12:00:01 +0900] "GET / HTTP/1.1" 200 1234 "-" "curl/8.5.0"',
    '192.0.2.2 - - [29/Dec/2026:12:00:02 +0900] "GET /health HTTP/1.1" 200 15 "-" "kube-probe/1.29"',
    '192.0.2.3 - - [29/Dec/2026:12:00:03 +0900] "GET /favicon.ico HTTP/1.1" 404 153 "-" "Mozilla/5.0"',
    '192.0.2.4 - - [29/Dec/2026:12:00:04 +0900] "POST /api/v1/items HTTP/1.1" 201 512 "-" "Mozilla/5.0"',
    '192.0.2.5 - - [29/Dec/2026:12:00:05 +0900] "GET /api/v1/items?page=2 HTTP/1.1" 200 2048 "-" "Mozilla/5.0"',
    '192.0.2.6 - - [29/Dec/2026:12:00:06 +0900] "PUT /api/v1/items/6 HTTP/1.1" 200 128 "-" "Mozilla/5.0"',
    '192.0.2.7 - - [29/Dec/2026:12:00:07 +0900] "DELETE /api/v1/items/7 HTTP/1.1" 204 0 "-" "Mozilla/5.0"',
    '192.0.2.8 - - [29/Dec/2026:12:00:08 +0900] "GET /assets/app.js HTTP/2.0" 304 0 "https://example.invalid/" "Mozilla/5.0"',
    '192.0.2.9 - - [29/Dec/2026:12:00:09 +0900] "GET /assets/app.css HTTP/2.0" 200 9000 "https://example.invalid/" "Mozilla/5.0"',
    '192.0.2.10 - - [29/Dec/2026:12:00:10 +0900] "HEAD / HTTP/1.1" 200 0 "-" "uptime-check/1.0"',
    '192.0.2.11 - - [29/Dec/2026:12:00:11 +0900] "OPTIONS /api/v1/items HTTP/1.1" 204 0 "-" "Mozilla/5.0"',
    '192.0.2.12 - - [29/Dec/2026:12:00:12 +0900] "GET /robots.txt HTTP/1.1" 200 64 "-" "bot/2.1"',
    '192.0.2.13 - - [29/Dec/2026:12:00:13 +0900] "GET /missing HTTP/1.1" 404 153 "-" "-"',
    '192.0.2.14 - - [29/Dec/2026:12:00:14 +0900] "GET /api/v1/users?sort=name HTTP/1.1" 200 700 "-" "Mozilla/5.0"',
    '192.0.2.15 - - [29/Dec/2026:12:00:15 +0900] "POST /api/v1/orders HTTP/1.1" 422 210 "-" "Mozilla/5.0"',
    '192.0.2.16 - - [29/Dec/2026:12:00:16 +0900] "GET /api/v1/orders/16 HTTP/1.1" 500 90 "-" "Mozilla/5.0"',
    '192.0.2.17 - - [29/Dec/2026:12:00:17 +0900] "GET /ws HTTP/1.1" 101 0 "-" "Mozilla/5.0"',
    '192.0.2.18 - - [29/Dec/2026:12:00:18 +0900] "GET /static/logo.png HTTP/1.1" 200 4096 "-" "Mozilla/5.0"',
    '192.0.2.19 - - [29/Dec/2026:12:00:19 +0900] "GET /metrics HTTP/1.1" 403 153 "-" "scraper/1.0"',
    '192.0.2.20 - - [29/Dec/2026:12:00:20 +0900] "GET /docs HTTP/1.1" 301 169 "-" "Mozilla/5.0"',
    '192.0.2.21 - - [29/Dec/2026:12:00:21 +0900] "GET /index.html HTTP/1.1" 200 1500 "-" "Mozilla/5.0"',
    '192.0.2.22 - - [29/Dec/2026:12:00:22 +0900] "GET /api/v1/ping HTTP/1.1" 200 4 "-" "curl/8.5.0"',
    # nginx の誤り行
    '2026/12/29 12:00:01 [error] 9#9: *1 connect() failed (111: Connection refused) while connecting to upstream, client: 192.0.2.1, server: example.invalid, request: "GET /a HTTP/1.1"',
    '2026/12/29 12:00:02 [error] 9#9: *2 upstream timed out (110: Connection timed out) while reading response header from upstream, client: 192.0.2.2',
    '2026/12/29 12:00:03 [error] 9#9: *3 open() "/usr/share/nginx/html/x.png" failed (2: No such file or directory), client: 192.0.2.3',
    "2026/12/29 12:00:04 [warn] 9#9: *4 an upstream response is buffered to a temporary file while reading upstream, client: 192.0.2.4",
    "2026/12/29 12:00:05 [error] 9#9: *5 client intended to send too large body: 20000000 bytes, client: 192.0.2.5",
    "2026/12/29 12:00:06 [error] 9#9: *6 no live upstreams while connecting to upstream, client: 192.0.2.6",
    "2026/12/29 12:00:07 [error] 9#9: *7 recv() failed (104: Connection reset by peer) while reading response header from upstream",
    "2026/12/29 12:00:08 [notice] 9#9: signal process started",
    "2026/12/29 12:00:09 [error] 9#9: *9 upstream prematurely closed connection while reading response header from upstream",
    '2026/12/29 12:00:10 [error] 9#9: *10 directory index of "/usr/share/nginx/html/img/" is forbidden, client: 192.0.2.10',
    "2026/12/29 12:00:11 [crit] 9#9: *11 SSL_do_handshake() failed while SSL handshaking, client: 192.0.2.11",
    "2026/12/29 12:00:12 [error] 9#9: *12 limiting requests, excess: 5.000 by zone one, client: 192.0.2.12",
    "2026/12/29 12:00:13 [warn] 9#9: *13 a client request body is buffered to a temporary file, client: 192.0.2.13",
    "2026/12/29 12:00:14 [error] 9#9: *14 connect() to 192.0.2.100:8000 failed (113: No route to host)",
    "2026/12/29 12:00:15 [alert] 9#9: worker process 15 exited on signal 11",
    "2026/12/29 12:00:16 [emerg] 9#9: bind() to 0.0.0.0:80 failed (98: Address already in use)",
    "2026/12/29 12:00:17 [notice] 9#9: start worker processes",
    "2026/12/29 12:00:18 [notice] 9#9: start worker process 18",
    "2026/12/29 12:00:19 [notice] 9#9: gracefully shutting down",
    "2026/12/29 12:00:20 [notice] 9#9: exiting",
    "2026/12/29 12:00:21 [error] 9#9: *21 upstream sent too big header while reading response header from upstream",
    "2026/12/29 12:00:22 [info] 9#9: *22 client closed connection while waiting for request, client: 192.0.2.22",
    # logfmt
    'level=info ts=2026-12-29T12:00:01.000Z caller=main.go:101 msg="starting up"',
    'level=info ts=2026-12-29T12:00:02.000Z caller=server.go:102 msg="server listening" addr=0.0.0.0:3100',
    'level=info ts=2026-12-29T12:00:03.000Z caller=table_manager.go:103 msg="uploading tables"',
    'level=warn ts=2026-12-29T12:00:04.000Z caller=client.go:104 msg="error sending batch, will retry" status=500',
    'level=error ts=2026-12-29T12:00:05.000Z caller=client.go:105 msg="final error sending batch" status=400',
    'level=info ts=2026-12-29T12:00:06.000Z caller=metrics.go:106 msg="query done" duration=12.3ms',
    'level=info ts=2026-12-29T12:00:07.000Z caller=compactor.go:107 msg="compaction finished"',
    'level=debug ts=2026-12-29T12:00:08.000Z caller=flush.go:108 msg="flushing stream" chunks=3',
    'level=info ts=2026-12-29T12:00:09.000Z caller=checkpoint.go:109 msg="checkpoint done"',
    'level=info ts=2026-12-29T12:00:10.000Z caller=ring.go:110 msg="instance joined" instance=host1',
    'level=warn ts=2026-12-29T12:00:11.000Z caller=pool.go:111 msg="removing stale client" addr=192.0.2.11:9095',
    'level=info ts=2026-12-29T12:00:12.000Z caller=scrape.go:112 msg="target added" job=node',
    'level=info ts=2026-12-29T12:00:13.000Z caller=scrape.go:113 msg="target removed" job=node',
    'level=info ts=2026-12-29T12:00:14.000Z caller=tail.go:114 msg="tail routine started" path=/var/log/a.log',
    'level=info ts=2026-12-29T12:00:15.000Z caller=tail.go:115 msg="tail routine exited" path=/var/log/a.log',
    'level=error ts=2026-12-29T12:00:16.000Z caller=notify.go:116 msg="notify failed" err="context deadline exceeded"',
    'level=info ts=2026-12-29T12:00:17.000Z caller=rules.go:117 msg="rule group loaded" groups=4',
    'level=info ts=2026-12-29T12:00:18.000Z caller=wal.go:118 msg="segment created" segment=18',
    'level=info ts=2026-12-29T12:00:19.000Z caller=wal.go:119 msg="segment removed" segment=12',
    'level=info ts=2026-12-29T12:00:20.000Z caller=signals.go:120 msg="received SIGTERM"',
    'level=info ts=2026-12-29T12:00:21.000Z caller=module.go:121 msg="module stopped" module=ruler',
    'level=info ts=2026-12-29T12:00:22.000Z caller=main.go:122 msg="shutdown complete"',
    # uvicorn
    'INFO:     192.0.2.1:5601 - "GET /a/b HTTP/1.1" 200',
    'INFO:     192.0.2.2:5602 - "GET /health HTTP/1.1" 200',
    'INFO:     192.0.2.3:5603 - "POST /api/v1/items HTTP/1.1" 201',
    'INFO:     192.0.2.4:5604 - "GET /api/v1/items/4 HTTP/1.1" 404',
    'INFO:     192.0.2.5:5605 - "PATCH /api/v1/items/5 HTTP/1.1" 200',
    'INFO:     192.0.2.6:5606 - "GET /api/v1/users?page=6 HTTP/1.1" 200',
    'INFO:     192.0.2.7:5607 - "DELETE /api/v1/users/7 HTTP/1.1" 204',
    'INFO:     192.0.2.8:5608 - "GET /api/v1/orders HTTP/1.1" 500',
    "INFO:     Started server process [9]",
    "INFO:     Waiting for application startup.",
    "INFO:     Application startup complete.",
    "INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)",
    "INFO:     Shutting down",
    "INFO:     Waiting for application shutdown.",
    "INFO:     Application shutdown complete.",
    "INFO:     Finished server process [9]",
    "WARNING:  Invalid HTTP request received.",
    "ERROR:    Exception in ASGI application",
    'INFO:     192.0.2.19:5619 - "GET /docs HTTP/1.1" 200',
    'INFO:     192.0.2.20:5620 - "GET /openapi.json HTTP/1.1" 200',
    'INFO:     192.0.2.21:5621 - "OPTIONS /api/v1/items HTTP/1.1" 200',
    'INFO:     192.0.2.22:5622 - "HEAD / HTTP/1.1" 405',
    # celery
    "[2026-12-29 12:00:01,123: INFO/MainProcess] Connected to redis://redis:6379/0",
    "[2026-12-29 12:00:02,123: INFO/MainProcess] mingle: searching for neighbors",
    "[2026-12-29 12:00:03,123: INFO/MainProcess] mingle: all alone",
    "[2026-12-29 12:00:04,123: INFO/MainProcess] celery@host1 ready.",
    "[2026-12-29 12:00:05,123: INFO/MainProcess] Task app.tasks.sync.run[5] received",
    "[2026-12-29 12:00:06,123: INFO/ForkPoolWorker-1] Task app.tasks.sync.run[5] succeeded in 0.5s: None",
    "[2026-12-29 12:00:07,123: INFO/MainProcess] Task app.tasks.mail.send[7] received",
    "[2026-12-29 12:00:08,123: INFO/ForkPoolWorker-2] Task app.tasks.mail.send[7] succeeded in 1.2s: None",
    "[2026-12-29 12:00:09,123: WARNING/ForkPoolWorker-1] slow query took 3.4s",
    "[2026-12-29 12:00:10,123: ERROR/ForkPoolWorker-2] Task app.tasks.mail.send[10] raised unexpected: TimeoutError()",
    "[2026-12-29 12:00:11,123: INFO/MainProcess] Task app.tasks.mail.send[10] retry: Retry in 60s",
    "[2026-12-29 12:00:12,123: INFO/Beat] beat: Starting...",
    "[2026-12-29 12:00:13,123: INFO/Beat] Scheduler: Sending due task heartbeat (app.tasks.heartbeat)",
    "[2026-12-29 12:00:14,123: INFO/MainProcess] sync with celery@host2",
    "[2026-12-29 12:00:15,123: INFO/MainProcess] Events of group {task} enabled by remote.",
    "[2026-12-29 12:00:16,123: WARNING/MainProcess] consumer: Connection to broker lost. Trying to re-establish the connection...",
    "[2026-12-29 12:00:17,123: INFO/MainProcess] pidbox: Connected to redis://redis:6379/0.",
    "[2026-12-29 12:00:18,123: INFO/ForkPoolWorker-1] processed 18 rows",
    "[2026-12-29 12:00:19,123: INFO/ForkPoolWorker-2] nothing to do",
    "[2026-12-29 12:00:20,123: INFO/MainProcess] worker: Warm shutdown (MainProcess)",
    "[2026-12-29 12:00:21,123: INFO/Beat] beat: Shutting down...",
    "[2026-12-29 12:00:22,123: INFO/MainProcess] Task app.tasks.report.build[22] received",
    # 日本語の文を含む行
    "2026-12-29 12:00:01 INFO 在庫の同期を開始しました",
    "2026-12-29 12:00:02 INFO 在庫の同期が終わりました（件数=12）",
    "2026-12-29 12:00:03 INFO 商品を 3 件登録しました",
    "2026-12-29 12:00:04 WARNING 仕入元の投稿を読み取れませんでした（番号=4）",
    "2026-12-29 12:00:05 INFO 通知を送りました",
    "2026-12-29 12:00:06 ERROR データベースに接続できません。30 秒後にやり直します",
    "2026-12-29 12:00:07 INFO 接続が戻りました",
    "2026-12-29 12:00:08 INFO 日次の集計を始めます",
    "2026-12-29 12:00:09 INFO 日次の集計が終わりました",
    "2026-12-29 12:00:10 WARNING 処理に時間がかかっています（10.5秒）",
    "2026-12-29 12:00:11 INFO 利用者がログインしました（番号=11）",
    "2026-12-29 12:00:12 INFO 利用者がログアウトしました（番号=11）",
    "2026-12-29 12:00:13 INFO 見積書を作成しました",
    "2026-12-29 12:00:14 INFO 請求書を作成しました",
    "2026-12-29 12:00:15 INFO 出荷の状態を更新しました",
    "2026-12-29 12:00:16 WARNING 重複した行を飛ばしました",
    "2026-12-29 12:00:17 INFO 為替の取り込みに成功しました",
    "2026-12-29 12:00:18 INFO 控えを保存しました",
    "2026-12-29 12:00:19 INFO 古い一時ファイルを片付けました",
    "2026-12-29 12:00:20 ERROR 画像の縮小に失敗しました",
    "2026-12-29 12:00:21 INFO 再起動の準備ができました",
    "2026-12-29 12:00:22 INFO 監視の確認は正常です",
    # JSON の行
    '{"level": "info", "msg": "started", "port": 8000}',
    '{"level": "info", "msg": "request", "method": "GET", "path": "/a", "status": 200}',
    '{"level": "info", "msg": "request", "method": "POST", "path": "/b", "status": 201}',
    '{"level": "warn", "msg": "slow request", "duration_ms": 3200}',
    '{"level": "error", "msg": "upstream unavailable", "status": 502}',
    '{"level": "info", "msg": "job done", "job": "sync", "rows": 6}',
    '{"level": "info", "msg": "job done", "job": "report", "rows": 7}',
    '{"level": "debug", "msg": "cache miss", "name": "items"}',
    '{"level": "debug", "msg": "cache hit", "name": "users"}',
    '{"level": "info", "msg": "heartbeat", "ok": true}',
    '{"level": "info", "msg": "connected", "host": "db_host", "port": 5432}',
    '{"level": "warn", "msg": "retry", "attempt": 2}',
    '{"level": "info", "msg": "queue depth", "depth": 0}',
    '{"level": "info", "msg": "file written", "bytes": 4096}',
    '{"level": "info", "msg": "migration check", "pending": 0}',
    '{"level": "info", "msg": "locale loaded", "lang": "ja"}',
    '{"level": "info", "msg": "在庫を更新しました", "count": 17}',
    '{"level": "error", "msg": "timeout", "after_s": 30}',
    '{"level": "info", "msg": "shutdown", "reason": "signal"}',
    '{"level": "info", "msg": "tenant ready", "tenant_id": 20}',
    '{"level": "info", "msg": "page rendered", "path": "/dashboard"}',
    '{"level": "info", "msg": "bye"}',
]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class ShapeTests(unittest.TestCase):
    """(a) 形の試験（K3）。"""

    @classmethod
    def setUpClass(cls):
        cls.jobs = yaml.safe_load(read(CONFIG))["scrape_configs"]
        cls.lists = [
            [s["replace"]["expression"] for s in job["pipeline_stages"] if "replace" in s]
            for job in cls.jobs
        ]

    def test_four_jobs_have_the_same_19(self):
        self.assertEqual([job["job_name"] for job in self.jobs], JOBS)
        for expressions in self.lists:
            self.assertEqual(len(expressions), 19)
            self.assertEqual(expressions, self.lists[0])

    def test_same_as_design_in_order(self):
        section = read(DESIGN).split("**式（R1〜R19。この順番で固定）**")[1].split("- R19 を足した理由")[0]
        patterns = re.findall(r"```\n(.*?)\n```", section, re.S)
        self.assertEqual(len(patterns), 19)
        for expressions in self.lists:
            self.assertEqual(expressions, patterns)

    def test_every_replace_is_stars(self):
        for job in self.jobs:
            for stage in job["pipeline_stages"]:
                if "replace" in stage:
                    self.assertEqual(stage["replace"].get("replace"), "***", job["job_name"])

    def test_no_double_backslash_or_dollar(self):
        for expressions in self.lists:
            for expression in expressions:
                self.assertNotIn("\\\\", expression)
                self.assertNotIn("$", expression)

    def test_last_19_stages_are_replace(self):
        for job in self.jobs:
            tail = job["pipeline_stages"][-19:]
            self.assertEqual(len(tail), 19, job["job_name"])
            self.assertTrue(all("replace" in s for s in tail), job["job_name"])


class PythonRedactTests(unittest.TestCase):
    """(b) rx.py の同じ手順（K1・K2・K18 の片側）。"""

    @classmethod
    def setUpClass(cls):
        cls.compiled = rx.load_replace_patterns(CONFIG)

    def test_required(self):
        for name, line, expected in REQUIRED:
            with self.subTest(name=name, line=line):
                self.assertEqual(rx.redact(line, self.compiled), expected)
                only = self.compiled[int(name[1:]) - 1]
                self.assertNotEqual(rx.redact(line, [only]), line)

    def test_may_change(self):
        for line, expected in MAY_CHANGE:
            with self.subTest(line=line):
                self.assertEqual(rx.redact(line, self.compiled), expected)

    def test_must_keep(self):
        for line in MUST_KEEP:
            with self.subTest(line=line):
                self.assertEqual(rx.redact(line, self.compiled), line)

    def test_normal(self):
        self.assertEqual(len(NORMAL), 200)
        for line in NORMAL:
            with self.subTest(line=line):
                self.assertEqual(rx.redact(line, self.compiled), line)


def uvarint(data, i):
    value = 0
    shift = 0
    while True:
        byte = data[i]
        i += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, i
        shift += 7


def snappy_decode(data):
    """snappy の block 形式を解く。"""
    size, i = uvarint(data, 0)
    out = bytearray()
    while i < len(data):
        tag = data[i]
        i += 1
        kind = tag & 3
        if kind == 0:
            length = (tag >> 2) + 1
            if length > 60:
                extra = length - 60
                length = int.from_bytes(data[i:i + extra], "little") + 1
                i += extra
            out += data[i:i + length]
            i += length
            continue
        if kind == 1:
            length = ((tag >> 2) & 7) + 4
            offset = ((tag >> 5) << 8) | data[i]
            i += 1
        else:
            length = (tag >> 2) + 1
            width = 2 if kind == 2 else 4
            offset = int.from_bytes(data[i:i + width], "little")
            i += width
        if not 0 < offset <= len(out):
            raise ValueError("snappy の戻り先が範囲の外")
        for _ in range(length):
            out.append(out[-offset])
    if len(out) != size:
        raise ValueError("snappy の長さが合わない")
    return bytes(out)


def proto_fields(data):
    """protobuf を (番号, 値) に分ける。長さつきは bytes、整数は int。"""
    i = 0
    while i < len(data):
        head, i = uvarint(data, i)
        number, wire = head >> 3, head & 7
        if wire == 0:
            value, i = uvarint(data, i)
        elif wire == 2:
            length, i = uvarint(data, i)
            value = data[i:i + length]
            i += length
        elif wire in (1, 5):
            width = 8 if wire == 1 else 4
            value = data[i:i + width]
            i += width
        else:
            raise ValueError("知らない形の protobuf")
        yield number, value


def push_lines(body):
    """Loki の pkg/push/push.proto: PushRequest.streams=1・StreamAdapter.entries=2・EntryAdapter.line=2。"""
    lines = []
    for number, stream in proto_fields(snappy_decode(body)):
        if number != 1:
            continue
        for stream_number, entry in proto_fields(stream):
            if stream_number != 2:
                continue
            line = b""
            for entry_number, value in proto_fields(entry):
                if entry_number == 2:
                    line = value
            lines.append(line.decode("utf-8"))
    return lines


class Receiver(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path != "/loki/api/v1/push":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            self.server.lines.extend(push_lines(body))
        except Exception as e:  # 解けないときは試験の側で理由を出す
            self.server.errors.append(repr(e))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def job_config(raw, job):
    """生の文字列から、scrape_configs より前の部分と 1 つの係を切り出してつなぐ。"""
    head, marker, rest = raw.partition("scrape_configs:\n")
    blocks = re.split(r"(?m)^(?=  - job_name:)", rest)
    block = [b for b in blocks if b.startswith("  - job_name: %s\n" % job)]
    if not marker or len(block) != 1:
        raise ValueError("係を切り出せない: " + job)
    return head + marker + block[0]


def strip_newline(line):
    return line[:-1] if line.endswith("\n") else line


def docker_usable():
    if not shutil.which("docker"):
        return False
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class RealImageTests(unittest.TestCase):
    """(c) 本物の promtail（K1・K2・K18 の Go 側）。docker が使えなければ CI では失敗、ほかは skip。"""

    @classmethod
    def setUpClass(cls):
        if docker_usable():
            have = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=60)
            if have.returncode != 0:
                subprocess.run(["docker", "pull", IMAGE], capture_output=True, check=True, timeout=600)
            return
        if os.environ.get("CI") == "true":
            raise AssertionError("CI なのに docker が使えない")
        raise unittest.SkipTest("docker が使えないため、本物の像の試験を飛ばす")

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="promtail-redact-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        self.server.daemon_threads = True
        self.server.lines = []
        self.server.errors = []
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def send(self, job, lines):
        """係 job の設定で lines を流し、受け手に届いた行を返す。"""
        config = os.path.join(self.tmp, "config.yml")
        with open(config, "w", encoding="utf-8") as f:
            f.write(job_config(read(CONFIG), job))
        os.chmod(self.tmp, 0o755)
        os.chmod(config, 0o644)
        if job == "containers":
            lines = [json.dumps({"log": line + "\n", "stream": "stdout", "attrs": {"tag": "t"}},
                                ensure_ascii=False) for line in lines]
        payload = os.path.join(self.tmp, "stdin.txt")
        with open(payload, "w", encoding="utf-8", newline="") as f:
            f.write("".join(line + "\n" for line in lines))
        del self.server.lines[:]
        del self.server.errors[:]
        name = "promtail-redact-%d-%s" % (os.getpid(), job)
        url = "http://127.0.0.1:%d/loki/api/v1/push" % self.server.server_address[1]
        cmd = ["docker", "run", "--rm", "-i", "--name", name, "--network", "host",
               "-e", "PROMTAIL_LOKI_URL=" + url,
               "-v", config + ":/etc/promtail/config.yml:ro", IMAGE,
               "-config.file=/etc/promtail/config.yml", "-config.expand-env=true", "-stdin"]
        log = os.path.join(self.tmp, "promtail.log")
        with open(payload, "rb") as stdin, open(log, "wb") as out:
            proc = subprocess.Popen(cmd, stdin=stdin, stdout=out, stderr=subprocess.STDOUT)
            try:
                limit = time.monotonic() + 60
                while len(self.server.lines) < len(lines) and time.monotonic() < limit:
                    if self.server.errors:
                        break
                    time.sleep(0.2)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    pass
            finally:
                if proc.poll() is None:
                    subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=60)
                    proc.kill()
                    proc.wait(timeout=60)
        with open(log, encoding="utf-8", errors="replace") as f:
            tail = f.read()[-2000:]
        self.assertEqual(self.server.errors, [], "%s: 本文を解けない\n%s" % (job, tail))
        self.assertEqual(len(self.server.lines), len(lines), "%s: 届いた行の数が違う\n%s" % (job, tail))
        return [strip_newline(line) for line in self.server.lines]

    def check(self, job):
        self.assertEqual(self.send(job, [MARKER]), [MARKER], job + ": 印の行がそのまま戻らない")
        cases = [(line, expected) for _, line, expected in REQUIRED]
        cases += MAY_CHANGE
        cases += [(line, line) for line in MUST_KEEP + NORMAL]
        got = collections.Counter(self.send(job, [line for line, _ in cases]))
        want = collections.Counter(strip_newline(expected) for _, expected in cases)
        missing = want - got
        extra = got - want
        wrong = [line for line, expected in cases if strip_newline(expected) in missing]
        self.assertEqual((missing, extra), (collections.Counter(), collections.Counter()),
                         "%s\n行: %r\n受けた値: %r" % (job, wrong, sorted(extra.elements())))

    def test_docker(self):
        self.check("docker")

    def test_nginx_error(self):
        self.check("nginx_error")

    def test_ssh_auth(self):
        self.check("ssh_auth")

    def test_containers(self):
        self.check("containers")


if __name__ == "__main__":
    unittest.main()
