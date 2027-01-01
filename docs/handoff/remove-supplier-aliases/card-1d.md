# 実装カード（便1の追加3）: main の取り込み後の直し

- 枝: `release/remove-supplier-aliases`。新しい PR は作らない。マージ・本番には触らない。
- PO は 2027-01-01 にこの実装を承認済み。

## 直す所

1. `git merge --no-edit origin/main` を流します。この取り込みは設計担当の指示です。ぶつかったら `BLOCKED:` です。
2. backend/tests/test_pdf_date_jst.py の `_po_data()` から、`alias_text="リザ eX SAR",` の行と `unregistered_aliases=[],` の行だけを消します。便1で外した項目のため、残すと試験が落ちます。
3. frontend で `npm ci`、`npm run generate:api-types` を流します。
4. frontend で `node scripts/check-uncalled-api.js --write` を流します。scripts/uncalled-api-baseline.json に増える道は `/api/v1/staff/join-invites/{invite_id}/reissue` の1本だけのはずです。ほかに増減があれば `BLOCKED:` です。
5. その行の理由を次にします。「画面からは呼ばない。docs/handoff/staff-invite-cleanup/design.md で残すと決めた。消すなら別の PR」
6. docs/handoff/remove-supplier-aliases/card-1d.md を新しく作り、この【2/3】と【3/3】の中身を書きます。
7. docs/handoff/remove-supplier-aliases/result.md の末尾に、結果を短く追記します。

触ってよいのは、この4ファイルだけです。

## 確かめと送信

- 試験の環境は、作業場所の外に `python3.12 -m venv` で作ります。`python3 -m venv` は見張りに止められます。その venv の pip で backend の requirements を入れます。
- backend で、その venv の python を使い `python -m pytest tests/test_pdf_date_jst.py tests/test_po_renderer.py -q` を流します。
- frontend で `npm run check:uncalled-api` を流します。
- 落ちたら `BLOCKED:` です。
- git は1命令ずつ。文はファイルに書き `git commit -F` で渡します。末尾に `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>` を付けます。
- push は `git push -u origin release/remove-supplier-aliases` を単独で流します。force push はしません。
- 最後に、試験と確認の結果の行と `git log origin/release/remove-supplier-aliases -2 --stat` を貼ります。最後の行に DONE か BLOCKED: か NEEDS_DECISION: を書きます。

END OF CARD
