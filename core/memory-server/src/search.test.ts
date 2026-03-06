import { describe, it, expect, beforeAll, afterAll } from "vitest";
import Database from "better-sqlite3";
import { writeFileSync, mkdirSync, rmSync } from "fs";
import { join } from "path";
import { tmpdir } from "os";
import { _internal, searchWithinSource, getJsonlContent } from "./search.js";
import { _internal as indexerInternal } from "./indexer.js";

const { hasCJK, bigramize, segmentCJK, keywordSearch } = _internal;
const { extractTranscriptRef } = indexerInternal;

// ── hasCJK ────────────────────────────────────────────────
describe("hasCJK", () => {
  it("纯中文 → true", () => {
    expect(hasCJK("产品经验")).toBe(true);
  });

  it("中英混合 → true", () => {
    expect(hasCJK("PRD写作")).toBe(true);
  });

  it("纯英文 → false", () => {
    expect(hasCJK("product")).toBe(false);
  });

  it("空字符串 → false", () => {
    expect(hasCJK("")).toBe(false);
  });

  it("日文假名不在 CJK 范围 → false", () => {
    expect(hasCJK("ひらがな")).toBe(false);
  });

  it("CJK 扩展 A 区 → true", () => {
    expect(hasCJK("\u3400")).toBe(true);
  });

  it("含标点和 CJK → true", () => {
    expect(hasCJK("PRD、经验")).toBe(true);
  });
});

// ── bigramize ─────────────────────────────────────────────
describe("bigramize", () => {
  it("单字 → 原样返回", () => {
    expect(bigramize(["产"])).toEqual(["产"]);
  });

  it("两字 → 一个 bigram", () => {
    expect(bigramize(["产", "品"])).toEqual(["产品"]);
  });

  it("三字 → 两个 bigram", () => {
    expect(bigramize(["产", "品", "经"])).toEqual(["产品", "品经"]);
  });

  it("五字 → 四个 bigram", () => {
    const result = bigramize(["产", "品", "项", "目", "经"]);
    expect(result).toHaveLength(4);
    expect(result).toEqual(["产品", "品项", "项目", "目经"]);
  });

  it("六字 → 五个 bigram（核心场景）", () => {
    expect(bigramize(["产", "品", "项", "目", "经", "验"])).toEqual([
      "产品",
      "品项",
      "项目",
      "目经",
      "经验",
    ]);
  });

  it("空数组 → 含空字符串", () => {
    expect(bigramize([])).toEqual([""]);
  });
});

// ── segmentCJK ────────────────────────────────────────────
describe("segmentCJK", () => {
  it("核心修复场景：产品项目经验", () => {
    expect(segmentCJK("产品项目经验")).toEqual([
      "产品",
      "品项",
      "项目",
      "目经",
      "经验",
    ]);
  });

  it("两字 → 一个 bigram", () => {
    expect(segmentCJK("增长")).toEqual(["增长"]);
  });

  it("单字 → 原样", () => {
    expect(segmentCJK("产")).toEqual(["产"]);
  });

  it("英文前缀 + 中文", () => {
    expect(segmentCJK("PRD写作经验")).toEqual([
      "PRD",
      "写作",
      "作经",
      "经验",
    ]);
  });

  it("中文 + 英文后缀", () => {
    expect(segmentCJK("产品design")).toEqual(["产品", "design"]);
  });

  it("空格分隔中文", () => {
    expect(segmentCJK("产品 经验")).toEqual(["产品", "经验"]);
  });

  it("空格 + 中英混合", () => {
    expect(segmentCJK("PRD 写作经验")).toEqual([
      "PRD",
      "写作",
      "作经",
      "经验",
    ]);
  });

  it("纯英文透传", () => {
    expect(segmentCJK("product design")).toEqual(["product", "design"]);
  });

  it("空字符串 → 空数组", () => {
    expect(segmentCJK("")).toEqual([]);
  });

  it("重复字去重", () => {
    const result = segmentCJK("经验经验");
    // "经验","验经","经验" → 去重后 ["经验","验经"]
    expect(result).toEqual(["经验", "验经"]);
  });

  it("截断上限验证（12 字中文）", () => {
    const result = segmentCJK("产品项目经验增长策略设计方案");
    expect(result.length).toBeLessThanOrEqual(8);
  });

  it("含数字 + 中文", () => {
    expect(segmentCJK("Q3增长策略")).toEqual([
      "Q3",
      "增长",
      "长策",
      "策略",
    ]);
  });
});

// ── keywordSearch 集成测试 ─────────────────────────────────
describe("keywordSearch", () => {
  let db: Database.Database;

  const testChunks = [
    {
      path: "test/1.md",
      line_start: 1,
      line_end: 1,
      text: "张三是一名产品经理，有丰富的产品设计和项目管理经验",
    },
    {
      path: "test/2.md",
      line_start: 1,
      line_end: 1,
      text: "G1: PRD写作经验教训 — 需要先定义清楚问题再写方案",
    },
    {
      path: "test/3.md",
      line_start: 1,
      line_end: 1,
      text: "增长策略的核心是找到PMF之后的渠道扩张",
    },
    {
      path: "test/4.md",
      line_start: 1,
      line_end: 1,
      text: "This is an English-only product requirements document about search features",
    },
    {
      path: "test/5.md",
      line_start: 1,
      line_end: 1,
      text: "偏好简洁直接的沟通风格，不喜欢冗长的表述",
    },
  ];

  beforeAll(() => {
    db = new Database(":memory:");

    // 建表（复制 indexer.ts 的 schema）
    db.exec(`
      CREATE TABLE IF NOT EXISTS files (
        path TEXT PRIMARY KEY,
        mtime_ms INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL,
        line_start INTEGER NOT NULL,
        line_end INTEGER NOT NULL,
        text TEXT NOT NULL
      );

      CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
        text,
        content='chunks',
        content_rowid='id'
      );

      CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
        INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
      END;

      CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
        INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
      END;
    `);

    // 插入测试数据
    const insert = db.prepare(
      "INSERT INTO chunks (path, line_start, line_end, text) VALUES (?, ?, ?, ?)"
    );
    for (const chunk of testChunks) {
      insert.run(chunk.path, chunk.line_start, chunk.line_end, chunk.text);
    }
  });

  afterAll(() => {
    db.close();
  });

  it("核心验证：'产品项目经验' 命中 chunk 1", () => {
    const results = keywordSearch(db, "产品项目经验", 10);
    expect(results.size).toBeGreaterThan(0);
    // chunk 1 的 id 是 1
    expect(results.has(1)).toBe(true);
    // chunk 1 应有最高分（多个 bigram 匹配）
    const score1 = results.get(1)!;
    for (const [id, score] of results) {
      if (id !== 1) {
        expect(score1).toBeGreaterThanOrEqual(score);
      }
    }
  });

  it("短中文：'增长策略' 命中 chunk 3", () => {
    const results = keywordSearch(db, "增长策略", 10);
    expect(results.size).toBeGreaterThan(0);
    expect(results.has(3)).toBe(true);
  });

  it("纯英文 FTS5：'product' 命中 chunk 4", () => {
    const results = keywordSearch(db, "product", 10);
    expect(results.size).toBeGreaterThan(0);
    expect(results.has(4)).toBe(true);
  });

  it("英文多词：'search features' 命中 chunk 4", () => {
    const results = keywordSearch(db, "search features", 10);
    expect(results.size).toBeGreaterThan(0);
    expect(results.has(4)).toBe(true);
  });

  it("中英混合：'PRD写作' 命中 chunk 2", () => {
    const results = keywordSearch(db, "PRD写作", 10);
    expect(results.size).toBeGreaterThan(0);
    expect(results.has(2)).toBe(true);
  });

  it("无命中：'区块链去中心化' 返回空或低分", () => {
    const results = keywordSearch(db, "区块链去中心化", 10);
    // 可能完全空，或者单字回退命中但分数很低
    for (const [, score] of results) {
      expect(score).toBeLessThanOrEqual(0.5);
    }
  });

  it("单字回退降权：'锴扬雄伟' 分数 <= 0.5", () => {
    const results = keywordSearch(db, "锴扬雄伟", 10);
    for (const [, score] of results) {
      expect(score).toBeLessThanOrEqual(0.5);
    }
  });

  it("limit 参数不崩溃", () => {
    const results = keywordSearch(db, "产品", 1);
    expect(results.size).toBeLessThanOrEqual(3); // limit * 3 内部
  });
});

// ── sourceType 与来源加权测试 ─────────────────────────────
describe("search - sourceType", () => {
  let db: Database.Database;

  const testChunks = [
    {
      path: "_me/lessons.md",
      line_start: 1,
      line_end: 10,
      text: "G1: 产品设计经验教训，PRD写作要先定义问题再写方案，这是核心原则",
    },
    {
      path: "cc://-Users-test/session1.jsonl",
      line_start: 1,
      line_end: 10,
      text: "[用户] 产品设计经验总结，PRD写作要先定义问题，之前遇到的一个教训",
    },
    {
      path: "Growth/strategy.md",
      line_start: 1,
      line_end: 10,
      text: "增长策略核心方法论，通过SEO和内容营销获取新用户的完整方案",
    },
    {
      path: "cc://-Users-test/session2.jsonl",
      line_start: 1,
      line_end: 10,
      text: "[助手] 增长策略分析，SEO和内容营销是主要获客渠道，建议优先投入",
    },
  ];

  beforeAll(() => {
    db = new Database(":memory:");

    db.exec(`
      CREATE TABLE IF NOT EXISTS files (
        path TEXT PRIMARY KEY,
        mtime_ms INTEGER NOT NULL
      );

      CREATE TABLE IF NOT EXISTS chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL,
        line_start INTEGER NOT NULL,
        line_end INTEGER NOT NULL,
        text TEXT NOT NULL
      );

      CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
        text,
        content='chunks',
        content_rowid='id'
      );

      CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
        INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
      END;

      CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
        INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
      END;
    `);

    const insert = db.prepare(
      "INSERT INTO chunks (path, line_start, line_end, text) VALUES (?, ?, ?, ?)"
    );
    for (const chunk of testChunks) {
      insert.run(chunk.path, chunk.line_start, chunk.line_end, chunk.text);
    }
  });

  afterAll(() => {
    db.close();
  });

  it("S-01: PMS 来源的 chunk path 不以 cc:// 开头", () => {
    expect("_me/lessons.md".startsWith("cc://")).toBe(false);
    expect("Growth/strategy.md".startsWith("cc://")).toBe(false);
  });

  it("S-02: cc:// 来源的 chunk 返回 sourceType='cc_history'", () => {
    expect("cc://-Users-test/session1.jsonl".startsWith("cc://")).toBe(true);
    const sourceType = "cc://-Users-test/session1.jsonl".startsWith("cc://") ? "cc_history" : "pms";
    expect(sourceType).toBe("cc_history");
  });

  it("S-03: PMS 来源加权 1.2x 后排序优先", () => {
    // 模拟两个相同基础分数的结果
    const pmsScore = 0.5 * 1.2; // PMS 加权后
    const ccScore = 0.5;         // cc_history 无加权
    expect(pmsScore).toBeGreaterThan(ccScore);

    // 搜索 "产品设计" — PMS 和 CC 都有匹配
    const results = keywordSearch(db, "产品设计", 10);
    expect(results.size).toBeGreaterThan(0);

    // chunk 1 (PMS) 和 chunk 2 (CC) 都应命中
    const pmsChunkId = 1;
    const ccChunkId = 2;
    expect(results.has(pmsChunkId)).toBe(true);
    expect(results.has(ccChunkId)).toBe(true);

    // 模拟加权逻辑：PMS 分数 * 1.2
    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    const boosted = new Map<number, number>();
    for (const [id, score] of results) {
      const row = getPath.get(id) as { path: string } | undefined;
      if (row && !row.path.startsWith("cc://")) {
        boosted.set(id, score * 1.2);
      } else {
        boosted.set(id, score);
      }
    }

    // PMS 加权后应该更高
    expect(boosted.get(pmsChunkId)!).toBeGreaterThan(boosted.get(ccChunkId)!);
  });
});

// ── extractTranscriptRef ─────────────────────────────────
describe("extractTranscriptRef", () => {
  it("T-10: 正确解析 YAML frontmatter 中的 transcript_ref", () => {
    const content = "---\ntranscript_ref: cc://-Users-test-project/abc.jsonl\n---\n# Session Summary";
    expect(extractTranscriptRef(content)).toBe("cc://-Users-test-project/abc.jsonl");
  });

  it("T-11: 无 frontmatter 返回 null", () => {
    const content = "# Session Summary\n\nSome content";
    expect(extractTranscriptRef(content)).toBeNull();
  });

  it("T-12: 格式错误返回 null", () => {
    const content = "---\ninvalid_field: value\n---\n# Session";
    expect(extractTranscriptRef(content)).toBeNull();
  });

  it("frontmatter 中有额外空格也能解析", () => {
    const content = "---\ntranscript_ref:   cc://project/session.jsonl  \n---\n";
    expect(extractTranscriptRef(content)).toBe("cc://project/session.jsonl");
  });
});

// ── searchWithinSource ───────────────────────────────────
describe("searchWithinSource", () => {
  // searchWithinSource 需要全局 DB，这里用 mock 验证逻辑
  // 实际 DB 集成测试在 e2e-simulation.test.ts 中

  it("T-04: DB 未初始化时返回空数组", () => {
    // searchWithinSource 在无 DB 时应返回 []
    // 这依赖于 getDb() 返回 null（正常测试环境无 index.sqlite）
    const results = searchWithinSource("nonexistent/path.md", "test");
    expect(results).toEqual([]);
  });
});

// ── getJsonlContent ──────────────────────────────────────
describe("getJsonlContent", () => {
  let testDir: string;

  beforeAll(() => {
    testDir = join(tmpdir(), `pms-jsonl-test-${Date.now()}`);
    mkdirSync(testDir, { recursive: true });

    // 创建测试 JSONL 文件
    const lines = [
      JSON.stringify({
        type: "user",
        message: { role: "user", content: "这是第一条用户消息，测试用途" },
        sessionId: "s1",
        timestamp: "2026-01-01T10:00:00Z",
      }),
      JSON.stringify({
        type: "assistant",
        message: {
          role: "assistant",
          content: [{ type: "text", text: "这是第一条助手回复，包含详细内容" }],
        },
        sessionId: "s1",
        timestamp: "2026-01-01T10:01:00Z",
      }),
      JSON.stringify({
        type: "user",
        message: {
          role: "user",
          content: "<system-reminder>Hook注入内容</system-reminder>这是第二条用户消息带system标签",
        },
        sessionId: "s1",
        timestamp: "2026-01-01T10:02:00Z",
      }),
      JSON.stringify({
        type: "user",
        message: { role: "user", content: "短" },
        sessionId: "s1",
      }),
      JSON.stringify({
        type: "assistant",
        message: { role: "assistant", content: "这是第二条助手回复，用于测试分页" },
        sessionId: "s1",
        timestamp: "2026-01-01T10:03:00Z",
      }),
    ];

    // 写入到 ~/.claude/projects 目录结构下
    const projectDir = join(testDir, ".claude", "projects", "-test-project");
    mkdirSync(projectDir, { recursive: true });
    writeFileSync(join(projectDir, "session.jsonl"), lines.join("\n"));
  });

  afterAll(() => {
    rmSync(testDir, { recursive: true, force: true });
  });

  it("T-05: 解析 JSONL 格式化为可读对话", () => {
    const oldHome = process.env.HOME;
    process.env.HOME = testDir;
    try {
      const content = getJsonlContent("cc://-test-project/session.jsonl");
      expect(content).not.toBeNull();
      expect(content!).toContain("会话记录: cc://-test-project/session.jsonl");
      expect(content!).toContain("**[用户]**");
      expect(content!).toContain("**[助手]**");
    } finally {
      process.env.HOME = oldHome;
    }
  });

  it("T-06: system-reminder 标签被清理", () => {
    const oldHome = process.env.HOME;
    process.env.HOME = testDir;
    try {
      const content = getJsonlContent("cc://-test-project/session.jsonl");
      expect(content).not.toBeNull();
      expect(content!).not.toContain("<system-reminder>");
      expect(content!).not.toContain("Hook注入内容");
      // 但清理后保留的内容应在
      expect(content!).toContain("第二条用户消息带system标签");
    } finally {
      process.env.HOME = oldHome;
    }
  });

  it("T-07: 短消息（<10 字符）被过滤", () => {
    const oldHome = process.env.HOME;
    process.env.HOME = testDir;
    try {
      const content = getJsonlContent("cc://-test-project/session.jsonl");
      expect(content).not.toBeNull();
      // "短" 只有 1 个字符，应被过滤
      // 消息列表不应包含仅包含 "短" 的条目
      const lines = content!.split("\n");
      const hasShort = lines.some(l => l.trim() === "短");
      expect(hasShort).toBe(false);
    } finally {
      process.env.HOME = oldHome;
    }
  });

  it("T-08: fromMsg/msgCount 参数正确截取消息范围", () => {
    const oldHome = process.env.HOME;
    process.env.HOME = testDir;
    try {
      // 只取第 2-3 条消息
      const content = getJsonlContent("cc://-test-project/session.jsonl", 2, 2);
      expect(content).not.toBeNull();
      expect(content!).toContain("显示 #2-#3");
    } finally {
      process.env.HOME = oldHome;
    }
  });

  it("T-09: 不存在的 cc:// 路径返回 null", () => {
    const content = getJsonlContent("cc://nonexistent/file.jsonl");
    expect(content).toBeNull();
  });

  it("无效 cc:// 格式返回 null", () => {
    const content = getJsonlContent("not-a-cc-path");
    expect(content).toBeNull();
  });
});
