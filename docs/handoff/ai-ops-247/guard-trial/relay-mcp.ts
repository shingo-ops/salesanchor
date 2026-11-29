// relay-mcp.ts — 守衛の試し用の中継の道具（MCP・標準入出力・道具 1 つ relay_ping）
// 出どころ（台本の頭）:
//  - Bun の fetch の unix: と Bun.serve の unix: は、設計 guard-placement-design.md §2-3 が
//    bun.com/docs/runtime/http/server「Unix domain sockets」を出どころにしている。
//    この台本を作ったクラウドでは bun.com と modelcontextprotocol.io に繋がらず（名前が引けない）、
//    公式資料を直接は開けなかった（未確認）。代わりに Bun 1.4.4 の手元の実行で形を確かめた（README の確かめ欄）。
//  - MCP の標準入出力: 1 行 1 メッセージの JSON-RPC。initialize → notifications/initialized → tools/list → tools/call。
//    これも公式の仕様の頁（modelcontextprotocol.io の transports）を開けていない（未確認）。手元では
//    initialize → tools/list → tools/call の JSON-RPC を標準入力へ流して返事の形だけ確かめた。
//    Claude Code が実際に読み込めるかは試し T-g1b でサーバーで確かめる。
// 標準出力には JSON-RPC 以外を書かない（ログは標準エラーへ）。

const SOCK = process.env.RELAY_SOCK ?? "/run/ops-relay-trial/guard.sock";
const PROTOCOL = "2025-06-18";

function send(msg: unknown): void {
  process.stdout.write(JSON.stringify(msg) + "\n");
}

async function relayPing(): Promise<string> {
  const res = await fetch("http://localhost/ping", { unix: SOCK } as RequestInit);
  return await res.text();
}

async function handle(line: string): Promise<void> {
  let req: { id?: number | string; method?: string; params?: { name?: string; protocolVersion?: string } };
  try {
    req = JSON.parse(line);
  } catch {
    return;
  }
  const { id, method } = req;
  if (id === undefined) return; // 通知（notifications/initialized など）には返事しない
  if (method === "initialize") {
    send({
      jsonrpc: "2.0",
      id,
      result: {
        protocolVersion: req.params?.protocolVersion ?? PROTOCOL,
        capabilities: { tools: {} },
        serverInfo: { name: "relay", version: "0.0.1" },
      },
    });
  } else if (method === "tools/list") {
    send({
      jsonrpc: "2.0",
      id,
      result: {
        tools: [
          {
            name: "relay_ping",
            description: "中継へ 1 回つなぎ、返ってきた文をそのまま返す。引数なし。",
            inputSchema: { type: "object", properties: {}, additionalProperties: false },
          },
        ],
      },
    });
  } else if (method === "tools/call") {
    if (req.params?.name !== "relay_ping") {
      send({ jsonrpc: "2.0", id, error: { code: -32602, message: "unknown tool" } });
      return;
    }
    try {
      const text = await relayPing();
      send({ jsonrpc: "2.0", id, result: { content: [{ type: "text", text }], isError: false } });
    } catch (e) {
      send({
        jsonrpc: "2.0",
        id,
        result: { content: [{ type: "text", text: "relay_ping failed: " + String(e) }], isError: true },
      });
    }
  } else if (method === "ping") {
    send({ jsonrpc: "2.0", id, result: {} });
  } else {
    send({ jsonrpc: "2.0", id, error: { code: -32601, message: "method not found" } });
  }
}

let buf = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk: string) => {
  buf += chunk;
  let i: number;
  while ((i = buf.indexOf("\n")) >= 0) {
    const line = buf.slice(0, i).trim();
    buf = buf.slice(i + 1);
    if (line) void handle(line);
  }
});
process.stdin.on("end", () => process.exit(0));
