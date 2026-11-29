"""ADR-1094: 電話秘書の受付（MCP の窓口）を VPS の容器に移したもの。

移植元: /root/phone-secretary-mcp/server.py・oauth.py（端末内 Termux で稼働中）。
標準ライブラリのみで動く。backend の他の app.* モジュールは import しない
（DB・redis に触らないことが検査対象のため）。
"""
