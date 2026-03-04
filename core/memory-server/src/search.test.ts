import { describe, it, expect, beforeAll, afterAll } from "vitest";
import Database from "better-sqlite3";
import { _internal } from "./search.js";

const { hasCJK, bigramize, segmentCJK, keywordSearch } = _internal;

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
      text: "李思锴是一名产品经理，有丰富的产品设计和项目管理经验",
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
