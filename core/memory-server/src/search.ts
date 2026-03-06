/**
 * 混合搜索引擎 — 向量 + FTS5 融合
 *
 * score = 0.7 × vector_score + 0.3 × fts_score
 * 无 embedding 时自动降级为纯 FTS5
 */
import Database from "better-sqlite3";
import * as sqliteVec from "sqlite-vec";
import { existsSync, readFileSync, statSync, readdirSync } from "fs";
import { join, resolve, dirname } from "path";
import { fileURLToPath } from "url";
import { getEmbeddingProvider, hasVectorSupport } from "./embeddings.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const PROJECT_DIR = resolve(
  process.env.CLAUDE_PROJECT_DIR || join(__dirname, "../../../..")
);
const DB_PATH = join(PROJECT_DIR, ".claude", "memory", "index.sqlite");

export interface SearchResult {
  path: string;
  lineStart: number;
  lineEnd: number;
  text: string;
  score: number;
  source: "hybrid" | "vector" | "fts";
  sourceType: "pms" | "cc_history";
  transcriptRef?: string;  // 会话摘要指向的原始对话路径（Tiered Retrieval）
}

let _db: Database.Database | null = null;

function getDb(): Database.Database | null {
  if (_db) return _db;
  if (!existsSync(DB_PATH)) return null;

  try {
    _db = new Database(DB_PATH, { readonly: true });
    _db.pragma("journal_mode = WAL");
    try {
      sqliteVec.load(_db);
    } catch {
      // sqlite-vec not available, proceed with FTS only
    }
    return _db;
  } catch {
    return null;
  }
}

export function closeDb(): void {
  if (_db) {
    _db.close();
    _db = null;
  }
}

async function vectorSearch(
  db: Database.Database,
  queryEmbedding: number[],
  limit: number
): Promise<Map<number, number>> {
  const scores = new Map<number, number>();

  try {
    const rows = db
      .prepare(
        `SELECT chunk_id, distance
         FROM vec_chunks
         WHERE embedding MATCH ?
         ORDER BY distance
         LIMIT ?`
      )
      .all(
        Buffer.from(new Float32Array(queryEmbedding).buffer),
        limit * 2
      ) as { chunk_id: number; distance: number }[];

    for (const row of rows) {
      // 距离转分数：1 - cosine_distance
      const score = 1 - row.distance;
      scores.set(row.chunk_id, score);
    }
  } catch {
    // vec_chunks 不存在或查询失败
  }

  return scores;
}

/**
 * Detect if query contains CJK characters
 */
function hasCJK(text: string): boolean {
  return /[\u4e00-\u9fff\u3400-\u4dbf]/.test(text);
}

/**
 * CJK bigram 分词：将连续中文字符拆成双字组合
 * "产品项目经验" → ["产品","品项","项目","目经","经验"]
 * "PRD写作经验"  → ["PRD","写作","作经","经验"]
 */
function bigramize(chars: string[]): string[] {
  if (chars.length <= 2) return [chars.join("")];
  const result: string[] = [];
  for (let i = 0; i < chars.length - 1; i++) {
    result.push(chars[i] + chars[i + 1]);
  }
  return result;
}

function segmentCJK(query: string): string[] {
  const CJK_RE = /[\u4e00-\u9fff\u3400-\u4dbf]/;
  const terms: string[] = [];
  const parts = query.split(/\s+/).filter((t) => t.length > 0);

  for (const part of parts) {
    if (!CJK_RE.test(part)) {
      terms.push(part); // 纯英文，保持原样
      continue;
    }
    // 提取 CJK 连续段做 bigram，非 CJK 部分保留
    const chars = [...part];
    let cjkRun: string[] = [];
    let nonCjkBuf = "";

    for (const ch of chars) {
      if (CJK_RE.test(ch)) {
        if (nonCjkBuf) {
          terms.push(nonCjkBuf);
          nonCjkBuf = "";
        }
        cjkRun.push(ch);
      } else {
        if (cjkRun.length > 0) {
          terms.push(...bigramize(cjkRun));
          cjkRun = [];
        }
        nonCjkBuf += ch;
      }
    }
    if (cjkRun.length > 0) terms.push(...bigramize(cjkRun));
    if (nonCjkBuf) terms.push(nonCjkBuf);
  }
  return [...new Set(terms)].slice(0, 8); // 去重 + 限制上限
}

function keywordSearch(
  db: Database.Database,
  query: string,
  limit: number
): Map<number, number> {
  const scores = new Map<number, number>();

  try {
    // Split query into terms (CJK uses bigram segmentation)
    const terms = hasCJK(query)
      ? segmentCJK(query)
      : query.split(/\s+/).filter((t) => t.length > 0);

    if (terms.length === 0) return scores;

    const useLike = hasCJK(query);

    if (!useLike) {
      // Non-CJK: try FTS5 first
      try {
        const ftsTerms = terms
          .map((t) => `"${t.replace(/"/g, "")}"`)
          .join(" OR ");

        const rows = db
          .prepare(
            `SELECT rowid, rank
             FROM chunks_fts
             WHERE chunks_fts MATCH ?
             ORDER BY rank
             LIMIT ?`
          )
          .all(ftsTerms, limit * 2) as { rowid: number; rank: number }[];

        for (const row of rows) {
          const score = 1 / (1 + Math.abs(row.rank));
          scores.set(row.rowid, score);
        }

        if (scores.size > 0) return scores;
      } catch {
        // FTS failed, fall through to LIKE
      }
    }

    // LIKE-based search (for CJK or FTS fallback)
    // Build dynamic SQL with OR conditions
    const conditions = terms.map((_, i) => `text LIKE :term${i}`).join(" OR ");
    const sql = `SELECT id, text FROM chunks WHERE ${conditions} LIMIT ${limit * 3}`;

    const params: Record<string, string> = {};
    for (let i = 0; i < terms.length; i++) {
      params[`term${i}`] = `%${terms[i]}%`;
    }

    const rows = db.prepare(sql).all(params) as { id: number; text: string }[];

    for (const row of rows) {
      // Count how many terms appear in this chunk
      let matchCount = 0;
      for (const term of terms) {
        if (row.text.includes(term)) matchCount++;
      }
      // Score: ratio of matched terms, with bonus for multi-match
      const score = matchCount / terms.length;
      if (score > 0) {
        scores.set(row.id, score);
      }
    }

    // 零结果回退：bigram 无命中时，用单字搜索（降权 0.5）
    if (scores.size === 0 && useLike && terms.length > 1) {
      const cjkChars = [
        ...new Set(
          [...query].filter((c) => /[\u4e00-\u9fff\u3400-\u4dbf]/.test(c))
        ),
      ].slice(0, 5);

      if (cjkChars.length > 0) {
        const conds = cjkChars.map((_, i) => `text LIKE :c${i}`).join(" OR ");
        const fallbackSql = `SELECT id, text FROM chunks WHERE ${conds} LIMIT ${limit * 3}`;
        const fallbackParams: Record<string, string> = {};
        cjkChars.forEach((c, i) => {
          fallbackParams[`c${i}`] = `%${c}%`;
        });

        const fallbackRows = db
          .prepare(fallbackSql)
          .all(fallbackParams) as { id: number; text: string }[];
        for (const row of fallbackRows) {
          const hits = cjkChars.filter((c) => row.text.includes(c)).length;
          scores.set(row.id, (hits / cjkChars.length) * 0.5);
        }
      }
    }
  } catch {
    // Search failed
  }

  return scores;
}

export async function search(
  query: string,
  maxResults: number = 10,
  minScore: number = 0.1
): Promise<SearchResult[]> {
  const db = getDb();
  if (!db) return [];

  // FTS / keyword 搜索（总是可用）
  const ftsScores = keywordSearch(db, query, maxResults);

  // 向量搜索（如果可用）
  let vecScores = new Map<number, number>();
  if (hasVectorSupport()) {
    try {
      const provider = getEmbeddingProvider();
      const [queryEmbedding] = await provider.embed([query]);
      if (queryEmbedding) {
        vecScores = await vectorSearch(db, queryEmbedding, maxResults);
      }
    } catch {
      // Embedding 失败，降级为纯 FTS
    }
  }

  // 合并分数
  const allChunkIds = new Set([...ftsScores.keys(), ...vecScores.keys()]);
  const merged: { chunkId: number; score: number; source: SearchResult["source"] }[] = [];

  for (const id of allChunkIds) {
    const vecScore = vecScores.get(id) ?? 0;
    const fScore = ftsScores.get(id) ?? 0;

    let finalScore: number;
    let source: SearchResult["source"];

    if (vecScore > 0 && fScore > 0) {
      finalScore = 0.7 * vecScore + 0.3 * fScore;
      source = "hybrid";
    } else if (vecScore > 0) {
      finalScore = vecScore;
      source = "vector";
    } else {
      finalScore = fScore;
      source = "fts";
    }

    if (finalScore >= minScore) {
      merged.push({ chunkId: id, score: finalScore, source });
    }
  }

  // PMS 来源加权 1.2x（结构化记忆优先于对话历史）
  if (merged.length > 0) {
    const getPath = db.prepare("SELECT path FROM chunks WHERE id = ?");
    for (const item of merged) {
      const row = getPath.get(item.chunkId) as { path: string } | undefined;
      if (row && !row.path.startsWith("cc://")) {
        item.score *= 1.2;
      }
    }
  }

  // 排序 + 取 top N
  merged.sort((a, b) => b.score - a.score);
  const topN = merged.slice(0, maxResults);

  // 获取 chunk 详情
  const getChunk = db.prepare(
    "SELECT path, line_start, line_end, text FROM chunks WHERE id = ?"
  );

  const results: SearchResult[] = [];
  for (const item of topN) {
    const chunk = getChunk.get(item.chunkId) as {
      path: string;
      line_start: number;
      line_end: number;
      text: string;
    } | undefined;

    if (chunk) {
      const sourceType = chunk.path.startsWith("cc://") ? "cc_history" as const : "pms" as const;
      results.push({
        path: chunk.path,
        lineStart: chunk.line_start,
        lineEnd: chunk.line_end,
        text: chunk.text,
        score: Math.round(item.score * 1000) / 1000,
        source: item.source,
        sourceType,
      });
    }
  }

  // 为会话摘要结果注入 transcriptRef（Tiered Retrieval）
  try {
    const getSessionRef = db.prepare(
      "SELECT transcript_ref FROM session_refs WHERE summary_path = ?"
    );
    for (const r of results) {
      if (r.path.startsWith(".claude/memory/sessions/")) {
        const ref = getSessionRef.get(r.path) as { transcript_ref: string } | undefined;
        if (ref) r.transcriptRef = ref.transcript_ref;
      }
    }
  } catch { /* session_refs 表可能不存在（旧 DB），跳过 */ }

  return results;
}

export function getFileContent(
  path: string,
  fromLine?: number,
  lines?: number
): string | null {
  const fullPath = join(PROJECT_DIR, path);
  try {
    const stat = statSync(fullPath);
    if (stat.isDirectory()) {
      const entries = readdirSync(fullPath, { withFileTypes: true });
      const listing = entries
        .map((e) => `${e.isDirectory() ? "📁" : "📄"} ${path}/${e.name}`)
        .join("\n");
      return `[目录] ${path} 下的文件：\n\n${listing}\n\n请指定具体文件路径调用 memory_get。`;
    }
    const content = readFileSync(fullPath, "utf-8");

    if (fromLine === undefined) return content;

    const allLines = content.split("\n");
    const start = Math.max(0, (fromLine || 1) - 1);
    const end = lines ? start + lines : allLines.length;
    return allLines.slice(start, end).join("\n");
  } catch {
    return null;
  }
}

// ── Tier 2: 定向搜索 ─────────────────────────────────────
export function searchWithinSource(
  sourcePath: string,
  query: string,
  maxResults: number = 10,
  minScore: number = 0.05
): SearchResult[] {
  const db = getDb();
  if (!db) return [];

  const terms = hasCJK(query)
    ? segmentCJK(query)
    : query.split(/\s+/).filter(t => t.length > 0);
  if (terms.length === 0) return [];

  // 限定 path 的 LIKE 搜索
  const conditions = terms.map((_, i) => `text LIKE :term${i}`).join(" OR ");
  const sql = `SELECT id, path, line_start, line_end, text FROM chunks
               WHERE path = :sourcePath AND (${conditions})
               LIMIT ${maxResults * 3}`;

  const params: Record<string, string> = { sourcePath };
  terms.forEach((t, i) => { params[`term${i}`] = `%${t}%`; });

  try {
    const rows = db.prepare(sql).all(params) as {
      id: number; path: string; line_start: number; line_end: number; text: string;
    }[];

    const results: SearchResult[] = rows.map(row => {
      const matchCount = terms.filter(t => row.text.includes(t)).length;
      return {
        path: row.path,
        lineStart: row.line_start,
        lineEnd: row.line_end,
        text: row.text,
        score: Math.round((matchCount / terms.length) * 1000) / 1000,
        source: "fts" as const,
        sourceType: row.path.startsWith("cc://") ? "cc_history" as const : "pms" as const,
      };
    }).filter(r => r.score >= minScore);

    results.sort((a, b) => b.score - a.score);
    return results.slice(0, maxResults);
  } catch { return []; }
}

// ── Tier 3: cc:// 路径解析 + JSONL 格式化 ────────────────
function resolveCcPath(ccPath: string): string | null {
  const match = ccPath.match(/^cc:\/\/(.+?)\/(.+)$/);
  if (!match) return null;
  const [, projectDirName, fileName] = match;
  const home = process.env.HOME || "/tmp";
  const resolved = join(home, ".claude", "projects", projectDirName, fileName);
  return existsSync(resolved) ? resolved : null;
}

export function getJsonlContent(
  ccPath: string,
  fromMsg?: number,
  msgCount?: number
): string | null {
  const absPath = resolveCcPath(ccPath);
  if (!absPath) return null;

  try {
    const raw = readFileSync(absPath, "utf-8");
    const entries = raw.split("\n").filter(l => l.trim());

    const messages: string[] = [];
    for (const line of entries) {
      try {
        const obj = JSON.parse(line);
        if (!["user", "assistant", "human"].includes(obj.type)) continue;

        const role = obj.type === "human" ? "user" : obj.type;
        const ts = obj.timestamp || "";
        let content = "";
        const msg = obj.message;
        if (typeof msg?.content === "string") content = msg.content;
        else if (Array.isArray(msg?.content)) {
          content = msg.content
            .filter((p: any) => p.type === "text")
            .map((p: any) => p.text || "").join("\n");
        }
        content = content.replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, "").trim();
        if (!content || content.length < 10) continue;
        // 跳过 Claude Code 内部元数据（与 indexer SKIP_CONTENT_PATTERNS 一致）
        if (/^<local-command/.test(content) || /^<command-name>/.test(content)) continue;

        const prefix = role === "user" ? "**[用户]**" : "**[助手]**";
        const tsLabel = ts ? ` _${ts}_` : "";
        messages.push(`### #${messages.length + 1}${tsLabel}\n${prefix}\n${content}`);
      } catch { continue; }
    }

    if (messages.length === 0) return null;

    const start = fromMsg ? Math.max(0, fromMsg - 1) : 0;
    const end = msgCount ? start + msgCount : messages.length;
    const sliced = messages.slice(start, end);

    return `## 会话记录: ${ccPath}\n\n共 ${messages.length} 条消息（显示 #${start + 1}-#${Math.min(end, messages.length)}）\n\n${sliced.join("\n\n---\n\n")}`;
  } catch { return null; }
}

// ── Exported for testing only ────────────────────────────
export const _internal = {
  hasCJK,
  bigramize,
  segmentCJK,
  keywordSearch,
  resolveCcPath,
};
