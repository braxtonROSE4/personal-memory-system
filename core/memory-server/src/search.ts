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
import { homedir } from "os";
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

  // 排序 + 取 top N
  merged.sort((a, b) => b.score - a.score);
  const topN = merged.slice(0, maxResults);

  // 获取 chunk 详情并确定 sourceType + 应用权重
  const getChunk = db.prepare(
    "SELECT path, line_start, line_end, text FROM chunks WHERE id = ?"
  );
  const weighted: { result: SearchResult; rawScore: number }[] = [];
  for (const item of topN) {
    const chunk = getChunk.get(item.chunkId) as {
      path: string;
      line_start: number;
      line_end: number;
      text: string;
    } | undefined;

    if (chunk) {
      const sourceType: SearchResult["sourceType"] = chunk.path.startsWith("cc://")
        ? "cc_history"
        : "pms";

      // PMS source weighting: boost PMS results by 1.2×
      const weightedScore = sourceType === "pms" ? item.score * 1.2 : item.score;

      weighted.push({
        rawScore: weightedScore,
        result: {
          path: chunk.path,
          lineStart: chunk.line_start,
          lineEnd: chunk.line_end,
          text: chunk.text,
          score: Math.round(weightedScore * 1000) / 1000,
          source: item.source,
          sourceType,
        },
      });
    }
  }

  // Re-sort after applying source type weighting
  weighted.sort((a, b) => b.rawScore - a.rawScore);

  return weighted.map((w) => w.result);
}

/**
 * Resolve a cc:// path to an actual filesystem path.
 * Format: cc://projectDirName/sessionId.jsonl
 * Example: cc://-Users-lisikai-Desktop-----/abc123.jsonl
 */
export function resolveCcPath(ccPath: string): string | null {
  const prefix = "cc://";
  if (!ccPath.startsWith(prefix)) return null;

  const rest = ccPath.slice(prefix.length);
  const slashIdx = rest.indexOf("/");
  if (slashIdx === -1) return null;

  const projectDir = rest.slice(0, slashIdx);
  const fileName = rest.slice(slashIdx + 1);

  const fullPath = join(homedir(), ".claude", "projects", projectDir, fileName);
  if (!existsSync(fullPath)) return null;
  return fullPath;
}

interface JsonlMessage {
  index: number;
  timestamp: string;
  role: "user" | "assistant";
  text: string;
}

/**
 * Parse JSONL conversation file and format as readable markdown.
 * Only includes user and assistant messages (skips meta, progress, tool_use, etc.).
 */
export function formatJsonlAsConversation(
  content: string,
  fromMsg?: number,
  msgCount?: number
): string {
  const messages: JsonlMessage[] = [];

  for (const line of content.split("\n")) {
    if (!line.trim()) continue;
    try {
      const obj = JSON.parse(line);
      const type = obj.type;
      const isMeta = obj.isMeta === true;

      if (type === "user" && !isMeta) {
        const msgContent = obj.message?.content;
        let text = "";
        if (typeof msgContent === "string") {
          text = msgContent;
        } else if (Array.isArray(msgContent)) {
          text = msgContent
            .filter((b: any) => b.type === "text")
            .map((b: any) => b.text || "")
            .join("\n");
        }
        // Skip command messages and empty
        if (!text.trim() || text.includes("<command-name>") || text.includes("<local-command")) continue;
        messages.push({
          index: messages.length + 1,
          timestamp: obj.timestamp || "",
          role: "user",
          text: text.trim(),
        });
      } else if (type === "assistant" && !isMeta) {
        const msgContent = obj.message?.content;
        let text = "";
        if (typeof msgContent === "string") {
          text = msgContent;
        } else if (Array.isArray(msgContent)) {
          text = msgContent
            .filter((b: any) => b.type === "text")
            .map((b: any) => b.text || "")
            .join("\n");
        }
        if (!text.trim()) continue;
        // Truncate very long assistant messages
        if (text.length > 500) {
          text = text.slice(0, 500) + "...(truncated)";
        }
        messages.push({
          index: messages.length + 1,
          timestamp: obj.timestamp || "",
          role: "assistant",
          text: text.trim(),
        });
      }
    } catch {
      // Skip malformed lines
    }
  }

  const total = messages.length;
  if (total === 0) return "（无可显示的对话消息）";

  // Pagination: fromMsg is 1-based message index
  const startIdx = fromMsg ? Math.max(0, fromMsg - 1) : 0;
  const endIdx = msgCount ? Math.min(total, startIdx + msgCount) : total;
  const slice = messages.slice(startIdx, endIdx);

  const roleLabel = (r: "user" | "assistant") =>
    r === "user" ? "**[用户]**" : "**[助手]**";

  const lines: string[] = [];
  lines.push(`共 ${total} 条消息（显示 #${startIdx + 1}-#${endIdx}）\n`);

  for (const msg of slice) {
    const ts = msg.timestamp ? ` _${msg.timestamp}_` : "";
    lines.push(`### #${msg.index}${ts}`);
    lines.push(roleLabel(msg.role));
    lines.push(msg.text);
    lines.push("\n---\n");
  }

  return lines.join("\n");
}

export function getFileContent(
  path: string,
  fromLine?: number,
  lines?: number
): string | null {
  // Handle cc:// paths
  if (path.startsWith("cc://")) {
    const resolvedPath = resolveCcPath(path);
    if (!resolvedPath) return null;

    const content = readFileSync(resolvedPath, "utf-8");
    return formatJsonlAsConversation(content, fromLine, lines);
  }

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

/**
 * 在指定文件的 chunks 中搜索匹配内容
 */
export function searchInFile(
  filePath: string,
  query: string,
  maxResults: number = 5
): SearchResult[] {
  const db = getDb();
  if (!db) return [];

  // 检查该文件是否有 chunks
  const countRow = db
    .prepare("SELECT COUNT(*) as cnt FROM chunks WHERE path = ?")
    .get(filePath) as { cnt: number };

  if (countRow.cnt === 0) return [];

  // 分词
  const terms = hasCJK(query)
    ? segmentCJK(query)
    : query.split(/\s+/).filter((t) => t.length > 0);

  if (terms.length === 0) return [];

  // LIKE 搜索，限定 path
  const conditions = terms.map((_, i) => `text LIKE :term${i}`).join(" OR ");
  const sql = `SELECT id, line_start, line_end, text FROM chunks WHERE path = :path AND (${conditions}) LIMIT ${maxResults * 3}`;

  const params: Record<string, string> = { path: filePath };
  for (let i = 0; i < terms.length; i++) {
    params[`term${i}`] = `%${terms[i]}%`;
  }

  const rows = db.prepare(sql).all(params) as {
    id: number;
    line_start: number;
    line_end: number;
    text: string;
  }[];

  // 按匹配 term 数量打分
  const scored: SearchResult[] = [];
  for (const row of rows) {
    let matchCount = 0;
    for (const term of terms) {
      if (row.text.includes(term)) matchCount++;
    }
    const score = matchCount / terms.length;
    if (score > 0) {
      scored.push({
        path: filePath,
        lineStart: row.line_start,
        lineEnd: row.line_end,
        text: row.text,
        score: Math.round(score * 1000) / 1000,
        source: "fts",
        sourceType: filePath.startsWith("cc://") ? "cc_history" : "pms",
      });
    }
  }

  scored.sort((a, b) => b.score - a.score);
  return scored.slice(0, maxResults);
}

// ── Exported for testing only ────────────────────────────
export const _internal = {
  hasCJK,
  bigramize,
  segmentCJK,
  keywordSearch,
  resolveCcPath,
  formatJsonlAsConversation,
};
