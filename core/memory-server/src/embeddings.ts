/**
 * Embedding API 封装 — auto-select 策略
 *
 * 检测顺序：OPENAI_API_KEY → 纯 FTS5 降级
 */
import OpenAI from "openai";

export interface EmbeddingProvider {
  embed(texts: string[]): Promise<number[][]>;
  dimensions: number;
  name: string;
}

class OpenAIEmbeddings implements EmbeddingProvider {
  private client: OpenAI;
  readonly dimensions = 1536;
  readonly name = "openai/text-embedding-3-small";

  constructor(apiKey: string) {
    this.client = new OpenAI({ apiKey });
  }

  async embed(texts: string[]): Promise<number[][]> {
    // Batch in groups of 100 (OpenAI limit is 2048)
    const results: number[][] = [];
    for (let i = 0; i < texts.length; i += 100) {
      const batch = texts.slice(i, i + 100);
      const response = await this.client.embeddings.create({
        model: "text-embedding-3-small",
        input: batch,
      });
      for (const item of response.data) {
        results.push(item.embedding);
      }
    }
    return results;
  }
}

class NoEmbeddings implements EmbeddingProvider {
  readonly dimensions = 0;
  readonly name = "none (FTS5 only)";

  async embed(_texts: string[]): Promise<number[][]> {
    return [];
  }
}

let _provider: EmbeddingProvider | null = null;

export function getEmbeddingProvider(): EmbeddingProvider {
  if (_provider) return _provider;

  if (process.env.OPENAI_API_KEY) {
    _provider = new OpenAIEmbeddings(process.env.OPENAI_API_KEY);
    console.error(`[memory-search] Using embedding: ${_provider.name}`);
    return _provider;
  }

  _provider = new NoEmbeddings();
  console.error(`[memory-search] No embedding API key found, using FTS5 only`);
  return _provider;
}

export function hasVectorSupport(): boolean {
  return getEmbeddingProvider().dimensions > 0;
}
