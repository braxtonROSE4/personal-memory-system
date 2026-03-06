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
import { search, searchWithinSource, getFileContent, getJsonlContent, closeDb } from "./search.js";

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

搜索范围覆盖两个数据源：
- 📚知识库（高权重）：经验教训、个人偏好、写作风格、知识索引、参考资料
- 📝对话历史（低权重）：过往对话中的具体讨论内容，可溯源到原始会话

搜索技巧：
- 中文用 2-4 字短词效果最好（如"增长策略"而非"关于用户增长的策略方法论"）
- 多个关键词用空格分隔（如"PRD 写作 经验"）
- 搜索不到时，换同义词或更短的关键词
- 用 memory_get(path=".") 浏览目录结构

分层检索：会话摘要结果会附带来源路径（transcriptRef），可用 memory_search_context 在该来源内深入搜索，或用 memory_get 直接查看完整对话。`,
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

      const formatted = results
        .map(
          (r, i) => {
            const sourceLabel = r.sourceType === "cc_history" ? "📝对话历史" : "📚知识库";
            let header = `### ${i + 1}. [${sourceLabel}] ${r.path}:${r.lineStart}-${r.lineEnd} (score: ${r.score}, ${r.source})`;
            if (r.transcriptRef) {
              header += `\n> 📋 来源会话: ${r.transcriptRef} — 可用 \`memory_search_context(source="${r.transcriptRef}", query="...")\` 深入搜索`;
            }
            return `${header}\n\n${r.text}`;
          }
        )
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

// ── Tool: memory_get ──────────────────────────────────────
server.tool(
  "memory_get",
  `精确读取知识库文件或会话记录。配合 memory_search 使用：先搜索定位，再精读上下文。
- 普通文件：path 为相对路径（如 _me/lessons.md）
- 会话记录：path 为 cc:// 路径（如 cc://project/session.jsonl），自动格式化为可读对话
- 传入目录路径会返回文件列表`,
  {
    path: z.string().describe("文件相对路径（如 _me/lessons.md）或 cc:// 路径"),
    from: z
      .number()
      .optional()
      .describe("起始行号（从 1 开始），不填则读取全文。cc:// 路径时为起始消息编号"),
    lines: z
      .number()
      .optional()
      .describe("读取行数，不填则从 from 到文件末尾。cc:// 路径时为消息条数"),
  },
  async ({ path, from, lines }) => {
    try {
      // cc:// 虚拟路径 → 格式化 JSONL 对话
      if (path.startsWith("cc://")) {
        const content = getJsonlContent(path, from, lines);
        if (content === null) {
          return {
            content: [
              {
                type: "text" as const,
                text: `对话记录不存在或无法读取: ${path}\n\n提示：cc:// 路径指向 Claude Code 原始会话记录，文件可能已被清理。`,
              },
            ],
            isError: true,
          };
        }
        return {
          content: [
            {
              type: "text" as const,
              text: content,
            },
          ],
        };
      }

      // 原有逻辑：普通文件路径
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

      const header = from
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

// ── Tool: memory_search_context ──────────────────────────
server.tool(
  "memory_search_context",
  `在指定来源文件内搜索。用于从 memory_search 的模糊结果中深入某个特定文件。

典型用法：memory_search 返回结果后，对感兴趣的来源做二次精确搜索。`,
  {
    source: z.string().describe("来源文件路径（memory_search 结果中的 path 或 transcriptRef）"),
    query: z.string().describe("在该文件内搜索的关键词"),
    maxResults: z.number().optional().default(5).describe("返回结果数量上限，默认 5"),
  },
  async ({ source, query, maxResults }) => {
    if (!indexReady) {
      return { content: [{ type: "text" as const, text: "索引正在构建，请稍后再试。" }] };
    }
    const results = searchWithinSource(source, query, maxResults);
    if (results.length === 0) {
      return { content: [{ type: "text" as const,
        text: `在 ${source} 中未找到与 "${query}" 相关的内容。\n可用 memory_get(path="${source}") 直接读取。` }] };
    }
    const formatted = results.map((r, i) => {
      const label = r.sourceType === "cc_history" ? "📝对话历史" : "📚知识库";
      return `### ${i + 1}. [${label}] ${r.path}:${r.lineStart}-${r.lineEnd} (score: ${r.score})\n\n${r.text}`;
    }).join("\n\n---\n\n");
    return { content: [{ type: "text" as const, text: `在 ${source} 中找到 ${results.length} 条结果：\n\n${formatted}` }] };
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
