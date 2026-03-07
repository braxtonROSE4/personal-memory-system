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
import { join, relative, resolve, dirname, basename } from "path";
import { fileURLToPath } from "url";
import os from "os";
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

// ── JSONL 对话历史 ──────────────────────────────────────────
const CLAUDE_PROJECTS_DIR = join(
  process.env.HOME || os.homedir(),
  ".claude",
  "projects"
);

const JSONL_SKIP_TYPES = new Set([
  "progress",
  "file-history-snapshot",
  "queue-operation",
  "summary",
  "result",
  "tool_use",
  "tool_result",
]);

const JSONL_CHUNK_MESSAGES = 20;

interface ParsedMessage {
  role: string;
  content: string;
  timestamp?: string;
  sessionId?: string;
}

function collectJsonlFiles(): { absPath: string; ccPath: string }[] {
  const files: { absPath: string; ccPath: string }[] = [];

  if (!existsSync(CLAUDE_PROJECTS_DIR)) return files;

  let projectDirs;
  try {
    projectDirs = readdirSync(CLAUDE_PROJECTS_DIR, { withFileTypes: true });
  } catch {
    return files;
  }

  for (const projEntry of projectDirs) {
    if (!projEntry.isDirectory()) continue;
    const projDir = join(CLAUDE_PROJECTS_DIR, projEntry.name);

    let entries;
    try {
      entries = readdirSync(projDir, { withFileTypes: true });
    } catch {
      continue;
    }

    for (const entry of entries) {
      if (entry.isFile() && entry.name.endsWith(".jsonl")) {
        files.push({
          absPath: join(projDir, entry.name),
          ccPath: `cc://${projEntry.name}/${entry.name}`,
        });
      }
    }
  }

  return files;
}

function parseJsonlMessages(content: string): ParsedMessage[] {
  const messages: ParsedMessage[] = [];
  const lines = content.split("\n");

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) continue;

    let parsed: any;
    try {
      parsed = JSON.parse(trimmed);
    } catch {
      continue;
    }

    if (!parsed.type || JSONL_SKIP_TYPES.has(parsed.type)) continue;
    if (parsed.type !== "user" && parsed.type !== "assistant") continue;

    // Extract text content — handle both string and array content formats
    let textContent = "";
    if (typeof parsed.message?.content === "string") {
      textContent = parsed.message.content;
    } else if (Array.isArray(parsed.message?.content)) {
      textContent = parsed.message.content
        .filter((block: any) => block.type === "text" && block.text)
        .map((block: any) => block.text)
        .join("\n");
    }

    if (!textContent.trim()) continue;

    messages.push({
      role: parsed.type,
      content: textContent.trim(),
      timestamp: parsed.timestamp || undefined,
      sessionId: parsed.sessionId || undefined,
    });
  }

  return messages;
}

function chunkJsonlMessages(
  messages: ParsedMessage[],
  ccPath: string
): { text: string; lineStart: number; lineEnd: number }[] {
  const chunks: { text: string; lineStart: number; lineEnd: number }[] = [];

  for (let i = 0; i < messages.length; i += JSONL_CHUNK_MESSAGES) {
    const slice = messages.slice(i, i + JSONL_CHUNK_MESSAGES);
    const text = slice
      .map((m) => `[${m.role}] ${m.content}`)
      .join("\n\n");

    if (text.length > 10) {
      chunks.push({
        text,
        lineStart: i + 1,
        lineEnd: i + slice.length,
      });
    }
  }

  return chunks;
}

// ── Session refs: parse YAML frontmatter ────────────────────
function parseTranscriptRef(content: string): string | null {
  const match = content.match(/^---\s*\n([\s\S]*?)\n---/);
  if (!match) return null;
  const yaml = match[1];
  const refMatch = yaml.match(/^transcript_ref:\s*(.+)$/m);
  return refMatch ? refMatch[1].trim() : null;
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

  // 收集文件
  const files = collectMdFiles();
  const jsonlFiles = collectJsonlFiles();
  console.error(`[indexer] Found ${files.length} MD files and ${jsonlFiles.length} JSONL files to check`);

  // 对比 mtime 确定需要重索引的文件
  const getFileMtime = db.prepare("SELECT mtime_ms FROM files WHERE path = ?");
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

  // JSONL mtime check
  const jsonlToIndex: typeof jsonlFiles = [];
  for (const jf of jsonlFiles) {
    try {
      const stat = statSync(jf.absPath);
      const currentMtime = Math.floor(stat.mtimeMs);
      const row = getFileMtime.get(jf.ccPath) as
        | { mtime_ms: number }
        | undefined;

      if (!row || row.mtime_ms !== currentMtime) {
        jsonlToIndex.push(jf);
      }
    } catch {
      // 文件不可读，跳过
    }
  }

  console.error(`[indexer] ${filesToIndex.length} MD files and ${jsonlToIndex.length} JSONL files need indexing`);

  // 清理已删除的文件（MD + JSONL）
  const allIndexedPaths = new Set([
    ...files.map((f) => f.relPath),
    ...jsonlFiles.map((jf) => jf.ccPath),
  ]);
  const dbPaths = db
    .prepare("SELECT path FROM files")
    .all() as { path: string }[];
  for (const { path } of dbPaths) {
    if (!allIndexedPaths.has(path)) {
      deleteFileChunks(db, path);
      console.error(`[indexer] Removed deleted file: ${path}`);
    }
  }

  if (filesToIndex.length === 0 && jsonlToIndex.length === 0) {
    db.close();
    console.error("[indexer] Done (nothing to update)");
    return;
  }

  // 索引文件
  const insertFile = db.prepare(
    "INSERT OR REPLACE INTO files (path, mtime_ms) VALUES (?, ?)"
  );
  const insertChunk = db.prepare(
    "INSERT INTO chunks (path, line_start, line_end, text) VALUES (?, ?, ?, ?)"
  );
  const insertSessionRef = db.prepare(
    "INSERT OR REPLACE INTO session_refs (summary_path, transcript_ref) VALUES (?, ?)"
  );

  let totalChunks = 0;
  const allChunksForEmbedding: { id: number; text: string }[] = [];

  const indexTransaction = db.transaction(() => {
    // Index MD files
    for (const file of filesToIndex) {
      // 删除旧数据
      deleteFileChunks(db, file.relPath);

      // 读取文件
      let content: string;
      try {
        content = readFileSync(file.absPath, "utf-8");
      } catch {
        continue;
      }

      const stat = statSync(file.absPath);
      insertFile.run(file.relPath, Math.floor(stat.mtimeMs));

      // Session summary: extract transcript_ref from YAML frontmatter
      if (file.relPath.startsWith(".claude/memory/sessions/")) {
        const transcriptRef = parseTranscriptRef(content);
        if (transcriptRef) {
          insertSessionRef.run(file.relPath, transcriptRef);
        }
      }

      // 分块
      const chunks = chunkText(content, file.relPath);
      for (const chunk of chunks) {
        const result = insertChunk.run(
          file.relPath,
          chunk.lineStart,
          chunk.lineEnd,
          chunk.text
        );
        const chunkId = Number(result.lastInsertRowid);
        allChunksForEmbedding.push({ id: chunkId, text: chunk.text });
        totalChunks++;
      }
    }

    // Index JSONL files
    for (const jf of jsonlToIndex) {
      deleteFileChunks(db, jf.ccPath);

      let content: string;
      try {
        content = readFileSync(jf.absPath, "utf-8");
      } catch {
        continue;
      }

      const stat = statSync(jf.absPath);
      insertFile.run(jf.ccPath, Math.floor(stat.mtimeMs));

      const messages = parseJsonlMessages(content);
      const chunks = chunkJsonlMessages(messages, jf.ccPath);
      for (const chunk of chunks) {
        const result = insertChunk.run(
          jf.ccPath,
          chunk.lineStart,
          chunk.lineEnd,
          chunk.text
        );
        const chunkId = Number(result.lastInsertRowid);
        allChunksForEmbedding.push({ id: chunkId, text: chunk.text });
        totalChunks++;
      }
    }
  });

  indexTransaction();
  console.error(`[indexer] Indexed ${totalChunks} chunks from ${filesToIndex.length + jsonlToIndex.length} files (${filesToIndex.length} MD + ${jsonlToIndex.length} JSONL)`);

  // 计算 embeddings（如果有 provider）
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
