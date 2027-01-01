# 从分身派发到联合发布

[README](../README.md) · [岗位能力库](../references/crew.md) · [首次使用](getting-started.md) · [基础命令](../references/records.md)

只讨论时直接告诉助手人员、需求和限制。沿用工单时把下文的版本、审核与证据放回原单。只有选择 Git 管理任务时才用 `team.py`。所有示例均使用虚构人员，演示各岗位各自执行的动作，不能由一人代签。

## 先跑一次离线演练

在 Skill 根目录使用 Python 3.10+。工作台和不读取项目 YAML 的能力检测只需标准库。其余脚本需 PyYAML 6.x。路径与编号换成实际值。

```sh
python -B -X utf8 scripts/scenario.py
```

演练先展示李四的服务、数据与只读预审三个分身计划，再由王五接手开发。钱七准备后端和移动端清单，孙工、赵六、张三、陈经理分别复核、测试、验收和授权。换包后原清单核对失败，钱七撤回候选，重新提交后各人复核新版。演练不启动真实代理、不操作业务系统、不执行部署。可对照[示例输出](scenario-output.txt)。

## 1. 为当前任务找专项 Skill

> 我是李四。请检查后端模块能用哪些专项 Skill，再按服务、数据库和只读预审拆任务。先给分工，不要改代码。

```sh
python -B scripts/capabilities.py --root workspace/backend java-springboot mysql
python -B scripts/capabilities.py --root workspace/backend --project workspace/team --role backend
```

`--root` 指向实际模块，`--project` 指向已启用完整协作的根目录。脚本检查模块根的 Maven、Gradle、Flutter、TypeScript、package.json 常见依赖，输出候选能力。未覆盖的子模块与原生端按实际栈另行核对。默认检查模块的 .agents/skills 和本机常用目录。可重复传 `--dir` 限定检查目录。它只读入口，不能安装或证明执行。指纹只覆盖 SKILL.md 内容，需另行核对关联脚本版本。多份同名入口以项目明确指定且宿主能用的那份为先。

## 2. 检查并行范围与恢复点

[分身计划样例](../assets/agents.json)是助手内部使用的 JSON。用户可以只说自然语言。PowerShell 演示如下。

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$plan = Get-Content -LiteralPath assets/agents.json -Raw -Encoding utf8
$plan | python -B -X utf8 scripts/workbench.py plan
```

`after` 写前置分身 ID，`write` 是同一工作区内的相对文件或目录列表，空列表代表只读。工具检查环、越界路径和父子目录重叠。只做声明范围的文本比较，不会锁文件或阻止实际越界。主会话需再检查实际差异、路径别名和共享文件。每个工作区使用一份计划。

`skills` 是拟用能力，`used` 与 `missing` 记录实际使用及缺失。需要调整能力时先更新推荐列表。`result` 填入口、证据、失败原因和恢复点。由助手根据实际执行更新输入。状态为 planned、running、blocked、done 或 stale。仅当前置都 done 时才把后续工作设为 running。done 要逐一交代拟用能力，主会话仍需验证结果。

以下仅在用户要求保存时执行。把 `$plan` 替换为更新后的脱敏进度。业务模块需要已有 Git 提交。个人快照文件必须新建在私有目录，避免放入任何共享仓、同步盘或团队任务。

```powershell
$checkpoint = Join-Path $HOME 'DEV-17-progress-01.json'
$plan | python -B -X utf8 scripts/workbench.py save --root workspace/backend --file "$checkpoint" --watch workspace/team/.ai-team/contracts/API-17.md
python -B -X utf8 scripts/workbench.py resume --root workspace/backend --file "$checkpoint" --watch workspace/team/.ai-team/contracts/API-17.md
```

`--watch` 可重复。可加当前任务、project.yaml 和重要输入文件。恢复时重新明确允许读取的文件，工具不会按旧快照里的路径自动读取。对比模块位置、分支、提交、工作区是否有改动与指定文件内容。未提交差异只标记存在，不能重建代码。需要另外核对 git diff、暂存区、未跟踪文件和远端同步。变更后重评相关分身与旧结论。没有快照时依据已有材料继续。

## 3. 管理多人任务与岗位移交

```sh
python -B scripts/team.py --root workspace check --base HEAD
python -B scripts/team.py --root workspace report --iteration S1
python -B scripts/team.py --root workspace report --period day
python -B scripts/team.py --root workspace report --period week --iteration S1
```

`check` 对新建任务比对创建计划摘要，包括有序审核链、仓库、执行角色、依赖和范围。发现误改时保留双方差异核实。摘要不能防止人为重算或移除。合并评审使用 `--base` 指定**可信的合并前提交号**，核对既有任务是否被删除、原计划或既有事件和接手记录是否被改写。HEAD 仅适合与当前本地提交比工作区。新增任务、配置和真实签署需单独评审。旧任务保持可读，缺少创建摘要时不会自动补写。

日报和周报按 UTC 当日零时或本周一零时至当前的任务事件生成。进度、下一步、待办与风险始终是当前本地快照。任务按当前步骤只计一次，数量不能推导工作时长。阻塞数为直接依赖，进一步查 `impact`。核对跨任务修改范围、待接手、退回、逾期和独立性。只输出报告，不发送。

```sh
python -B scripts/team.py --root workspace create DEV-18 --title 扣减适配 --iteration S2 --requirement REQ-017@v3 --role backend --repo backend --flow delivery --depends API-17 --scope backend:src/outbound --due 2027-02-15
```

`--scope` 可重复，按仓库逻辑名和相对路径声明，不能替代真实代码差异检查。`--due` 为可选 UTC 截止日。示例假设 API-17 已存在。相同需求编号的不同版本存在硬依赖时，先核对兼容性。上游完成且确认可以复用后，经办人开工时提供依据。

```sh
python -B scripts/team.py --root workspace record DEV-18 start --by li --reuse "兼容评审 CR-18，v3 沿用 v2 的批次字段"
```

如需改契约，保留旧记录，建立新版本任务并重新分工。新旧证据分开。其他需求编号之间的依赖也要人工核实。

执行岗位经授权换人后，旧负责人和新负责人都能看到待接手提示。新负责人确认代码位置、未合并内容、分身是否仍在写入及遗留验证，再亲自登记。

```sh
python -B scripts/team.py --root workspace receive DEV-18 --by wang --evidence "移交单 H-18，已核对分支、迁移和未测项"
```

完成接手前不能开工、提交、通过审核、通过发布就绪检查或登记部署。待审人员仍可退回材料。旧任务无创建负责人时，只能从历史开始或提交事件推断。审核岗位变化另按[岗位移交](../references/roles.md)确认。接手不修改旧署名或系统权限。

## 4. 多端联合提测与换包

```sh
python -B scripts/team.py --root workspace create REL-17 --title 分批出库发布 --iteration S1 --requirement REQ-017@v2 --role ops --repo backend --repo mobile --flow release --joint
python -B scripts/team.py --root workspace record REL-17 start --by qian
python -B scripts/team.py --root workspace record REL-17 submit --by qian --ref manifest-1 --part backend=backend-105 --part mobile=android-109 --evidence releases/manifest-1.md
```

联合测试可选含 verify 的 delivery 流程，发布才用 release。`--joint` 要求提交时每个登记仓库恰好有一个版本。一个仓有多个包时用不可变子清单 ID 关联。以 `--ref` 锁定整份清单，另附[发布证据](../assets/release.md)中的提交、配置、迁移和回退信息。同样的制品标识不得复用给另一个包。

由不同真人依次按同一版本完成审核、测试、验收和授权。每个环节保留该次提交的组合，若合并时只改了提交中的组件标识，后续核对会报告历史清单不一致。钱七在发布前依据实际取到的版本运行以下只读核对。

```sh
python -B scripts/team.py --root workspace ready REL-17 --part backend=backend-105 --part mobile=android-109
```

只核对登记的流程阶段和标识。工具不下载制品、验证包内容或控制真实发布。还要核实窗口、环境、审批和恢复条件。实际部署后登记 `record REL-17 deploy` 时也需传相同的 `--part` 列表和真实结论、版本与证据。

若已换包且尚未部署，经办人可以撤回当前候选，保留历史。

```sh
python -B scripts/team.py --root workspace record REL-17 withdraw --by qian --ref manifest-1 --evidence "客户端换为 110，原清单停止使用"
python -B scripts/team.py --root workspace record REL-17 submit --by qian --ref manifest-2 --part backend=backend-105 --part mobile=android-110 --evidence releases/manifest-2.md
```

新提交从第一道审核重新开始。撤回不替代原审批系统中的撤销操作。已部署或已完成的变更走新任务或故障处理，不能改写历史。
