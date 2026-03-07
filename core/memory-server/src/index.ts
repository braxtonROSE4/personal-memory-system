/**
 * MCP Server 入口 — memory_search + memory_get 工具
 *
 * 通过 stdio 传输与 Claude Code 通信
 * 使用 @modelcontextprotocol/sdk v1 API
 */
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { execSync, spawn } from "child_process";
import { existsSync } from "fs";
import { join, dirname, resolve } from "path";
import { fileURLToPath } from "url";
import Database from "better-sqlite3";
import { search, searchInFile, getFileContent, closeDb } from "./search.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const PROJECT_DIR = resolve(
  process.env.CLAUDE_PROJECT_DIR || join(__dirname, "../../../..")
);
const DB_PATH = join(PROJECT_DIR, ".claude", "memory", "index.sqlite");

const server = new McpServer({
  name: "memory-search",
  version: "1.0.0",
});

// ── Tool: memory_search ──────────────────────────────────
server.tool(
  "memory_search",
  `搜索个人知识库和会话记忆。自动处理中文分词，支持语义搜索（需 OPENAI_API_KEY）。

搜索技巧：
- 中文用 2-4 字短词效果最好（如"增长策略"而非"关于用户增长的策略方法论"）
- 多个关键词用空格分隔（如"PRD 写作 经验"）
- 搜索不到时，换同义词或更短的关键词
- 用 memory_get(path=".") 浏览目录结构`,
  {
    query: z.string().describe("搜索关键词，中文用2-4字短词，多词用空格分隔"),
    maxResults: z
      .number()
      .optional()
      .default(5)
      .describe("返回结果数量上限，默认 5"),
    minScore: z
      .number()
      .optional()
      .default(0.1)
      .describe("最低分数阈值，默认 0.1"),
  },
  async ({ query, maxResults, minScore }) => {
    try {
      if (!indexReady) {
        return {
          content: [
            {
              type: "text" as const,
              text: "知识库索引正在后台构建，请稍后再试。",
            },
          ],
        };
      }

      const results = await search(query, maxResults, minScore);

      if (results.length === 0) {
        return {
          content: [
            {
              type: "text" as const,
              text: `未找到与 "${query}" 相关的内容。建议：\n` +
                `1. 中文请用 2-4 字短词（如"产品 经验"而非"产品项目经验"）\n` +
                `2. 尝试同义词或更宽泛的关键词\n` +
                `3. 用 memory_get(path=".") 浏览目录结构`,
            },
          ],
        };
      }

      // Look up transcript refs for session summaries
      const sessionRefMap = new Map<string, string>();
      try {
        const refDb = new Database(DB_PATH, { readonly: true });
        const getRef = refDb.prepare(
          "SELECT transcript_ref FROM session_refs WHERE summary_path = ?"
        );
        for (const r of results) {
          if (r.path.includes("sessions/") && r.sourceType === "pms") {
            const row = getRef.get(r.path) as { transcript_ref: string } | undefined;
            if (row) sessionRefMap.set(r.path, row.transcript_ref);
          }
        }
        refDb.close();
      } catch (_) {
        // non-fatal: just skip transcript refs
      }

      const formatted = results
        .map((r, i) => {
          const label = r.sourceType === "cc_history" ? "[💬对话历史]" : "[📚知识库]";
          let header = `### ${i + 1}. ${label} ${r.path}:${r.lineStart}-${r.lineEnd} (score: ${r.score}, ${r.source})`;
          const transcriptRef = sessionRefMap.get(r.path);
          if (transcriptRef) {
            header += `\n> 📋 来源会话: ${transcriptRef}\n> — 可用 memory_search_context(source="${transcriptRef}", query="...") 深入搜索`;
          }
          return `${header}\n\n${r.text}`;
        })
        .join("\n\n---\n\n");

      return {
        content: [
          {
            type: "text" as const,
            text: `找到 ${results.length} 条相关结果：\n\n${formatted}`,
          },
        ],
      };
    } catch (e) {
      return {
        content: [
          {
            type: "text" as const,
            text: `搜索出错: ${e instanceof Error ? e.message : String(e)}`,
          },
        ],
        isError: true,
      };
    }
  }
);

// ── Tool: memory_search_context ─────────────────────────
server.tool(
  "memory_search_context",
  "在指定文件内搜索相关内容。配合 memory_search 使用：memory_search 找到相关会话后，用本工具在该会话内深入搜索特定话题。",
  {
    source: z
      .string()
      .describe(
        '文件路径或 cc:// 对话路径。如 cc://-Users-lisikai-Desktop-----/abc.jsonl'
      ),
    query: z.string().describe("搜索关键词"),
    maxResults: z
      .number()
      .optional()
      .default(5)
      .describe("返回结果数量上限"),
  },
  async ({ source, query, maxResults }) => {
    try {
      if (!indexReady) {
        return {
          content: [
            {
              type: "text" as const,
              text: "知识库索引正在后台构建，请稍后再试。",
            },
          ],
        };
      }

      const results = searchInFile(source, query, maxResults);

      if (results.length === 0) {
        return {
          content: [
            {
              type: "text" as const,
              text: `在 "${source}" 中未找到与 "${query}" 相关的内容。\n可能原因：\n1. 该文件尚未被索引\n2. 关键词不匹配，尝试换同义词\n3. 文件路径不正确`,
            },
          ],
        };
      }

      const formatted = results
        .map(
          (r, i) =>
            `### ${i + 1}. 行 ${r.lineStart}-${r.lineEnd} (score: ${r.score})\n\n${r.text}`
        )
        .join("\n\n---\n\n");

      return {
        content: [
          {
            type: "text" as const,
            text: `在 "${source}" 中找到 ${results.length} 条相关结果：\n\n${formatted}`,
          },
        ],
      };
    } catch (e) {
      return {
        content: [
          {
            type: "text" as const,
            text: `搜索出错: ${e instanceof Error ? e.message : String(e)}`,
          },
        ],
        isError: true,
      };
    }
  }
);

// ── Tool: memory_get ──────────────────────────────────────
server.tool(
  "memory_get",
  "精确读取知识库文件的指定行范围。配合 memory_search 使用：先搜索定位，再精读上下文。支持 cc:// 路径读取格式化后的对话历史记录（如 cc://-Users-lisikai-Desktop-----/sessionId.jsonl）。path 必须是文件路径（如 _me/lessons.md）或 cc:// 路径，传入目录路径会返回文件列表。",
  {
    path: z.string().describe("文件相对路径（如 _me/lessons.md）或 cc:// 对话路径（如 cc://projectDir/session.jsonl）"),
    from: z
      .number()
      .optional()
      .describe("起始行号（从 1 开始），不填则读取全文。cc:// 路径时为起始消息序号"),
    lines: z
      .number()
      .optional()
      .describe("读取行数，不填则从 from 到文件末尾。cc:// 路径时为消息条数"),
  },
  async ({ path, from, lines }) => {
    try {
      const content = getFileContent(path, from, lines);

      if (content === null) {
        return {
          content: [
            {
              type: "text" as const,
              text: `文件不存在: ${path}`,
            },
          ],
          isError: true,
        };
      }

      // 目录列表：正常返回，不标记 isError
      if (content.startsWith("[目录]")) {
        return {
          content: [
            {
              type: "text" as const,
              text: content,
            },
          ],
        };
      }

      const header = path.startsWith("cc://")
        ? `## 会话记录: ${path}`
        : from
        ? `## ${path} (行 ${from}-${from + (lines || 0)})`
        : `## ${path}`;

      return {
        content: [
          {
            type: "text" as const,
            text: `${header}\n\n${content}`,
          },
        ],
      };
    } catch (e) {
      return {
        content: [
          {
            type: "text" as const,
            text: `读取出错: ${e instanceof Error ? e.message : String(e)}`,
          },
        ],
        isError: true,
      };
    }
  }
);

// ── 启动健康检查 ──────────────────────────────────────────
let indexReady = false;
let indexBuilding = false;

function spawnIndexer(extra?: string): void {
  if (indexBuilding) return;
  indexBuilding = true;
  const args = [join(__dirname, "indexer.js")];
  if (extra) args.push(extra);
  const child = spawn("node", args, {
    env: { ...process.env, CLAUDE_PROJECT_DIR: PROJECT_DIR },
    stdio: "pipe",
    detached: true,
  });
  child.on("close", (code) => {
    indexBuilding = false;
    if (code === 0) indexReady = true;
  });
  child.unref();
}

function ensureIndex(): void {
  try {
    if (!existsSync(DB_PATH)) {
      console.error("[memory-search] DB 不存在，后台运行初始索引...");
      spawnIndexer();
      return;
    }
    // 健康检查：有 chunks 吗？
    const db = new Database(DB_PATH, { readonly: true });
    const row = db.prepare("SELECT COUNT(*) as cnt FROM chunks").get() as {
      cnt: number;
    };
    db.close();
    if (row.cnt === 0) {
      console.error("[memory-search] DB 为空，后台运行重建索引...");
      spawnIndexer("--force");
    } else {
      indexReady = true;
      console.error(`[memory-search] 健康检查通过：${row.cnt} chunks`);
    }
  } catch (e) {
    console.error("[memory-search] 健康检查失败（非致命）:", e);
  }
}

// ── 启动 ──────────────────────────────────────────────────
async function main() {
  ensureIndex();
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("[memory-search] MCP Server started on stdio");
}

main().catch((e) => {
  console.error("[memory-search] Fatal:", e);
  process.exit(1);
});

// 清理
process.on("SIGINT", () => {
  closeDb();
  process.exit(0);
});
process.on("SIGTERM", () => {
  closeDb();
  process.exit(0);
});
