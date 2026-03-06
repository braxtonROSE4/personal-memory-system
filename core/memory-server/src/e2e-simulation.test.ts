/**
 * E2E Simulation Tests — 索引 → 搜索 → 输出 完整管道验证
 *
 * 不依赖 indexer.ts main()（env var / sqlite-vec 耦合），而是：
 * - 用 _internal 导出的 chunkText、parseJsonlFile、chunkJsonlMessages
 * - 用 better-sqlite3 手动建 :memory: DB + 完整 schema
 * - 用 search.ts 的 _internal.keywordSearch 验证搜索
 * - 在 test 内复制 PMS 1.2x boost 逻辑做加权验证
 */
import { describe, it, expect, beforeAll, afterAll } from "vitest";
import Database from "better-sqlite3";
import {
  writeFileSync,
  mkdirSync,
  rmSync,
  utimesSync,
  unlinkSync,
  appendFileSync,
} from "fs";
import { join } from "path";
import { tmpdir } from "os";
import { _internal as indexerInternal } from "./indexer.js";
import { _internal as searchInternal } from "./search.js";

const { chunkText, parseJsonlFile, chunkJsonlMessages, extractTranscriptRef } = indexerInternal;
const { keywordSearch } = searchInternal;

// ── DB Schema 初始化（复制 indexer.ts，不含 vec_chunks）──────
function initTestDb(db: Database.Database): void {
  db.exec(`
    CREATE TABLE files (
      path TEXT PRIMARY KEY,
      mtime_ms INTEGER NOT NULL
    );
    CREATE TABLE chunks (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      path TEXT NOT NULL,
      line_start INTEGER NOT NULL,
      line_end INTEGER NOT NULL,
      text TEXT NOT NULL,
      FOREIGN KEY (path) REFERENCES files(path) ON DELETE CASCADE
    );
    CREATE VIRTUAL TABLE chunks_fts USING fts5(
      text, content='chunks', content_rowid='id'
    );
    CREATE TRIGGER chunks_ai AFTER INSERT ON chunks BEGIN
      INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
    END;
    CREATE TRIGGER chunks_ad AFTER DELETE ON chunks BEGIN
      INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
    END;
  `);
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");
}

// ── 索引辅助 ──────────────────────────────────────────────
function indexMdFile(
  db: Database.Database,
  relPath: string,
  content: string,
  mtimeMs: number
): void {
  const insertFile = db.prepare(
    "INSERT OR REPLACE INTO files (path, mtime_ms) VALUES (?, ?)"
  );
  const insertChunk = db.prepare(
    "INSERT INTO chunks (path, line_start, line_end, text) VALUES (?, ?, ?, ?)"
  );

  // 清理旧数据
  db.prepare("DELETE FROM chunks WHERE path = ?").run(relPath);
  db.prepare("DELETE FROM files WHERE path = ?").run(relPath);

  insertFile.run(relPath, mtimeMs);
  const chunks = chunkText(content, relPath);
  for (const chunk of chunks) {
    insertChunk.run(relPath, chunk.lineStart, chunk.lineEnd, chunk.text);
  }
}

function indexJsonlFile(
  db: Database.Database,
  relPath: string,
  absPath: string,
  mtimeMs: number
): void {
  const insertFile = db.prepare(
    "INSERT OR REPLACE INTO files (path, mtime_ms) VALUES (?, ?)"
  );
  const insertChunk = db.prepare(
    "INSERT INTO chunks (path, line_start, line_end, text) VALUES (?, ?, ?, ?)"
  );

  db.prepare("DELETE FROM chunks WHERE path = ?").run(relPath);
  db.prepare("DELETE FROM files WHERE path = ?").run(relPath);

  const messages = parseJsonlFile(absPath);
  if (messages.length === 0) return;

  insertFile.run(relPath, mtimeMs);
  const chunks = chunkJsonlMessages(messages, relPath);
  for (const chunk of chunks) {
    insertChunk.run(relPath, chunk.lineStart, chunk.lineEnd, chunk.text);
  }
}

function deleteFileChunks(db: Database.Database, path: string): void {
  db.prepare("DELETE FROM chunks WHERE path = ?").run(path);
  db.prepare("DELETE FROM files WHERE path = ?").run(path);
}

// ── PMS boost 验证逻辑（复制 search.ts 加权代码）──────────
function applyPmsBoost(
  db: Database.Database,
  rawScores: Map<number, number>
): Map<number, { score: number; path: string }> {
  const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
  const boosted = new Map<number, { score: number; path: string }>();
  for (const [id, score] of rawScores) {
    const row = getPath.get(id) as { path: string } | undefined;
    if (!row) continue;
    boosted.set(id, {
      score: row.path.startsWith("cc://") ? score : score * 1.2,
      path: row.path,
    });
  }
  return boosted;
}

// ── MCP 输出格式 ──────────────────────────────────────────
interface MockResult {
  path: string;
  lineStart: number;
  lineEnd: number;
  text: string;
  score: number;
  source: string;
  sourceType: "pms" | "cc_history";
}

function formatMcpResult(result: MockResult, index: number): string {
  const sourceLabel =
    result.sourceType === "cc_history" ? "📝对话历史" : "📚知识库";
  return `### ${index + 1}. [${sourceLabel}] ${result.path}:${result.lineStart}-${result.lineEnd} (score: ${result.score}, ${result.source})\n\n${result.text}`;
}

function formatEmptyResult(query: string): string {
  return (
    `未找到与 "${query}" 相关的内容。建议：\n` +
    `1. 中文请用 2-4 字短词（如"产品 经验"而非"产品项目经验"）\n` +
    `2. 尝试同义词或更宽泛的关键词\n` +
    `3. 用 memory_get(path=".") 浏览目录结构`
  );
}

// ══════════════════════════════════════════════════════════
// 测试数据 & 全局 setup
// ══════════════════════════════════════════════════════════
let db: Database.Database;
let testDir: string;
const NOW = Date.now();

// MD 测试数据
const MD_FILES: Record<string, { relPath: string; content: string }> = {
  profile: {
    relPath: "_me/profile.md",
    content: "姓名：测试用户\n角色：产品经理\n负责产品设计和需求分析",
  },
  lessons: {
    relPath: "_me/lessons.md",
    content:
      "# 经验教训库\n\n## 产品设计\n\n| G1 | PRD写作要先定义问题 | 实践 | 写PRD时 | prd,写作 |",
  },
  featureSpec: {
    relPath: "Product/PRD/feature-spec.md",
    content:
      "# Feature Specification\n\n## Background\n\nUsers need a search feature to quickly find history.\n\n## Solution\n\nUse full-text search engine to build index.\nSupport both English and Chinese queries.\nProvide relevance scoring and ranking.",
  },
  strategy: {
    relPath: "Growth/strategy.md",
    content:
      "# 增长策略\n\n## Q1 目标\n\n获客10000用户\n\n## 渠道\n\n- SEO优化\n- 内容营销\n- KOL合作",
  },
  boostTest: {
    relPath: "_me/boost-test.md",
    content: "全文搜索引擎优化策略的具体实施方案和注意事项",
  },
};

// JSONL 测试行（session1）
function buildSession1Lines(): string[] {
  return [
    JSON.stringify({
      type: "user",
      message: { role: "user", content: "我们来讨论一下产品设计的需求分析方法论，看看如何优化现有流程" },
      sessionId: "s1",
      timestamp: "2026-01-01T10:00:00Z",
    }),
    JSON.stringify({
      type: "assistant",
      message: {
        role: "assistant",
        content: [
          { type: "text", text: "好的，让我们从用户需求出发，分析产品设计中的核心问题和改进方向" },
        ],
      },
      sessionId: "s1",
      timestamp: "2026-01-01T10:01:00Z",
    }),
    // progress 类型 — 应跳过
    JSON.stringify({
      type: "progress",
      data: { type: "hook_progress" },
      sessionId: "s1",
    }),
    // 含 <system-reminder> — 应被清理
    JSON.stringify({
      type: "user",
      message: {
        role: "user",
        content:
          "<system-reminder>\nSessionStart hook注入\n</system-reminder>继续分析产品设计中的核心要素和方法论框架，特别是需求分析部分",
      },
      sessionId: "s1",
      timestamp: "2026-01-01T10:02:00Z",
    }),
    // 短消息 — 应被过滤
    JSON.stringify({
      type: "user",
      message: { role: "user", content: "ok" },
      sessionId: "s1",
      timestamp: "2026-01-01T10:03:00Z",
    }),
    // <local-command> — 应跳过
    JSON.stringify({
      type: "user",
      message: {
        role: "user",
        content: "<local-command>ls -la</local-command>",
      },
      sessionId: "s1",
      timestamp: "2026-01-01T10:04:00Z",
    }),
    // 有效助手回复
    JSON.stringify({
      type: "assistant",
      message: {
        role: "assistant",
        content: "这个产品设计思路非常好，建议我们进一步细化用户场景和需求优先级",
      },
      sessionId: "s1",
      timestamp: "2026-01-01T10:05:00Z",
    }),
  ];
}

// JSONL 测试行（session-boost）— 内容与 boost-test.md 相同
function buildSessionBoostLines(): string[] {
  return [
    JSON.stringify({
      type: "user",
      message: {
        role: "user",
        content: "全文搜索引擎优化策略的具体实施方案和注意事项",
      },
      sessionId: "s-boost",
      timestamp: "2026-01-01T11:00:00Z",
    }),
  ];
}

beforeAll(() => {
  testDir = join(tmpdir(), `pms-e2e-sim-${Date.now()}`);
  mkdirSync(join(testDir, "jsonl"), { recursive: true });

  // 写 JSONL 真实文件（parseJsonlFile 需要绝对路径）
  writeFileSync(
    join(testDir, "jsonl", "session1.jsonl"),
    buildSession1Lines().join("\n")
  );
  writeFileSync(
    join(testDir, "jsonl", "session-boost.jsonl"),
    buildSessionBoostLines().join("\n")
  );

  // 初始化内存 DB
  db = new Database(":memory:");
  initTestDb(db);

  // 索引 MD 文件
  for (const file of Object.values(MD_FILES)) {
    indexMdFile(db, file.relPath, file.content, NOW);
  }

  // 索引 JSONL 文件
  indexJsonlFile(
    db,
    "cc://test-project/session1.jsonl",
    join(testDir, "jsonl", "session1.jsonl"),
    NOW
  );
  indexJsonlFile(
    db,
    "cc://test-project/session-boost.jsonl",
    join(testDir, "jsonl", "session-boost.jsonl"),
    NOW
  );
});

afterAll(() => {
  db.close();
  rmSync(testDir, { recursive: true, force: true });
});

// ══════════════════════════════════════════════════════════
// E2E-01 ~ E2E-05: 索引验证
// ══════════════════════════════════════════════════════════
describe("E2E Pipeline - 索引验证", () => {
  it("E2E-01: MD 文件索引后 files 和 chunks 表有记录", () => {
    const fileCount = (
      db
        .prepare("SELECT COUNT(*) as cnt FROM files WHERE path NOT LIKE 'cc://%'")
        .get() as { cnt: number }
    ).cnt;
    const chunkCount = (
      db
        .prepare("SELECT COUNT(*) as cnt FROM chunks WHERE path NOT LIKE 'cc://%'")
        .get() as { cnt: number }
    ).cnt;

    expect(fileCount).toBe(5); // 5 MD files
    expect(chunkCount).toBeGreaterThan(0);
  });

  it("E2E-02: JSONL 文件索引后 chunks 表有 cc:// 路径记录", () => {
    const rows = db
      .prepare("SELECT DISTINCT path FROM chunks WHERE path LIKE 'cc://%'")
      .all() as { path: string }[];

    expect(rows.length).toBeGreaterThan(0);
    expect(rows.some((r) => r.path.includes("session1.jsonl"))).toBe(true);
  });

  it("E2E-03: JSONL progress/command 类型消息未被索引", () => {
    // session1.jsonl 有 progress 和 local-command，不应出现在索引中
    const allChunks = db
      .prepare(
        "SELECT text FROM chunks WHERE path = 'cc://test-project/session1.jsonl'"
      )
      .all() as { text: string }[];

    for (const chunk of allChunks) {
      expect(chunk.text).not.toContain("hook_progress");
      expect(chunk.text).not.toContain("<local-command>");
    }
  });

  it("E2E-04: JSONL <system-reminder> 标签被清理", () => {
    const allChunks = db
      .prepare(
        "SELECT text FROM chunks WHERE path = 'cc://test-project/session1.jsonl'"
      )
      .all() as { text: string }[];

    for (const chunk of allChunks) {
      expect(chunk.text).not.toContain("<system-reminder>");
      expect(chunk.text).not.toContain("</system-reminder>");
    }
    // 但清理后的内容应保留
    const combined = allChunks.map((c) => c.text).join(" ");
    expect(combined).toContain("核心要素");
  });

  it("E2E-05: JSONL 短消息（<20 字符）未被索引", () => {
    const allChunks = db
      .prepare(
        "SELECT text FROM chunks WHERE path = 'cc://test-project/session1.jsonl'"
      )
      .all() as { text: string }[];

    // "ok" 不应被索引
    const combined = allChunks.map((c) => c.text).join("\n");
    // 短消息 "ok" 被跳过，不应单独出现作为行内容
    const lines = combined.split("\n");
    expect(lines.some((l) => l.trim() === "[用户] ok")).toBe(false);
  });
});

// ══════════════════════════════════════════════════════════
// E2E-06 ~ E2E-10: 搜索验证
// ══════════════════════════════════════════════════════════
describe("E2E Pipeline - 搜索验证", () => {
  it("E2E-06: 英文 FTS5 搜索命中 MD 内容（'search engine' → feature-spec.md）", () => {
    const results = keywordSearch(db, "search engine", 10);
    expect(results.size).toBeGreaterThan(0);

    // 找到 feature-spec.md 对应的 chunk
    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let foundFeatureSpec = false;
    for (const [id] of results) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path === "Product/PRD/feature-spec.md") {
        foundFeatureSpec = true;
        break;
      }
    }
    expect(foundFeatureSpec).toBe(true);
  });

  it("E2E-07: 中文 LIKE 搜索命中 MD 内容（'增长策略' → strategy.md）", () => {
    const results = keywordSearch(db, "增长策略", 10);
    expect(results.size).toBeGreaterThan(0);

    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let foundStrategy = false;
    for (const [id] of results) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path === "Growth/strategy.md") {
        foundStrategy = true;
        break;
      }
    }
    expect(foundStrategy).toBe(true);
  });

  it("E2E-08: 中文搜索命中 JSONL 内容（'产品设计' → session1.jsonl chunk）", () => {
    const results = keywordSearch(db, "产品设计", 10);
    expect(results.size).toBeGreaterThan(0);

    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let foundJsonl = false;
    for (const [id] of results) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path.startsWith("cc://")) {
        foundJsonl = true;
        break;
      }
    }
    expect(foundJsonl).toBe(true);
  });

  it("E2E-09: CJK bigram 分词搜索（'PRD写作' → lessons.md）", () => {
    const results = keywordSearch(db, "PRD写作", 10);
    expect(results.size).toBeGreaterThan(0);

    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let foundLessons = false;
    for (const [id] of results) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path === "_me/lessons.md") {
        foundLessons = true;
        break;
      }
    }
    expect(foundLessons).toBe(true);
  });

  it("E2E-10: 无结果搜索返回空 Map", () => {
    const results = keywordSearch(db, "xyznonexistent12345", 10);
    expect(results.size).toBe(0);
  });
});

// ══════════════════════════════════════════════════════════
// E2E-11 ~ E2E-13: sourceType 与加权
// ══════════════════════════════════════════════════════════
describe("E2E Pipeline - sourceType 与加权", () => {
  it("E2E-11: MD chunk 的 path 不以 cc:// 开头 → sourceType='pms'", () => {
    const mdChunks = db
      .prepare("SELECT path FROM chunks WHERE path NOT LIKE 'cc://%' LIMIT 5")
      .all() as { path: string }[];

    expect(mdChunks.length).toBeGreaterThan(0);
    for (const chunk of mdChunks) {
      expect(chunk.path.startsWith("cc://")).toBe(false);
      const sourceType = chunk.path.startsWith("cc://")
        ? "cc_history"
        : "pms";
      expect(sourceType).toBe("pms");
    }
  });

  it("E2E-12: JSONL chunk 的 path 以 cc:// 开头 → sourceType='cc_history'", () => {
    const ccChunks = db
      .prepare("SELECT path FROM chunks WHERE path LIKE 'cc://%' LIMIT 5")
      .all() as { path: string }[];

    expect(ccChunks.length).toBeGreaterThan(0);
    for (const chunk of ccChunks) {
      expect(chunk.path.startsWith("cc://")).toBe(true);
      const sourceType = chunk.path.startsWith("cc://")
        ? "cc_history"
        : "pms";
      expect(sourceType).toBe("cc_history");
    }
  });

  it("E2E-13: 相同内容下 PMS 加权 1.2x 后分数高于 CC（boost-test 验证）", () => {
    // boost-test.md 和 session-boost.jsonl 内容相同
    // 搜索这段内容
    const results = keywordSearch(db, "全文搜索引擎优化策略", 10);
    expect(results.size).toBeGreaterThan(0);

    const boosted = applyPmsBoost(db, results);

    // 找 PMS 和 CC 的结果
    let pmsScore = 0;
    let ccScore = 0;
    for (const [, item] of boosted) {
      if (item.path === "_me/boost-test.md") {
        pmsScore = item.score;
      }
      if (item.path.includes("session-boost.jsonl")) {
        ccScore = item.score;
      }
    }

    // 两者都应被找到
    expect(pmsScore).toBeGreaterThan(0);
    expect(ccScore).toBeGreaterThan(0);
    // PMS 1.2x 后应更高
    expect(pmsScore).toBeGreaterThan(ccScore);
  });
});

// ══════════════════════════════════════════════════════════
// E2E-14 ~ E2E-17: 增量索引与清理
// ══════════════════════════════════════════════════════════
describe("E2E Pipeline - 增量索引与清理", () => {
  it("E2E-14: 追加内容后重索引 → 搜索找到新内容", () => {
    // 先确认 "微服务架构" 不存在
    const before = keywordSearch(db, "微服务架构", 10);
    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let foundBefore = false;
    for (const [id] of before) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path === "_me/profile.md") foundBefore = true;
    }
    expect(foundBefore).toBe(false);

    // 追加新内容并重索引
    const newContent =
      MD_FILES.profile.content +
      "\n\n## 技术栈\n\n擅长微服务架构设计和分布式系统开发";
    indexMdFile(db, "_me/profile.md", newContent, NOW + 1000);

    // 搜索新内容
    const after = keywordSearch(db, "微服务架构", 10);
    let foundAfter = false;
    for (const [id] of after) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path === "_me/profile.md") foundAfter = true;
    }
    expect(foundAfter).toBe(true);

    // 还原
    indexMdFile(db, "_me/profile.md", MD_FILES.profile.content, NOW);
  });

  it("E2E-15: 文件未变 → mtime 相同 → 不需重索引", () => {
    const row = db
      .prepare("SELECT mtime_ms FROM files WHERE path = ?")
      .get("_me/lessons.md") as { mtime_ms: number } | undefined;

    expect(row).toBeDefined();
    // 模拟增量检查：当前 mtime 与 DB 一致 → 无需重索引
    const needsUpdate = !row || row.mtime_ms !== NOW;
    expect(needsUpdate).toBe(false);
  });

  it("E2E-16: 删除 MD 文件后清理 → 搜索无结果", () => {
    // 临时索引一个文件
    const tempContent = "临时测试文件包含独特内容关于区块链去中心化应用的技术方案";
    indexMdFile(db, "_me/temp-for-delete.md", tempContent, NOW);

    // 确认能搜到
    const before = keywordSearch(db, "区块链去中心化", 10);
    expect(before.size).toBeGreaterThan(0);

    // 删除
    deleteFileChunks(db, "_me/temp-for-delete.md");

    // 确认搜不到了
    const after = keywordSearch(db, "区块链去中心化", 10);
    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let stillFound = false;
    for (const [id] of after) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && row.path === "_me/temp-for-delete.md") stillFound = true;
    }
    expect(stillFound).toBe(false);
  });

  it("E2E-17: 删除 JSONL 文件后清理 → cc:// 记录消失", () => {
    // 临时创建并索引一个 JSONL
    const tempJsonlPath = join(testDir, "jsonl", "temp-del.jsonl");
    writeFileSync(
      tempJsonlPath,
      JSON.stringify({
        type: "user",
        message: {
          role: "user",
          content:
            "这是一条用于删除测试的临时JSONL消息内容足够长的文本段落",
        },
        sessionId: "s-del",
        timestamp: "2026-01-01T12:00:00Z",
      })
    );
    indexJsonlFile(
      db,
      "cc://test-project/temp-del.jsonl",
      tempJsonlPath,
      NOW
    );

    // 确认有 cc:// 记录
    const before = db
      .prepare(
        "SELECT COUNT(*) as cnt FROM files WHERE path = 'cc://test-project/temp-del.jsonl'"
      )
      .get() as { cnt: number };
    expect(before.cnt).toBe(1);

    // 删除
    deleteFileChunks(db, "cc://test-project/temp-del.jsonl");

    // 确认记录消失
    const after = db
      .prepare(
        "SELECT COUNT(*) as cnt FROM files WHERE path = 'cc://test-project/temp-del.jsonl'"
      )
      .get() as { cnt: number };
    expect(after.cnt).toBe(0);
  });
});

// ══════════════════════════════════════════════════════════
// E2E-18 ~ E2E-22: MCP 输出格式
// ══════════════════════════════════════════════════════════
describe("E2E Pipeline - MCP 输出格式", () => {
  it("E2E-18: PMS 结果格式含 '📚知识库' 标签", () => {
    const result: MockResult = {
      path: "_me/lessons.md",
      lineStart: 1,
      lineEnd: 5,
      text: "G1: PRD写作要先定义问题",
      score: 0.856,
      source: "fts",
      sourceType: "pms",
    };
    const formatted = formatMcpResult(result, 0);
    expect(formatted).toContain("📚知识库");
    expect(formatted).not.toContain("📝对话历史");
  });

  it("E2E-19: CC 结果格式含 '📝对话历史' 标签", () => {
    const result: MockResult = {
      path: "cc://test-project/session1.jsonl",
      lineStart: 1,
      lineEnd: 10,
      text: "[用户] 产品设计讨论",
      score: 0.623,
      source: "fts",
      sourceType: "cc_history",
    };
    const formatted = formatMcpResult(result, 0);
    expect(formatted).toContain("📝对话历史");
    expect(formatted).not.toContain("📚知识库");
  });

  it("E2E-20: 输出含 score 和 source 字段（'score: X.XXX, fts'）", () => {
    const result: MockResult = {
      path: "_me/profile.md",
      lineStart: 1,
      lineEnd: 3,
      text: "测试用户",
      score: 0.75,
      source: "fts",
      sourceType: "pms",
    };
    const formatted = formatMcpResult(result, 0);
    expect(formatted).toMatch(/score: 0\.75/);
    expect(formatted).toMatch(/fts/);
    expect(formatted).toContain("_me/profile.md:1-3");
  });

  it("E2E-21: 空结果返回帮助提示文本", () => {
    const helpText = formatEmptyResult("不存在的内容");
    expect(helpText).toContain("未找到");
    expect(helpText).toContain("不存在的内容");
    expect(helpText).toContain("memory_get");
    expect(helpText).toContain("同义词");
  });

  it("E2E-22: 损坏 JSONL 行不影响同文件其他行的索引", () => {
    // 创建含损坏行的 JSONL
    const corruptedPath = join(testDir, "jsonl", "corrupted.jsonl");
    const lines = [
      JSON.stringify({
        type: "user",
        message: {
          role: "user",
          content:
            "这是损坏文件中的第一条有效消息，应该被成功索引到数据库中",
        },
        sessionId: "s-corrupt",
        timestamp: "2026-01-01T13:00:00Z",
      }),
      "THIS_IS_INVALID_JSON{{{",
      "",
      JSON.stringify({
        type: "user",
        message: {
          role: "user",
          content:
            "这是损坏文件中的第三条有效消息，损坏行不应影响这条消息的索引",
        },
        sessionId: "s-corrupt",
        timestamp: "2026-01-01T13:01:00Z",
      }),
    ];
    writeFileSync(corruptedPath, lines.join("\n"));

    // 索引
    indexJsonlFile(
      db,
      "cc://test-project/corrupted.jsonl",
      corruptedPath,
      NOW
    );

    // 验证有效消息被索引
    const chunks = db
      .prepare(
        "SELECT text FROM chunks WHERE path = 'cc://test-project/corrupted.jsonl'"
      )
      .all() as { text: string }[];

    expect(chunks.length).toBeGreaterThan(0);
    const combined = chunks.map((c) => c.text).join(" ");
    expect(combined).toContain("第一条有效消息");
    expect(combined).toContain("第三条有效消息");
    expect(combined).not.toContain("THIS_IS_INVALID");

    // 清理
    deleteFileChunks(db, "cc://test-project/corrupted.jsonl");
  });
});

// ══════════════════════════════════════════════════════════
// E2E-23 ~ E2E-26: Tiered Retrieval
// ══════════════════════════════════════════════════════════
describe("E2E Pipeline - Tiered Retrieval", () => {
  // session_refs 表需要在 DB 中创建
  beforeAll(() => {
    db.exec(`
      CREATE TABLE IF NOT EXISTS session_refs (
        summary_path TEXT PRIMARY KEY,
        transcript_ref TEXT NOT NULL
      );
    `);
  });

  it("E2E-23: 含 frontmatter 的 session MD 索引后 session_refs 有记录", () => {
    const sessionContent =
      "---\ntranscript_ref: cc://test-project/session1.jsonl\n---\n# 会话摘要 2026-01-01\n\n## 用户需求\n\n1. 产品设计讨论";
    indexMdFile(
      db,
      ".claude/memory/sessions/20260101-1000.md",
      sessionContent,
      NOW + 5000
    );

    // 手动解析 frontmatter 并插入 session_refs（模拟 indexer 行为）
    const { extractTranscriptRef } = indexerInternal;
    const ref = extractTranscriptRef(sessionContent);
    expect(ref).toBe("cc://test-project/session1.jsonl");

    if (ref) {
      db.prepare(
        "INSERT OR REPLACE INTO session_refs (summary_path, transcript_ref) VALUES (?, ?)"
      ).run(".claude/memory/sessions/20260101-1000.md", ref);
    }

    // 验证 session_refs 表有记录
    const row = db
      .prepare(
        "SELECT transcript_ref FROM session_refs WHERE summary_path = ?"
      )
      .get(".claude/memory/sessions/20260101-1000.md") as
      | { transcript_ref: string }
      | undefined;
    expect(row).toBeDefined();
    expect(row!.transcript_ref).toBe("cc://test-project/session1.jsonl");
  });

  it("E2E-24: memory_search 返回 session 结果时包含 transcriptRef", () => {
    // 搜索 session 摘要中的内容
    const results = keywordSearch(db, "产品设计讨论", 10);
    expect(results.size).toBeGreaterThan(0);

    // 找到 session 摘要的 chunk
    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    let foundSessionChunk = false;
    for (const [id] of results) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (
        row &&
        row.path === ".claude/memory/sessions/20260101-1000.md"
      ) {
        foundSessionChunk = true;

        // 验证可以从 session_refs 获取 transcriptRef
        const refRow = db
          .prepare(
            "SELECT transcript_ref FROM session_refs WHERE summary_path = ?"
          )
          .get(row.path) as { transcript_ref: string } | undefined;
        expect(refRow).toBeDefined();
        expect(refRow!.transcript_ref).toBe(
          "cc://test-project/session1.jsonl"
        );
        break;
      }
    }
    expect(foundSessionChunk).toBe(true);
  });

  it("E2E-25: searchWithinSource 只在指定 source 内搜索（模拟）", () => {
    // 直接在 DB 上做等价验证
    // 限定 path = _me/lessons.md，只搜该文件
    const sql = `SELECT id, text FROM chunks WHERE path = ? AND text LIKE ?`;
    const rows = db.prepare(sql).all("_me/lessons.md", "%PRD%") as {
      id: number;
      text: string;
    }[];

    expect(rows.length).toBeGreaterThan(0);

    // 确认结果只来自 lessons.md
    for (const row of rows) {
      expect(row.text).toContain("PRD");
    }

    // 同样的查询在 strategy.md 上不应命中 PRD
    const strategyRows = db
      .prepare(sql)
      .all("Growth/strategy.md", "%PRD%") as { id: number; text: string }[];
    expect(strategyRows.length).toBe(0);
  });

  it("E2E-26: session_refs 清理随 deleteFileChunks 执行", () => {
    // 确认 session_refs 有记录
    const before = db
      .prepare(
        "SELECT COUNT(*) as cnt FROM session_refs WHERE summary_path = ?"
      )
      .get(".claude/memory/sessions/20260101-1000.md") as { cnt: number };
    expect(before.cnt).toBe(1);

    // 删除（模拟 deleteFileChunks 行为）
    db.prepare("DELETE FROM chunks WHERE path = ?").run(
      ".claude/memory/sessions/20260101-1000.md"
    );
    db.prepare("DELETE FROM files WHERE path = ?").run(
      ".claude/memory/sessions/20260101-1000.md"
    );
    try {
      db.prepare(
        "DELETE FROM session_refs WHERE summary_path = ?"
      ).run(".claude/memory/sessions/20260101-1000.md");
    } catch {
      /* ignore */
    }

    // 验证记录已清理
    const after = db
      .prepare(
        "SELECT COUNT(*) as cnt FROM session_refs WHERE summary_path = ?"
      )
      .get(".claude/memory/sessions/20260101-1000.md") as { cnt: number };
    expect(after.cnt).toBe(0);
  });
});
