/**
 * 索引构建器 — 扫描 MD 文件，分块，计算 embedding，存入 SQLite
 *
 * 用法：
 *   node dist/indexer.js           # 增量索引
 *   node dist/indexer.js --force   # 全量重建
 */
import Database from "better-sqlite3";
import * as sqliteVec from "sqlite-vec";
import { readFileSync, statSync, existsSync, readdirSync } from "fs";
import { join, relative, resolve, dirname } from "path";
import { fileURLToPath } from "url";
import { getEmbeddingProvider, hasVectorSupport } from "./embeddings.js";

// ── 配置 ──────────────────────────────────────────────────
const __dirname = dirname(fileURLToPath(import.meta.url));
const PROJECT_DIR = resolve(
  process.env.CLAUDE_PROJECT_DIR || join(__dirname, "../../../..")
);
const MEMORY_DIR = join(PROJECT_DIR, ".claude", "memory");
const DB_PATH = join(MEMORY_DIR, "index.sqlite");

// 索引范围：知识类 MD，不包括指令文件（CLAUDE.md, README）
const INDEX_GLOBS: { dir: string; recursive: boolean }[] = [
  { dir: "_me", recursive: false },
  { dir: "Product/PRD", recursive: true },
  { dir: "Growth", recursive: true },
  { dir: ".claude/memory/sessions", recursive: false },
];

const EXCLUDE_NAMES = new Set([
  "readme.md",
  "claude.md",
  "content-index.md",
]);

// 分块参数
const CHUNK_LINES = 20;
const CHUNK_OVERLAP = 4;

// ── YAML frontmatter 解析（Tiered Retrieval）──────────────
export function extractTranscriptRef(content: string): string | null {
  const match = content.match(/^---\s*\ntranscript_ref:\s*(.+)\n---/);
  return match ? match[1].trim() : null;
}

// ── JSONL 对话历史索引配置 ────────────────────────────────
const CC_PROJECTS_DIR = join(
  process.env.HOME || "/tmp",
  ".claude", "projects"
);

const INDEXABLE_TYPES = new Set(["user", "assistant"]);

const SKIP_CONTENT_PATTERNS = [
  /^<local-command/,
  /^<command-name>/,
  /^<local-command-stdout>/,
  /^<local-command-caveat>/,
];

// ── 工具函数 ──────────────────────────────────────────────
function collectMdFiles(): { absPath: string; relPath: string }[] {
  const files: { absPath: string; relPath: string }[] = [];

  for (const glob of INDEX_GLOBS) {
    const dir = join(PROJECT_DIR, glob.dir);
    if (!existsSync(dir)) continue;

    const walk = (currentDir: string) => {
      let entries;
      try {
        entries = readdirSync(currentDir, { withFileTypes: true });
      } catch {
        return;
      }
      for (const entry of entries) {
        const fullPath = join(currentDir, entry.name);
        if (entry.isDirectory() && glob.recursive) {
          walk(fullPath);
        } else if (
          entry.isFile() &&
          entry.name.endsWith(".md") &&
          !EXCLUDE_NAMES.has(entry.name.toLowerCase())
        ) {
          files.push({
            absPath: fullPath,
            relPath: relative(PROJECT_DIR, fullPath),
          });
        }
      }
    };

    walk(dir);
  }

  return files;
}

function chunkText(
  content: string,
  relPath: string
): { text: string; lineStart: number; lineEnd: number }[] {
  const lines = content.split("\n");
  const chunks: { text: string; lineStart: number; lineEnd: number }[] = [];

  for (let i = 0; i < lines.length; i += CHUNK_LINES - CHUNK_OVERLAP) {
    const start = i;
    const end = Math.min(i + CHUNK_LINES, lines.length);
    const text = lines.slice(start, end).join("\n").trim();
    if (text.length > 10) {
      chunks.push({ text, lineStart: start + 1, lineEnd: end });
    }
    if (end >= lines.length) break;
  }

  return chunks;
}

// ── JSONL 对话历史解析 ──────────────────────────────────────

interface JsonlMessage {
  text: string;
  sessionId: string;
  timestamp: string;
  role: "user" | "assistant";
}

function collectJsonlFiles(): { absPath: string; relPath: string; projectName: string }[] {
  const files: { absPath: string; relPath: string; projectName: string }[] = [];
  if (!existsSync(CC_PROJECTS_DIR)) return files;

  let projectDirs: string[];
  try {
    projectDirs = readdirSync(CC_PROJECTS_DIR, { withFileTypes: true })
      .filter(e => e.isDirectory())
      .map(e => e.name);
  } catch { return files; }

  for (const projectName of projectDirs) {
    const projectDir = join(CC_PROJECTS_DIR, projectName);
    try {
      const entries = readdirSync(projectDir, { withFileTypes: true });
      for (const entry of entries) {
        if (entry.isFile() && entry.name.endsWith(".jsonl")) {
          files.push({
            absPath: join(projectDir, entry.name),
            relPath: `cc://${projectName}/${entry.name}`,
            projectName,
          });
        }
      }
    } catch { continue; }
  }
  return files;
}

function parseJsonlFile(absPath: string): JsonlMessage[] {
  const messages: JsonlMessage[] = [];
  let content: string;
  try { content = readFileSync(absPath, "utf-8"); }
  catch { return messages; }

  for (const line of content.split("\n")) {
    if (!line.trim()) continue;
    try {
      const obj = JSON.parse(line);
      if (!INDEXABLE_TYPES.has(obj.type)) continue;

      const msg = obj.message;
      if (!msg) continue;

      // 提取文本内容
      let text = "";
      if (typeof msg.content === "string") {
        text = msg.content;
      } else if (Array.isArray(msg.content)) {
        text = msg.content
          .filter((p: any) => p.type === "text")
          .map((p: any) => p.text || "")
          .join("\n");
      }

      // 跳过低价值内容
      if (!text || text.length < 20) continue;
      if (SKIP_CONTENT_PATTERNS.some(p => p.test(text))) continue;

      // 清理 system-reminder 标签
      text = text.replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, "").trim();
      if (text.length < 20) continue;

      messages.push({
        text,
        sessionId: obj.sessionId || "",
        timestamp: obj.timestamp || "",
        role: obj.type as "user" | "assistant",
      });
    } catch { continue; }
  }
  return messages;
}

function chunkJsonlMessages(
  messages: JsonlMessage[],
  relPath: string
): { text: string; lineStart: number; lineEnd: number }[] {
  const lines: string[] = [];
  for (const msg of messages) {
    const prefix = msg.role === "user" ? "[用户]" : "[助手]";
    lines.push(`${prefix} ${msg.text}`);
  }
  return chunkText(lines.join("\n"), relPath);
}

// ── 数据库操作 ──────────────────────────────────────────────
function initDb(db: Database.Database, dimensions: number): void {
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
      text TEXT NOT NULL,
      FOREIGN KEY (path) REFERENCES files(path) ON DELETE CASCADE
    );

    CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
      text,
      content='chunks',
      content_rowid='id'
    );
  `);

  // session_refs：摘要 → 原始对话的映射（Tiered Retrieval）
  db.exec(`
    CREATE TABLE IF NOT EXISTS session_refs (
      summary_path TEXT PRIMARY KEY,
      transcript_ref TEXT NOT NULL
    );
  `);

  // 触发器：保持 FTS5 同步
  db.exec(`
    CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
      INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text);
    END;
    CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
      INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text);
    END;
  `);

  // 向量表（仅当有 embedding 支持时）
  if (dimensions > 0) {
    try {
      db.exec(`
        CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(
          chunk_id INTEGER PRIMARY KEY,
          embedding float[${dimensions}]
        );
      `);
    } catch (e) {
      console.error("[indexer] Failed to create vec_chunks table:", e);
    }
  }
}

function deleteFileChunks(db: Database.Database, path: string): void {
  // 先获取 chunk ids 用于清理向量表
  const ids = db
    .prepare("SELECT id FROM chunks WHERE path = ?")
    .all(path) as { id: number }[];

  if (ids.length > 0) {
    try {
      const deleteVec = db.prepare(
        "DELETE FROM vec_chunks WHERE chunk_id = ?"
      );
      for (const { id } of ids) {
        try {
          deleteVec.run(id);
        } catch {
          // 单条删除失败，继续下一条
        }
      }
    } catch {
      // vec_chunks 表不存在（无 embedding 时），跳过向量清理
    }
  }

  db.prepare("DELETE FROM chunks WHERE path = ?").run(path);
  db.prepare("DELETE FROM files WHERE path = ?").run(path);

  // 同步清理 session_refs（Tiered Retrieval）
  try {
    db.prepare("DELETE FROM session_refs WHERE summary_path = ?").run(path);
  } catch { /* 表可能不存在 */ }
}

// ── 主流程 ──────────────────────────────────────────────
async function main() {
  const forceRebuild = process.argv.includes("--force");

  console.error(`[indexer] Project dir: ${PROJECT_DIR}`);
  console.error(`[indexer] Database: ${DB_PATH}`);
  console.error(`[indexer] Mode: ${forceRebuild ? "full rebuild" : "incremental"}`);

  // 确保 memory 目录存在
  const { mkdirSync } = await import("fs");
  mkdirSync(MEMORY_DIR, { recursive: true });

  // 如果全量重建，先删除旧数据库
  if (forceRebuild && existsSync(DB_PATH)) {
    const { unlinkSync } = await import("fs");
    unlinkSync(DB_PATH);
    console.error("[indexer] Deleted old database");
  }

  const db = new Database(DB_PATH);
  db.pragma("journal_mode = WAL");
  db.pragma("foreign_keys = ON");

  // 加载 sqlite-vec 扩展
  try {
    sqliteVec.load(db);
    console.error("[indexer] sqlite-vec loaded");
  } catch (e) {
    console.error("[indexer] sqlite-vec not available, vector search disabled:", e);
  }

  const provider = getEmbeddingProvider();
  initDb(db, provider.dimensions);

  // 共享的 prepared statements 和累加器
  const getFileMtime = db.prepare("SELECT mtime_ms FROM files WHERE path = ?");
  const insertFile = db.prepare(
    "INSERT OR REPLACE INTO files (path, mtime_ms) VALUES (?, ?)"
  );
  const insertChunk = db.prepare(
    "INSERT INTO chunks (path, line_start, line_end, text) VALUES (?, ?, ?, ?)"
  );
  let totalChunks = 0;
  const allChunksForEmbedding: { id: number; text: string }[] = [];

  // ── MD 文件索引 ──────────────────────────────────────────
  const files = collectMdFiles();
  console.error(`[indexer] Found ${files.length} MD files to check`);

  const filesToIndex: typeof files = [];
  for (const file of files) {
    try {
      const stat = statSync(file.absPath);
      const currentMtime = Math.floor(stat.mtimeMs);
      const row = getFileMtime.get(file.relPath) as
        | { mtime_ms: number }
        | undefined;
      if (!row || row.mtime_ms !== currentMtime) {
        filesToIndex.push(file);
      }
    } catch {
      // 文件不可读，跳过
    }
  }
  console.error(`[indexer] ${filesToIndex.length} MD files need indexing`);

  // ── JSONL 对话历史索引 ──────────────────────────────────
  const jsonlFiles = collectJsonlFiles();
  console.error(`[indexer] Found ${jsonlFiles.length} JSONL files to check`);

  const jsonlToIndex: typeof jsonlFiles = [];
  for (const file of jsonlFiles) {
    try {
      const stat = statSync(file.absPath);
      const currentMtime = Math.floor(stat.mtimeMs);
      const row = getFileMtime.get(file.relPath) as
        | { mtime_ms: number }
        | undefined;
      if (!row || row.mtime_ms !== currentMtime) {
        jsonlToIndex.push(file);
      }
    } catch { continue; }
  }
  console.error(`[indexer] ${jsonlToIndex.length} JSONL files need indexing`);

  // ── 清理已删除的文件（MD + JSONL）──────────────────────
  const allMdPaths = new Set(files.map((f) => f.relPath));
  const allJsonlPaths = new Set(jsonlFiles.map(f => f.relPath));
  const dbPaths = db
    .prepare("SELECT path FROM files")
    .all() as { path: string }[];
  for (const { path } of dbPaths) {
    if (path.startsWith("cc://")) {
      if (!allJsonlPaths.has(path)) {
        deleteFileChunks(db, path);
        console.error(`[indexer] Removed deleted JSONL: ${path}`);
      }
    } else {
      if (!allMdPaths.has(path)) {
        deleteFileChunks(db, path);
        console.error(`[indexer] Removed deleted file: ${path}`);
      }
    }
  }

  // ── 早退：无需索引 ────────────────────────────────────
  if (filesToIndex.length === 0 && jsonlToIndex.length === 0) {
    db.close();
    console.error("[indexer] Done (nothing to update)");
    return;
  }

  // ── 索引 MD 文件 ─────────────────────────────────────────
  if (filesToIndex.length > 0) {
    const insertSessionRef = db.prepare(
      "INSERT OR REPLACE INTO session_refs (summary_path, transcript_ref) VALUES (?, ?)"
    );
    const mdTransaction = db.transaction(() => {
      for (const file of filesToIndex) {
        deleteFileChunks(db, file.relPath);

        let content: string;
        try {
          content = readFileSync(file.absPath, "utf-8");
        } catch {
          continue;
        }

        const stat = statSync(file.absPath);
        insertFile.run(file.relPath, Math.floor(stat.mtimeMs));

        // 如果是 session 文件，提取并存储 transcript_ref
        if (file.relPath.startsWith(".claude/memory/sessions/")) {
          const ref = extractTranscriptRef(content);
          if (ref) {
            insertSessionRef.run(file.relPath, ref);
          }
        }

        const chunks = chunkText(content, file.relPath);
        for (const chunk of chunks) {
          const result = insertChunk.run(
            file.relPath,
            chunk.lineStart,
            chunk.lineEnd,
            chunk.text
          );
          allChunksForEmbedding.push({ id: Number(result.lastInsertRowid), text: chunk.text });
          totalChunks++;
        }
      }
    });
    mdTransaction();
    console.error(`[indexer] Indexed ${totalChunks} chunks from ${filesToIndex.length} MD files`);
  }

  // ── 索引 JSONL 文件 ──────────────────────────────────────
  if (jsonlToIndex.length > 0) {
    let jsonlChunks = 0;
    const jsonlTransaction = db.transaction(() => {
      for (const file of jsonlToIndex) {
        deleteFileChunks(db, file.relPath);

        const messages = parseJsonlFile(file.absPath);
        if (messages.length === 0) continue;

        const stat = statSync(file.absPath);
        insertFile.run(file.relPath, Math.floor(stat.mtimeMs));

        const chunks = chunkJsonlMessages(messages, file.relPath);
        for (const chunk of chunks) {
          const result = insertChunk.run(file.relPath, chunk.lineStart, chunk.lineEnd, chunk.text);
          allChunksForEmbedding.push({ id: Number(result.lastInsertRowid), text: chunk.text });
          jsonlChunks++;
        }
      }
    });
    jsonlTransaction();
    totalChunks += jsonlChunks;
    console.error(`[indexer] Indexed ${jsonlChunks} chunks from ${jsonlToIndex.length} JSONL files`);
  }

  // ── 计算 embeddings ──────────────────────────────────────
  if (hasVectorSupport() && allChunksForEmbedding.length > 0) {
    console.error(
      `[indexer] Computing embeddings for ${allChunksForEmbedding.length} chunks...`
    );
    try {
      const texts = allChunksForEmbedding.map((c) => c.text);
      const embeddings = await provider.embed(texts);

      const insertVec = db.prepare(
        "INSERT INTO vec_chunks (chunk_id, embedding) VALUES (?, ?)"
      );

      const vecTransaction = db.transaction(() => {
        for (let i = 0; i < allChunksForEmbedding.length; i++) {
          if (embeddings[i]) {
            insertVec.run(
              allChunksForEmbedding[i].id,
              Buffer.from(new Float32Array(embeddings[i]).buffer)
            );
          }
        }
      });
      vecTransaction();
      console.error(`[indexer] Stored ${embeddings.length} embeddings`);
    } catch (e) {
      console.error("[indexer] Embedding computation failed:", e);
      console.error("[indexer] FTS5 index is still available");
    }
  }

  db.close();
  console.error("[indexer] Done!");
}

main().catch((e) => {
  console.error("[indexer] Fatal error:", e);
  process.exit(1);
});

// ── Exported for testing only ────────────────────────────
export const _internal = {
  collectJsonlFiles,
  parseJsonlFile,
  chunkJsonlMessages,
  chunkText,
  extractTranscriptRef,
};
