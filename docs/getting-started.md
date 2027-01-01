# 第一次和同事一起用

[返回 README](../README.md) · [助手组队规则](../references/onboarding.md) · [完整交接练习](wms-handoff.md)

把下面任意一段发给能读取 `human-ai-dev-team/SKILL.md` 的助手。三个场景都可以单独开始。名字和任务仅供演示。

## 只想知道怎么分工

> 按 human-ai-dev-team 来。仓库系统要支持分批出库。张三负责项目和产品，李四负责架构和后端，王五负责前端和移动端，赵六测试，钱七运维。只讨论，别读项目或改文件。第一周谁做什么？

| 真人 | 第一批可交付的东西 | 谁接着做 |
| --- | --- | --- |
| 张三 | 明确整单与分批规则，给出库存与流水验收表 | 李四写契约，赵六设计反例 |
| 李四 | 定义批次、重试和旧终端行为，契约确认后实现 | 独立同事复核，张三确认，王五联调 |
| 王五 | 先用模拟数据演示超时重试，再按已确认契约对接 | 赵六核对端与服务构建 |
| 赵六 | 准备超量、重复提交和旧终端场景 | 失败交给对应开发，复测指向新构建 |
| 钱七 | 核对环境、制品、监控与恢复条件 | 缺发布授权时停在准备阶段 |

如果团队要求独立技术复核，目前还没指明谁复核李四的交付。助手应先给出以上分工，再点出这个缺口。兼岗不需要两个账号，给出分工也不会创建项目。

## 已经有禅道工单

> 禅道 BUG-42，需求 REQ-017@v2。测试在 Android 108 复现了超时重试重复扣库存。王五给了 109，还没给后端版本。请替赵六起草复测评论，别发出去。

可以直接粘贴到原单的草案如下。

> BUG-42 待复测。原失败构建为 Android 108，候选为 109。请王五补充配套后端构建及安装包位置。赵六在相同数据条件下重放同一批次的超时请求，预期只扣一次且只有一条有效流水。复测尚未执行，结果待补。

工单继续管理状态。无需导入历史、建立 `.ai-team` 或安装 Python。若助手没有工单访问能力，提供脱敏摘录即可。

## 想让同事同步后看到各自待办

> 沿用上面的五人分工。孙工负责独立技术复核。项目 WMS，协作仓 wms/team.git，后端 wms/backend.git，Web 和移动端在 wms/web.git。协作仓已在当前目录。契约由孙工审核后张三确认，开发交付中间增加赵六独立测试。只预览，发布继续走原系统。

助手可以提出 `zhang / li / wang / zhao / qian / sun` 作为示例 ID，优先用团队已有 ID。确认每个人对应的 ID 和协作仓路径，检查预览中的两条流程。

- 契约由李四经办，孙工审核，张三确认。
- 每份开发交付由李四或王五经办，孙工审核，赵六独立测试，张三确认。钱七的发布准备不等于获得上线授权。

确认预览无误后，再说「同意按刚才预览的人员、流程和目录启用完整协作。只初始化并检查，不要提交」。项目负责人只做一次。助手报告本地检查结果和零条初始任务。原来的 BUG-42 仍归禅道管理。

待负责人按项目流程共享配置并登记新任务，成员同步后可以说「我是李四，列出我现在能做和正在等的任务，附上游版本」。多人协作使用同一份共享记录，负责人无需给每个人重新组队。

## 可选的本地演练

仅供想验证工具行为的同事。在 Skill 根目录打开 PowerShell，使用 Python 3.10+。这段只在系统临时目录创建空的练习目录，`preview` 本身不写项目。

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$work = New-Item -ItemType Directory -Path (Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
$draft = Get-Content -LiteralPath assets/onboarding.json -Raw -Encoding utf8
python -B -X utf8 scripts/onboard.py --root "$work" probe
$draft | python -B -X utf8 scripts/onboard.py --root "$work" preview
Test-Path -LiteralPath (Join-Path "$work" '.ai-team')
```

预期看到两条流程、一个预览编号，最后为 `False`。要试一次冲突，可把 `$draft.Replace('"reviewer": "sun"', '"reviewer": "li"')` 传入同一条预览命令。应报告独立性冲突，不生成配置。

决定仅在上面这个虚构练习目录继续时，在同一个窗口运行以下命令。写入需要 [PyYAML 6.x](../requirements.txt)。使用原始 `$draft`，不要把虚构配置用于实际业务仓。

```powershell
$number = Read-Host '输入刚才原方案的预览编号'
$draft | python -B -X utf8 scripts/onboard.py --root "$work" apply --confirm $number
python -B -X utf8 scripts/team.py --root "$work" check
python -B -X utf8 scripts/team.py --root "$work" board --member li
```

第一次应显示李四有架构与后端两个岗位，还没有任务。再次写入同一目录会被拒绝。手动练习保留在 `$work`，方便检查。若要演示包含退回和重新审核的完整流程，可另跑 `python scripts/demo.py`，该演练使用独立的临时项目并自动清理。
