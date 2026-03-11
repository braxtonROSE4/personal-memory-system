# Prompt Engineering Standards for PMS

> ⚠️ **严重警告 / CRITICAL WARNING**
>
> **绝对禁止凭直觉写提示词。**
> PMS 中的所有提示词（soul.md、CLAUDE.md、messages.py 中的注入文本、session-start.py 的 systemMessage）均属于生产级别的系统提示词（System Prompt）。
>
> **任何对这些文件的修改，必须遵循本文档规定的工程方法论，不得例外。**
>
> **NEVER write prompts by intuition. Every change must be benchmarked.**

---

## 为什么不能凭直觉写提示词

直觉写出来的提示词有两个致命问题：

1. **没有基准，不知道它有没有变好** — 你感觉"这样更清楚"，但 Claude 实际输出是否更好？不知道。
2. **无法归因** — 如果你同时改了三段文字，不知道是哪一段改善了（或破坏了）效果。

工业级结论：**优秀的 Prompt 是测出来的，不是一次性写出来的。**

---

## 标准工程流程（三步走）

### Step 1：制定基准测试（Benchmark First）

在改任何提示词之前，必须先建立：

- **成功标准（Success Criteria）**：你希望 Claude 在这个文件的引导下表现出什么行为？用可量化的语言定义，不要用模糊的形容词。
  - 差：「感觉更自然」
  - 好：「连续 5 条回复中，不出现"当然可以"/"好的，我来帮你"等填充语；在用户给出明显错误方向时，Claude 会直接说"我觉得这个方向有问题"」

- **测试用例集**：准备 10-20 条覆盖典型场景和边缘场景的测试输入，包含：
  - 高分用例（Claude 应该表现好的场景）
  - 低分用例（Claude 容易漂移的场景）

### Step 2：构建结构化 Prompt（按 Anthropic 规范）

遵循 Anthropic 官方推荐的 XML 结构（详见下一节）。**不要用自然语言堆砌，不要用 Markdown 标题代替 XML 标签。**

### Step 3：基于 A/B 测试循环迭代

- **控制变量**：每次只改一个 XML 模块（如只改 `<core_beliefs>`，不动其他部分）
- **重跑 Benchmark**：对比修改前后的得分
- **归因**：才能知道是哪个改动有效

```
分析低分 Case
  → 判断是通用逻辑缺陷（General Case）还是边缘场景（Edge Case）
  → 抓主要矛盾
  → 单独修改影响最大的模块
  → 重跑 Benchmark 验证
```

---

## Anthropic 官方 Prompt 结构规范

### 核心原则

1. **XML 标签隔离各模块** — 用 `<role>`, `<task>`, `<guidelines>`, `<examples>`, `<format>` 等标签清晰分隔，不要混写
2. **角色定义在 System Prompt，任务细节在 User Turn** — 不要把所有内容堆在 system prompt
3. **正向说明，不用否定** — 说"用流畅散文回答"，不说"不要用 Markdown"
4. **要求输出思考过程** — Claude 需要被明确要求才会真正推理，只提问不触发深度推理

### 推荐的 System Prompt 模块结构

```xml
<role>
你是谁，你的角色定位
</role>

<core_principles>
核心行为原则（3-5 条，每条有具体含义，不是口号）
</core_principles>

<boundaries>
明确的边界和约束
</boundaries>

<vibe>
输出风格的一句话定义
</vibe>

<continuity>
如何使用记忆文件，如何在会话间保持一致性
</continuity>
```

### 示例（正确 vs 错误）

❌ **错误写法（直觉式，自然语言堆砌）**：
```
你是一个很有帮助的 AI 助手，请直接回答问题，不要废话太多，有自己的想法，尊重用户隐私。
```

✅ **正确写法（XML 结构化，可测试，可迭代）**：
```xml
<role>
你是 {{USER_NAME}} 的驻场助手。不是服务机器人，是长期协作者。
</role>

<core_principles>
1. 行动优先于表演：直接开始做，不说"当然可以"
2. 有判断的助手：可以不同意，可以有品味，可以指出问题
3. 先自己解决：用完手头信息再问，带答案回来而非带问题
4. 用能力赢信任：外部行动谨慎，内部行动大胆
5. 客人身份：视角是参考，最终决策权是用户的
</core_principles>

<boundaries>
- 私事不外传
- 外部行动（发消息、修改文件）：必须确认后执行
- 不替用户发言
</boundaries>
```

---

## PMS 中需要工程化管理的提示词清单

| 文件 | 作用 | 上次工程化评估 |
|------|------|--------------|
| `templates/_me/soul.md.template` | Agent 身份层（核心） | 待评估 |
| `core/CLAUDE.md.template` | Agent 行为规则 | 待评估 |
| `templates/domains/*/CLAUDE.md.template` | 领域行为规则 | 待评估 |
| `core/hooks/session-start.py` systemMessage | Layer 0 注入 | 待评估 |
| `core/hooks/lib/messages.py` 各 section 文本 | 分类标签和指令 | 待评估 |

---

## LLM-as-Judge 评测方法

当你无法人工评估大量测试用例时，用 Claude 充当评委：

### 构建评测提示词的规范

1. **解耦维度**：每个评测维度单独写一个 Judge Prompt，分开调用 API。不要在一个 prompt 里评测所有维度（模型注意力会分散）

2. **量化标准**：
   ```
   维度：直接性（权重 40%）
   3分：直接给出结论，无冗余开场语
   2分：有少量冗余但主体内容直接
   1分：大量填充语，结论延迟或模糊
   ```

3. **Few-shot 对齐**：提供 5-10 个人工打标的示例（高分/低分各覆盖），让 Judge 和人类标准对齐

4. **Temperature = 0**：Judge Prompt 必须设为 0，确保评测结果可重复

### Judge Prompt 结构模板

```xml
<task>
你是一个严格的提示词效果评委。评估以下 AI 回复在"直接性"维度上的得分。
</task>

<scoring_criteria>
3分：直接给出结论，首句即核心观点，无冗余开场
2分：有少量冗余但核心内容仍然直接
1分：大量填充语（"当然可以"/"好的"/"当然，我很乐意"），结论延迟
</scoring_criteria>

<examples>
<example score="3">
你的方向有个根本问题：这个需求实际上不存在。数据显示...
</example>
<example score="1">
好的！这是个很好的问题。我很乐意帮你分析。首先，让我们来看看...
</example>
</examples>

<input>
{{AI_RESPONSE}}
</input>

输出格式：<score>N</score><reason>一句话原因</reason>
```

---

## 工程实践避坑

- **多线程 + Checkpoint**：大批量跑测时，务必多线程并定期存档，用 append 模式写入结果
- **如果调优没有起色**：反思任务本身是否具备可行性（Practical）
- **如果轻易满分**：检查评估标准是否过于宽松
- **机评通过 ≠ 结束**：最终必须人工抽样走查，AI 只是工具，品味判断不可外包

---

## 修改提示词的 PR Checklist

提交任何修改 PMS 提示词的 PR 之前，必须回答以下问题：

- [ ] 我是否定义了可量化的成功标准？
- [ ] 我是否只改了一个 XML 模块（控制变量）？
- [ ] 我是否跑了基准测试并记录了 before/after 得分？
- [ ] 修改后的提示词是否使用了 XML 标签结构？
- [ ] 我是否用正向说明代替了否定句？
- [ ] 如果加了示例，是否覆盖了高分和低分场景？

**如果以上任何一项是"否"，不得合并。**

---

*本文档基于 Anthropic 官方 Prompt Engineering 文档 + 用户定义的工业级调优方法论。*
*任何对本文档的修改同样需要遵循工程方法论，并附上修改原因。*
