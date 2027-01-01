# Git 文件模式

零配置讨论与已有工单协作均无需本章命令。首次组队优先由助手根据自然语言生成预览，详见[组队指南](onboarding.md)。原 `init --config` 入口继续兼容已确认的配置文件。

联合提测、受保护的审核链、执行人接手、迭代报告与个人恢复详见[操作手册](../docs/team-operations.md)。新任务含 `plan`、`baseline` 和 `handoffs`。项目配置仍使用 schema 1。升级前统一团队工具版本，旧脚本不识别新增任务字段。旧记录可以读取，缺少创建基线时需配合 Git 核对。

## 本地工具

需要 Python 3.10+ 与 PyYAML 6.x。示例命令从 Skill 根目录运行，`workspace` 换成实际存在的协作根目录，实际调用也可传绝对路径。脚本不读取本机凭据，不做 Git 网络操作。缺少依赖时可以只读整理资料和草案，不冒充已完成校验。安装依赖见 [README](../README.md)。

```sh
python scripts/team.py --root workspace init --config confirmed.yaml
python scripts/team.py --root workspace check
python scripts/team.py --root workspace board
python scripts/team.py --root workspace board --member li
python scripts/team.py --root workspace show API-17
python scripts/team.py --root workspace impact REQ-017@v2
```

`init` 不覆盖已有目录。`.ai-team/project.yaml` 含以下字段，参考 [完整示例](../assets/wms-multi.yaml)。

| 字段 | 内容 |
|---|---|
| schema、id、name | 整数 1、稳定项目 ID、显示名 |
| mode、repositories | mono 使用相对目录，multi 使用仓库定位符。键为逻辑 ID |
| members | 稳定真人 ID 映射显示名，一位真人只使用一个 ID |
| roles | 岗位 ID 映射 name、owner 与可选 `skills` 列表；owner 必须是登记的单个成员 ID，`skills` 为建议加载的专项 Skill 名称（`board`/`show` 会自动透出） |
| flows | 自定义流程名映射**有序**步骤与岗位 ID，选择本项目需要的步骤 |

ID 只用英文字母、数字、下划线和短横线，首字符用字母或数字。纯数字编号及 YAML 特殊值如 `on`、`no` 请加引号。流程按 `review → verify → accept → authorize → deploy` 排序，可按工作类型选子集。同一流程的每个独立步骤需要不同成员，执行者也不能担任审核、测试、确认或授权步骤；但发布流程经独立审批人 `authorize` 后，允许运维既准备并提交发布清单，又执行最终 `deploy` 记录（5 人即可走通完整发布，6 人分担同样支持）。含发布授权必须先有审核、测试和业务确认。部署结果记录必须有授权。没有独立复核需要的日常操作可放在上级任务的工作笔记中。

## 创建、查询和交接

```sh
python scripts/team.py --root workspace create API-17 --title 出库契约 --iteration S1 --requirement REQ-017@v2 --role architect --repo team --flow contract
python scripts/team.py --root workspace create DEV-17 --title 出库联调 --iteration S1 --requirement REQ-017@v2 --role backend --repo backend --repo web --flow delivery --depends API-17
```

- 逐任务生成 `tasks/<ID>.yaml`。`--depends` 和 `--repo` 可重复。只填真实的硬依赖，上游完成后才可 start。允许提前开展的测试设计应拆成独立任务。只追踪信息的关联放工作文档。
- 需求使用 `编号@版本`，`impact` 接受任务 ID、需求编号或带版本的需求，沿下游依赖传递，**不读取代码推断隐藏影响**。后续仍须核对实际契约、代码和测试。
- `board` 展示全部；存在独立性冲突时会在末尾汇总告警。`board --member` 只看该成员相关的未完成项，自动拆分为 `[待我处理]` 与 `[我跟进中 / 等待上游或他人]` 两栏。对已完成的上游，待办显示交付版本、证据位置和最终记录。查看单个任务的完整轮次与历史事件请用 `show <ID>`。
- 任务不是每次改代码的中间草稿。创建时固化流程 `gates`，任务执行角色是 `role`。`history` 为事件序列，当前状态由历史推导。不要直接改写历史、已确认版本或旧审核链。需求取消或拆分重来时，使用 `record <ID> cancel --by <成员> --evidence <原因>` 留痕归档，不要手动删除任务文件；若下游依赖已取消任务，`board` 和 `check` 会给出提示。

```sh
python scripts/team.py --root workspace record API-17 start --by li
python scripts/team.py --root workspace record API-17 submit --by li --ref api-v2-r1 --evidence contracts/API-17.md
python scripts/team.py --root workspace record API-17 review --by sun --ref api-v2-r1 --result pass --evidence reviews/API-17-r1.md
python scripts/team.py --root workspace record API-17 accept --by zhang --ref api-v2-r1 --result return --evidence 缺少旧客户端策略
```

上面是虚构示例。只执行与真实当前成员、已发生事实及授权一致的步骤。`submit` 后依次执行所选步骤。`pass` 表示已经取得本步骤负责人的结论，`return` 表示退回，必须有真实依据。退回后直接重新 `submit`，使用新版本，全部步骤重新开始。`deploy` 只记录已发生的结果，不执行部署。完成后再改动时保留旧任务，按新范围新建关联工作项。

`--ref` 标识不可变文档版本或整份制品清单，跨仓库清单应含各仓库提交与实际构建标识。`--evidence` 记录可定位的证据或说明，例如合并请求、测试记录路径和退回原因。脚本检查格式、依赖、角色及已登记清单的一致性，不解析链接或核实内容。正式记录需要复核实际证据和操作者身份。批准后若实际包被替换，拒绝沿用旧结论。

## 合并与扩展

每人同步同一项目的最新资料，先查 `git status -sb` 和 `git rev-parse HEAD`。更新前确认分支、授权、未提交改动和合并风险。脚本写入时有本机短期互斥目录，不能跨电脑加锁。冲突时以真实事件为依据协调后再校验，不自动覆盖他人工作。意外中断遗留 `.write-lock` 时先确认没有写入进程，再处理空锁目录。任务 YAML 由工具维护，说明和证据写在关联文件中，不依赖 YAML 注释保留信息。

既有平台管理任务时继续由它负责状态和身份，仅向协作资料写引用（不运行 `team.py` 建第二套状态账）。典型轻量用法：
1. 在项目指令注明「任务状态以 Jira / 禅道 / GitLab Issue 为准，本仓库只保留编号、契约与交接模板」；
2. 产品、开发、测试、运维仍用本 Skill 按 `assets/` 模板起草变更单、提测单、复测结论和发布清单，把产出粘贴回对应工单或 PR；
3. 成员提问时直接给出工单号和当前分支/构建号，AI 只核对真实版本与缺项，不初始化 `.ai-team/`。

今后可替换任务读取、提交、申请复核等接口，沿用稳定 ID、版本和证据。当前没有后台通知、自动执行、平台适配器或独立数据库。
