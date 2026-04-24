# awesome-gpt-image-2-skill

Codex skill。把社区积累的 gpt-image-2 prompt 案例库变成可检索的 skeleton——用户给一句模糊需求（"广州春天小红书配图"），skill 自动挑最匹配的 case，改写 prompt，直接调用 Codex 内置 `image_gen` 工具出图。

> **只能在 Codex 用**。skill 依赖 Codex 内置的 `image_gen` 工具，Claude Code 目前没有对等工具，所以这个 skill 跑不起来。

## 解决什么问题

`image_gen` 的默认模板在中文场景（小红书风、海报、人物立绘、中式海报）偏弱。社区里已经沉淀了大量在 X/Twitter 验证过的优质 prompt，但散落在 README 里没法直接用。

这个 skill 做三件事：

1. **抓取**：把上游 awesome list 的 README 解析成结构化 case（id / category / tags / title / author / prompt）
2. **检索**：用户一句话 → skill 按 tag/category 排序挑 top-1 → 读完整 prompt
3. **改写**：保留原 prompt 的风格 DNA（光线、构图、材质），替换主体，调 `image_gen` 出图

## 快速开始

### 1. 克隆上游数据源（必需）

```bash
git clone git@github.com:EvoLinkAI/awesome-gpt-image-2-prompts.git ~/Desktop/git/awesome-gpt-image-2-prompts
git clone git@github.com:Anil-matcha/Awesome-GPT-Image-2-API-Prompts.git ~/Desktop/git/Awesome-GPT-Image-2-API-Prompts
```

路径必须和脚本里的 `SOURCES` 一致。用 SSH remote（`git@github.com:...`）——HTTPS 在国内访问 GitHub 太慢，ls-remote 会超时。

### 2. 装到 Codex skill 目录

本仓库同步到 `~/.codex/skills/gpt-image-prompt-lib/`（推荐 Desktop 维护源码 + rsync 到这里，见下文"从源码仓库安装到 skill 目录"）。

### 3. 首次生成 case 库

```bash
cd gpt-image-prompt-lib
python scripts/sync_cases.py
```

完成后 `references/case-index.md` 和 `references/case-library.md` 就准备好了。

## 目录结构

```
.
├── SKILL.md                    # skill 工作流定义（Codex 读这个）
├── README.md                   # 本文件
├── scripts/
│   ├── sync_cases.py           # 多源同步：拉上游 README → 结构化 case 库
│   ├── check_updates.py        # 快速检查上游是否有新 commit（1h 缓存）
│   ├── tag-vocabulary.yaml     # 风格标签白名单（8 维度，防标签爆炸）
│   ├── test_sync_cases.py      # 单元测试
│   └── fixtures/               # 测试用的迷你 README 样本
└── references/
    ├── case-index.md           # 索引：- [id] category | tags | title (@author)
    └── case-library.md         # 完整 prompt 库（按 id 可 grep）
```

## 数据源

| 源 | 仓库 | Case 数 |
|---|---|---|
| EvoLinkAI | [awesome-gpt-image-2-prompts](https://github.com/EvoLinkAI/awesome-gpt-image-2-prompts) | 163 |
| Anil-matcha | [Awesome-GPT-Image-2-API-Prompts](https://github.com/Anil-matcha/Awesome-GPT-Image-2-API-Prompts) | 35（去重后） |
| **合计** |  | **198** |

跨源去重按 X/Twitter 源 URL 匹配（EvoLinkAI 优先，它有 Case 编号、更结构化）。

## 脚本用法

### sync_cases.py

```bash
# 默认：两个源都同步，tagger=manual（新 case 的 tag 留空，等 Claude 交互打标）
python scripts/sync_cases.py

# 跳过 git pull
python scripts/sync_cases.py --no-pull

# 只同步某个源
python scripts/sync_cases.py --sources evolinkai
python scripts/sync_cases.py --sources anilmatcha

# 切换 tagger 模式：
#   manual（默认）= 沿用 index 里已有的 tag，新 case tag 留空
#   llm           = 调 OpenAI 重新打标（需要 OPENAI_API_KEY）
#   hybrid        = 已有 tag 保留，新 case 调 LLM
python scripts/sync_cases.py --tagger hybrid
```

**推荐用 `manual`**——新 case 的 tag 由 Claude（skill 交互时）或你手动在 `case-index.md` 里填。原因：不用 OpenAI key、tag 质量更高、免费。

### check_updates.py

```bash
# 检查上游有没有新 commit。fresh/offline → exit 0；有源 stale → exit 1
python scripts/check_updates.py

# 强制实时检查（忽略 1h 缓存）
python scripts/check_updates.py --force

# 自定义缓存 TTL
python scripts/check_updates.py --ttl 600    # 10 分钟
```

性能：首次 live 检查 ~7 秒（两源并行），命中缓存 <50ms。

## Skill 工作流（简版）

Codex 触发 skill 后，执行顺序：

```
Step 0  check_updates.py → 如有新 commit：sync_cases.py → 如有未打标 case，问用户要不要打
Step 1  从用户输入提取 subject/usage/style/language
Step 2  读 references/case-index.md
Step 3  按 category → tags → subject → region 四级优先级排序
Step 4  挑 top-1 case
Step 5  grep references/case-library.md 读完整 prompt
Step 6  改写 prompt（保留 style DNA，替换 subject）
Step 7  调 image_gen 直接出图
```

完整细节见 [SKILL.md](SKILL.md)。

## 扩展

### 新增数据源

在 `scripts/sync_cases.py` 的 `SOURCES` 列表加一项：

```python
Source(
    name="yoursource",
    path=Path.home() / "Desktop/git/your-repo",
    id_prefix="yourpref-",
    parser=parse_yoursource_readme,      # 写一个适配你上游 README 格式的 parser
    category_map={"Upstream Section Name": "slug"},
)
```

然后实现 `parse_yoursource_readme(text, category_map) -> list[Case]`。参考 `parse_evolinkai_readme` 或 `parse_anilmatcha_readme` 的实现模板。

### 新增 tag

编辑 `scripts/tag-vocabulary.yaml`，在对应维度（medium / mood / lighting / ...）下添加。规则：

- 小写
- 用 `-` 连接（`soft-light` 不是 `soft_light`）
- 语义单一（`cinematic` 不要改成 `cinematic-moody-editorial`）

### 新增分类

在 `EVOLINKAI_CATEGORY_SLUGS` 或 `ANIL_CATEGORY_SLUGS`（`sync_cases.py` 顶部）加映射。同时要在 `SKILL.md` 的 Step 3 P1 规则里加对应的中文→slug 映射，否则新分类无法被检索。

## 测试

```bash
python -m pytest scripts/test_sync_cases.py -q
```

16 个测试覆盖 parser、tag 白名单校验、tagger 三种模式。

## 从源码仓库安装到 skill 目录

推荐的开发流：`~/Desktop/git/gpt-image-prompt-lib/` 作为源代码仓库（带 `.git`），改完后 rsync 到 Codex 的 skill 安装位置：

```bash
rsync -av --delete \
  --exclude='.git/' --exclude='__pycache__/' \
  --exclude='.pytest_cache/' --exclude='.venv/' \
  ~/Desktop/git/gpt-image-prompt-lib/ \
  ~/.codex/skills/gpt-image-prompt-lib/
```

## 设计取舍

- **不调 OpenAI API 打标**：skill 在 Codex 里运行时，模型本体就是 LLM，让它直接读 prompt 打标，比调 `gpt-4o-mini` 质量高且零成本
- **不做 embedding 检索**：case 总量 <500，tag/category 排序够用，避免引入向量库依赖
- **数据生成时做结构化，不做 runtime parsing**：`case-index.md` 是扁平文本，skill 读起来 <5KB，比解析上游 README 快 100 倍
- **跨源去重按 X URL**：同一个社区名作（如 `@BubbleBrain` 的霓虹人像）在多个 awesome list 会出现，按 source URL 去重最可靠
- **Tag 白名单 + 强制过滤**：防止"标签爆炸"——无论 Claude 还是 LLM 都可能发明新词，但只有词表内的才被保留

## License

代码部分：MIT（如需可另加 LICENSE 文件）。
数据部分（`references/*`）：继承上游仓库的 license——具体见：

- [EvoLinkAI LICENSE](https://github.com/EvoLinkAI/awesome-gpt-image-2-prompts/blob/main/LICENSE)
- [Anil-matcha LICENSE](https://github.com/Anil-matcha/Awesome-GPT-Image-2-API-Prompts/blob/main/LICENSE)

## 致谢

感谢上游社区的贡献：[EvoLinkAI](https://github.com/EvoLinkAI) 和 [Anil-matcha](https://github.com/Anil-matcha)，以及所有原始 prompt 作者（case 文件里都标了 `@author`）。
