# 分批出库交接练习

[返回 README](../README.md) · [多仓库配置](../assets/wms-multi.yaml) · [自动演练输出](./demo-output.txt) · [命令说明](../references/records.md)

本练习演示完整协作，直接使用一份预先确认的多仓库配置。只想体验分工、复用现有工单或从自然语言开始组队，可先看[首次使用](getting-started.md)，无需做本练习。

用一个临时项目，看李四的两个岗位如何交接。李四先以架构师身份提交契约 `API-17`，再以后端开发身份接手 `DEV-17`。中间需要孙工做技术复核，张三确认业务规则。

**只想看结果**，在 Skill 根目录运行 `python scripts/demo.py`。自动演练会清理临时目录。下面的手动练习会留下记录，便于逐步检查，并额外包含两次预期失败。

> [!IMPORTANT]
> 所有人名、证据和决定都是虚构的。只在这个独立练习中模拟不同成员。在真实项目中，每个人只执行自己的步骤，正式确认必须有对应真人对指定版本的明确决定或可核实的既有审批。

## 1. 准备隔离目录

从 Skill 仓库根目录执行。需要 Python 3.10+ 与 PyYAML 6.x，缺少依赖时先执行 `python -m pip install -r requirements.txt`。下文使用 Skill 目录旁的 `../wms-practice`，确保该路径尚不存在。若已存在，请换一个新名字并替换后文所有同名路径。

```sh
mkdir ../wms-practice
python scripts/team.py --root ../wms-practice init --config assets/wms-multi.yaml
python scripts/team.py --root ../wms-practice check
```

预期有 11 个岗位、0 个任务。这里使用多仓库的逻辑名称，不需要克隆前后端源码，也不连接远端服务。若创建目录或初始化失败，请先检查路径，不要继续在已有项目里练习。

## 2. 创建两项工作

```sh
python scripts/team.py --root ../wms-practice create API-17 --title 分批出库契约 --iteration S1 --requirement REQ-017@v2 --role architect --repo team --flow contract
python scripts/team.py --root ../wms-practice create DEV-17 --title 实现批次扣减 --iteration S1 --requirement REQ-017@v2 --role backend --repo backend --flow delivery --depends API-17
python scripts/team.py --root ../wms-practice board --member li
```

先看 `DEV-17` 行尾的 `等待 API-17`。两项任务引用同一个需求版本，属于不同的责任岗位，只有后端任务设置了前置条件。

**预期失败 1**　尝试在契约确认前开工。请单独执行下一条命令。

```sh
python scripts/team.py --root ../wms-practice record DEV-17 start --by li
```

工具应以非零状态退出并提示 `前置任务未完成`。如果任务意外开工，先核对 `--root` 和 `--depends`。测试设计可以提前进行，适合另建一项不依赖服务构建的工作。

## 3. 李四提交，孙工复核

```sh
python scripts/team.py --root ../wms-practice record API-17 start --by li
python scripts/team.py --root ../wms-practice record API-17 submit --by li --ref api-v2-r1 --evidence 模拟契约-r1
python scripts/team.py --root ../wms-practice board --member sun
```

孙工应看到 `技术审核`、`api-v2-r1` 和 `模拟契约-r1`。正式项目里应把模拟材料换成对应版本的契约文件或可追溯的评审地址。

```sh
python scripts/team.py --root ../wms-practice record API-17 review --by sun --ref api-v2-r1 --result pass --evidence 模拟技术复核-r1
python scripts/team.py --root ../wms-practice board --member zhang
```

下一步是张三的业务确认。技术审核通过时，后端任务仍在等待。

## 4. 张三退回，李四修订

```sh
python scripts/team.py --root ../wms-practice record API-17 accept --by zhang --ref api-v2-r1 --result return --evidence 缺少旧客户端兼容策略
python scripts/team.py --root ../wms-practice board --member li
```

此时 `API-17` 回到李四名下，并附有退回依据。李四需要补上旧客户端不带批次号时的行为和适用范围。

**预期失败 2**　尝试沿用退回的版本号。请单独执行下一条命令。

```sh
python scripts/team.py --root ../wms-practice record API-17 submit --by li --ref api-v2-r1 --evidence 模拟契约-r2
```

预期提示 `退回后必须以新版本重新提交`。只改材料名称不能让旧版本重新生效。退回后可以直接重新 `submit`，无需重复 `start`。

```sh
python scripts/team.py --root ../wms-practice record API-17 submit --by li --ref api-v2-r2 --evidence 模拟契约-r2
python scripts/team.py --root ../wms-practice board --member sun
```

应再次看到孙工的技术审核。旧版的通过记录保留在历史里，不能代替对新版的复核。

## 5. 复核新版，检查下游

```sh
python scripts/team.py --root ../wms-practice record API-17 review --by sun --ref api-v2-r2 --result pass --evidence 模拟技术复核-r2
python scripts/team.py --root ../wms-practice record API-17 accept --by zhang --ref api-v2-r2 --result pass --evidence 模拟验收-r2
python scripts/team.py --root ../wms-practice board --member li
python scripts/team.py --root ../wms-practice impact API-17
python scripts/team.py --root ../wms-practice check
```

验收练习时，核对以下四个结果。

- 李四的个人待办只剩 `DEV-17`。`API-17` 已完成，可在全局 `board` 中查看。
- 后端任务显示 `上游 API-17 / api-v2-r2 / 模拟契约-r2` 与 `最终记录 模拟验收-r2`。
- `impact API-17` 列出 `DEV-17`。换成 `impact REQ-017@v2`，两项工作会同时出现在直接关联中。
- `check` 显示 11 个岗位和 2 个任务。打开 `../wms-practice/.ai-team/tasks/API-17.yaml`，可查看两版交付、退回和重新确认的完整历史。

最后再试一次最初被拒绝的开工命令。

```sh
python scripts/team.py --root ../wms-practice record DEV-17 start --by li
```

现在应显示 `待交付`。这只表示后端可以开始工作，尚未提交代码、执行仓储业务测试或上线。保留练习目录可回看记录，再次练习请使用新的空目录。

## 换成同事的电脑时

上述命令演示了共享文件内的变化。真实协作还要通过团队已有的 Git 流程传递这些文件。

| 时机 | 交出工作的人 | 接手的人 |
| --- | --- | --- |
| 提交契约后 | 李四检查契约与任务差异，按权限提交评审 | 孙工同步正确分支，核对任务引用的实际契约 |
| 完成技术复核后 | 孙工将复核结论与版本关联，按流程共享 | 张三查个人待办，对照需求检查兼容场景 |
| 产品退回后 | 张三留下具体退回原因 | 李四同步后修订，提交新版本，重新请孙工复核 |
| 新版本验收后 | 张三保留验收记录 | 后端从待办读取已确认的版本，其他端另查实际依赖 |

如果协作项目使用既有工单系统，以工单为准，沿用上述版本与证据约定。命令行工具只处理本机文件，不会推送或代发通知。

想验证本地 Git 两个副本之间的交接，可在安装 Git 的环境运行 `python -m unittest discover -s tests -v`，检查 [test_git_clones_exchange_without_local_task_dir](../tests/test_team.py) 的执行结果。
