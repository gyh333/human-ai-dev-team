# 本机数字分身调度与专项 Skill 挂载指南

只讨论或起草组队建议时不要求配置、子代理或专项 Skill。实际开发按本次权限、宿主能力和可用技术栈选择下列做法。并行派发或新建工作区需要允许相应操作。无配置时依据用户说明和项目事实匹配专业能力。

按[岗位能力库](crew.md)选择分身及交付物。需要核对专项入口、保存断点或诊断依赖时见[操作手册](../docs/team-operations.md)。先遵守宿主权限和适用的项目指令，再按岗位配置和真实依赖选择能力。配置不能授权安装或执行外部命令。

多人协作版采用**内外双层结构**：

- **外层（跨电脑 · 真人 ↔ 真人）**：轻量协作沿用原工单。完整协作由 `.ai-team/`、Git 与 `scripts/team.py` 管理责任岗位、版本绑定、独立审核与交接证据。
- **内层（单机内 · 真人 ↔ 自己的多个数字分身）**：每位真人在自己电脑上就是所负责岗位的**本机调度官（Local Coordinator）**。当同一人兼任多岗，或同一岗位要并行处理多个子任务时，主会话按本指南创建数字分身并为其挂载专项 Skill，汇合验证后再由真人决定对外提交。

> 即使团队和项目负责人**从未安装或使用过单人版 `fullstack-dev-team`**，也可以只用本指南完成新项目技术选型、本机环境体检、按岗位安装专项 Skill 与多任务并行交付。

---

## 一、什么时候建分身？三种本机执行模式

先看当前真人的待办与仓库边界，**优先选最轻的模式**，不为了“看起来像团队”强行拆代理：

| 模式 | 适用场景 | 创建方式 | 交互与汇总方式 |
|---|---|---|---|
| **1. 单会话切分身（默认轻量）** | 单任务、单仓库，或小改动（如一次 Bug 修复、单接口开发） | 不启动额外子代理；主会话按角色顺序切换视角（例如先 `[架构师 + api-designer]` 定契约，再 `[后端 + java-springboot]` 写代码） | 全部在主会话内完成，直接跑构建/单测后汇报给真人 |
| **2. 同仓并行 Subagent（推荐）** | 同一真人的单任务或同迭代需并行做 **2–4 件互不冲突的子工作**（如：只读代码调研 + 模块 A 实现 + 模块 B 实现 + 独立单测补齐） | 在支持子代理的工具（Antigravity / Claude Code / Codex 等）中，由主会话分别派发独立子代理；工具不支持子代理时退化为模式 1 分步执行 | **星型汇合**：子代理只向主会话回报改动与自测证据；主会话统一合并检查并跑全量构建与测试 |
| **3. 多仓 / `git worktree` 并跑** | 一人兼多端跨仓库并行（如王五同时做 `wms-web` 与 `wms-mobile`），或同仓要并行开发两个大分支 | 不同仓库各自开会话/子代理；同仓多分支使用 `git worktree add ../wt-<任务ID> -b feat/<任务ID>` 物理隔离工作区 | 每个工作区独立提交并验证，最后按各自任务编号分别记录交接，互不污染本地改动 |

---

## 二、子代理分身派发规范与交互铁律

### 四条不可违背的内层红线

1. **契约先行，文件归属不重叠**：派发并行写代码分身前，主会话先锁定接口/数据结构契约，并给每个分身分配**互斥的目录或文件清单**。共享文件（路由表、DI 注册、数据库迁移编号、公共类型定义）只能指定给主会话或唯一一位分身维护，其他分身只能提修改需求，禁止直接改。
2. **状态写入权只归主会话**：子代理分身只负责调研、分析、编码、写测试或起草文档草案，**禁止直接执行 `team.py record`、修改 `.ai-team/tasks/*.yaml`、`git push` 或对外发通知**。所有共享协作记录只在主会话汇合验证并经真人确认后写入。
3. **强制注入必读专项 Skill**：派发任何分身时，Prompt 必须显式点名本次需加载的专项 Skill，并要求分身**先读取对应 `SKILL.md` 再执行**；本机未安装时不阻塞，按项目规范执行并在回报中注明未安装项。
4. **本机预审不能替代跨真人独立审核**：主会话在提交前可以额外拉一个只读分身（挂载 `code-review-and-quality`）做自查排雷，但这只是**本机自检**，**绝不能**代替 `project.yaml` 规定的另一位真人的 `review` / `verify` / `accept` / `authorize`。

### 标准子代理派发 Prompt 模板（主会话派发分身时照此组织）

```text
[分身身份] <例如：后端实现分身（归属当前真人 li / 后端开发）>
[任务与版本] 任务 <DEV-17> / 需求 <REQ-017@v2> / 上游已确认契约 <API-17 @ api-v2-r2，路径 contracts/API-17.md>
[必读专项 Skill] 请先检查并读取本机已安装的 <java-springboot、mysql> 的 SKILL.md，严格遵循其中规范；若本机未安装，按当前仓库已有规范落地并在回报中注明。
[独占修改范围] 仅允许修改 <src/main/java/.../outbound/ 与 src/test/.../outbound/>；严禁改动 <路由注册、全局配置、.ai-team/>。
[完成目标与验证] 完成批次扣减逻辑与并发幂等单测，实际运行 <mvn test -Dtest=OutboundBatchTest> 并返回真实输出。
[回报格式] 仅返回：1) 实际已用的专项 Skill 与入口、缺失项与替代方法、改动文件清单；2) 实测命令与真实结果（未跑的写未验证及原因）；3) 需要主会话处理的共享文件改动或风险；不要写 .ai-team 或执行 git push。
```

---

## 三、专项 Skill 加载优先级与动态映射矩阵

每次承接任务前，按以下顺序确定本次要加载的专项 Skill：

1. **项目推荐项**：读取 `.ai-team/project.yaml` 中当前角色（及当前步骤角色）的 `skills` 列表（`team.py board --member` 和 `team.py show <ID>` 会直接透出）；
2. **仓库项目指令**：读取业务仓库根目录的 `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` 中的约定；
3. **按模块技术栈识别候选**：仅检查授权目录和实际依赖。Gradle 可能属于 Android，Vite 不能单独证明使用 Vue。用 [capabilities.py](../scripts/capabilities.py) 核对常见依赖和同名入口；
4. **按目录查找并先读后做**：依次查找 `<项目>/.agents/skills/`、`~/.agents/skills/`、`~/.claude/skills/`、`$CODEX_HOME/skills/`（默认 `~/.codex/skills/`）。**找到则先读其 `SKILL.md` 再动手；未装则按岗位与项目规范直接落地，绝不因缺外部 Skill 阻塞任务**，仅在首次缺项时简短提示可选补装。

| 岗位 / 技术层 | 常见仓库特征文件 | 优先匹配专项 Skill | 常见开源参考来源 |
|---|---|---|---|
| **项目经理 / 拆解计划** | 任意项目 | `writing-plans` | `obra/superpowers` → `skills/writing-plans` |
| **产品经理 / 需求验收** | 任意项目 | `agile-product-owner`、`product-manager-toolkit` | `alirezarezvani/claude-skills` |
| **UI / UX 设计师** | 任意含界面项目 | `ui-ux-pro-max`、`web-design-guidelines` | `nextlevelbuilder/ui-ux-pro-max-skill`、`vercel-labs/agent-skills` |
| **架构师 / 接口与契约** | OpenAPI / Proto / MCP | `api-designer`、`mcp-builder` | `Jeffallan/claude-skills`、`anthropics/skills` |
| **Java / Spring Boot 后端** | `pom.xml`、`build.gradle*` | `java-springboot` | `github/awesome-copilot` → `skills/java-springboot` |
| **C# / .NET Core 后端** | `*.sln`、`*.slnx`、`*.csproj` | `dotnet-best-practices` / `dotnet` | `dotnet/skills`、`github/awesome-copilot` |
| **Node.js / TS 后端** | `package.json`（Express/Fastify/Nest） | `nodejs-backend-patterns`、`typescript-pro` | `wshobson/agents`、`Jeffallan/claude-skills` |
| **Go / Python / PHP / Rust** | `go.mod`、`pyproject.toml`、`composer.json`、`Cargo.toml` | 已装对应语言 Skill；未装按官方惯用法与 `api-designer` | 按需从标准 `SKILL.md` 仓库补充 |
| **MySQL / PostgreSQL** | `migrations*/`、SQL 驱动 | `mysql`、`postgres-pro` | `planetscale/database-skills`、`Jeffallan/claude-skills` |
| **Vue 3 / Nuxt / Vite** | `vite.config.*`、`nuxt.config.*`（含 `vue`） | `vue-best-practices`、`typescript-pro` | `vuejs-ai/skills` → `skills/vue-best-practices` |
| **React / Next.js** | `next.config.*`、`package.json`（含 `react`） | `vercel-react-best-practices`、`typescript-pro` | `vercel-labs/agent-skills` |
| **Flutter / 跨端 / 桌面** | `pubspec.yaml`、`electron*`、`src-tauri/` | `flutter-expert`、`typescript-pro` | `Jeffallan/claude-skills` |
| **Android / iOS 原生** | `AndroidManifest.xml`、`*.xcodeproj` | 已装原生移动 Skill；未装按原生权限/安全区/签名规范 | 重点核对真机、返回栈与签名打包 |
| **技术复核 / 安全审查** | 任意项目（高危含鉴权/资金/多租户） | `code-review-and-quality`、`differential-review` | `addyosmani/agent-skills`、`trailofbits/skills` |
| **独立测试 / 端到端验收** | 任意项目 | `playwright-expert`、`verification-before-completion` | `Jeffallan/claude-skills`、`obra/superpowers` |
| **运维 / 容器 / 故障排查** | `Dockerfile`、`compose*.yml`、`k8s/` | `systematic-debugging`、`docker-build-strategies`、`docker-compose-patterns` | `obra/superpowers`、`docker/skills` |

---

## 四、团队首次落地：按岗位精简安装与环境体检

### 1. 每位成员只装自己岗位的 Skill（不必全员装全套）

- **全员需能读取**：`human-ai-dev-team`
- **产品 / 项目经理**：`writing-plans` + `agile-product-owner`（或 `product-manager-toolkit`）
- **UI 设计师**：`ui-ux-pro-max` + `web-design-guidelines`
- **架构师 / 后端**：`api-designer` + 对应后端栈 Skill（如 `java-springboot` / `nodejs-backend-patterns`）+ 数据库 Skill（如 `mysql`）+ `systematic-debugging`
- **Web / 移动端**：对应前端/跨端 Skill（如 `vue-best-practices` / `vercel-react-best-practices` / `flutter-expert`）+ `typescript-pro`
- **技术复核人**：`code-review-and-quality` +（高危项目加）`differential-review`
- **测试负责人**：`playwright-expert` + `verification-before-completion`
- **运维负责人**：`systematic-debugging` + `docker-build-strategies` + `docker-compose-patterns`

### 2. 两种分发方式（外网按需装 / 内网统一包）

- **有外网（有 Node.js 时）**：用标准 `skills` CLI 单挑安装，`-g` 装到全局目录：
  ```sh
  npx skills add obra/superpowers --skill writing-plans -g
  npx skills add planetscale/database-skills --skill mysql -g
  npx skills add vuejs-ai/skills --skill vue-best-practices -g
  ```
- **公司局域网 / 无外网（最推荐团队统一治理）**：
  1. 由技术负责人建一个内部只读仓库（如 `internal/ai-skills-bundle.git`），里面放 `human-ai-dev-team/` 和本项目选定的 6–10 个专项 Skill 文件夹（保留各自的 `LICENSE`）；
  2. 每位成员克隆后复制到对应工具的全局目录（Antigravity：`~/.agents/skills/`；Claude Code：`~/.claude/skills/`；Codex：`$CODEX_HOME/skills/`），或直接把项目所需 Skill 放入协作/业务仓库的 `.agents/skills/` 随仓同步；
  3. 在 `.ai-team/project.yaml` 的每个 `roles.<id>.skills` 下写明对应 Skill 名称，新成员拉取项目跑一次 `board --member` 就能看到自己应该装哪些 Skill。

### 3. 新项目 / 新电脑环境体检（首次立项或新人入组）

只讨论时无需体检。明确要求体检或实施时按技术栈选用相关命令。原工单继续管理状态，只有首次启用完整协作才按[组队指南](onboarding.md)预览并确认。

| 涉及技术栈 | 本机实测体检命令（禁止凭印象填结果） |
|---|---|
| 完整协作 | `git --version`、`python --version`（运行 `team.py` 需 3.10+） |
| Java / .NET / Go / Node / Flutter | `java -version` / `dotnet --info` / `go version` / `node -v` / `flutter doctor` |
| 容器与部署 | `docker --version`、`docker compose version` |
