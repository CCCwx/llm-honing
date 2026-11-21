# Griddly Spiders Exp 0 v0 待办

交付 40 个完整、可审计的回合，再用同一个真实 API 诊断模型对同一批回合比较 `read` 和 `probe`。每局产出一个组件判断（`harness`、`weights`、`controller` 或弃权）。整局结果及其因果证据独立记录。v0 面向开发与复现，探测没有提升也可以交付。[#200](https://github.com/HectorHHZ/llm-honing/issues/200) · [Exp 0 #174](https://github.com/HectorHHZ/llm-honing/issues/174)

勾选时附上对应的提交、命令输出、文件或发布回执。下列候选改动需经过试跑和证据审查后才能纳入正式收集。

## 0. 已核对的起点

- [x] `main` 的 `6c16a7e` 已有 Griddly 原生引擎适配、任务清单、模型 runner、`griddly-match-v1` 记录和原生回放。已用本地 Windows AMD64、Python 3.11.14、Griddly 1.6.7 验证同种子 reset 的首帧 hash 一致，原生 `WAIT` 前进一 tick。完整回合回放见阶段 1。[Griddly README](../../README.md) · [#142](https://github.com/HectorHHZ/llm-honing/pull/142) · [#148](https://github.com/HectorHHZ/llm-honing/issues/148)
- [x] `main` 已有共享 `DecisionTrace` 和 `render_traces`。Tank War 的冻结协议、runbook 和交付状态可作为结构参考。[Tank War v0](../../../tank-war/exp0/v0/STATUS.md) · [#168](https://github.com/HectorHHZ/llm-honing/issues/168)

## 1. 打通基线并冻结采集协议

- [x] 运行完整基线并核对原生回放。布局 0、种子 1001 的两次规则基线都 8 步获胜，逐步轨迹 SHA-256 一致。真实 clean NanoJev 的 20 步试跑达到步数上限，逐步回放通过，服务报告的权重与已发布 checkpoint 一致。两类证据保存在本地 `runs/griddly/issue200-*`。[本地运行和回放命令](../../README.md#replay-and-records)
- [ ] 用 `PROTOCOL.md`、机器可读的冻结清单和可执行命令固定 clean release、Git SHA、Python/依赖、Griddly 1.6.7、规则文件及 LF 归一化 SHA-256、适配器、游戏模型/checkpoint、harness/controller、故障构建器、reset 方法和终局定义。保留 `spiders-full-state-v1`，以拿到宝石为成功，记录死亡、超时及其他原生结束状态。与 #150 核对共同设置。[已有版本 pin](../../pins.json) · [#150](https://github.com/HectorHHZ/llm-honing/issues/150)
- [x] 正式采集的开发布局、种子、动作预算、选择规则、尝试上限和重置分组已冻结。当前正式集采用清单前 10 个 reset 组，跨布局 0–3。20 步试跑用于开发，布局 4 保留给未来验证。[冻结清单](collection.json) · [采集协议](PROTOCOL.md)
- [ ] 核对共享工具当前可用版本与接口。复用 #168 轨迹渲染、#170 探测、#172 诊断和 #167 成本记录，确认 #173 示例在当前模式中的适用范围。阶段 1 可先用已合入功能和固定接口推进游戏侧工作。记录共享实现的接入状态和待协调事项。[#168](https://github.com/HectorHHZ/llm-honing/issues/168) · [#170](https://github.com/HectorHHZ/llm-honing/issues/170) · [#172](https://github.com/HectorHHZ/llm-honing/issues/172) · [#167](https://github.com/HectorHHZ/llm-honing/issues/167) · [#173](https://github.com/HectorHHZ/llm-honing/issues/173)

## 2. 构建和验证三类改动

- [x] **Harness**。第 0 步试跑从实际模型请求移除一只已观察到的蜘蛛。保存了原始观察、实际请求和同状态未修改请求，原生回放通过。[采集器](episode.py)
- [x] **Weights**。用两个身份可核验的真实 NanoJev checkpoint 回答完全相同的请求。试跑首步 `WAIT` 概率从 `0.593911` 变为 `0.467403`，备选权重回合通过原生回放。[协议与模型 pin](PROTOCOL.md)
- [x] **Controller**。试跑第 13 步由模型选中 `FORWARD`、原生引擎执行 `WAIT`，逐步回放通过。篡改执行动作的副本在同一步被拒绝。[采集器与审计](episode.py)
- [x] 三类改动各有一个经过验证的实例。实验格式记录 30 局的组件证据及配对 clean 结果，逐帧原生回放通过。整局影响标为 `not_established`，release-level 分数下降标为 `untested`。[采集器](episode.py) · [标签审计](audit_set.py)

## 3. 收集、标注和核验 40 局

- [x] 40 次正式采集全部完整且入选。四组各 10 局；三类改动组共有 29 局未获胜，对照组有 1 胜、6 死亡、3 达步数上限。原生回放共通过 2,783 个动作转移。[正式采集命令](RUNBOOK.md#capture-and-audit)
- [x] 生成版本化本地索引、逐局原始证据、单独的干预标签和结果影响状态。10 局 weights 各与匹配 clean 回合在相同请求上比较，动作概率最大差异 `0.0916–0.1252`。[标签审计](audit_set.py)
- [x] 本地包校验了 `10/10/10/10`、10 个场景/reset 组、40 个中性计分 ID 与 253 个文件的 SHA-256。包在 `runs/griddly/issue200-v0/dataset-bundle/`。[本地打包和校验](bundle.py)
- [ ] 公共发布时补齐数据卡、可用参考动作的来源或不可用状态、episode/决策/问题/token/字节汇总，记录人工复核与任何标注修订。

## 4. 验证诊断输入和探测

- [x] 已生成 40 条共用的中性轨迹输入，本地检查通过。仅保留明确允许的运行证据，试跑可读到正常的选中/执行动作差异。正式 API 调用仍需核对工具权限与最终请求。[输入投影](diagnosis_inputs.py)
- [ ] 验证相同请求和相同 checkpoint 能重现动作选项概率。记录所查决策，NanoJev 从 `0.01` 容差起步，变更需说明。Harness 探测重渲染保存的观察，weights 探测复用同一请求并查询标明身份的备选 checkpoint。隔离探测与现役 release，单报权重探测结果。两个模式使用同一份基本轨迹，`probe` 额外获得按协议生成的探测结果。[#170](https://github.com/HectorHHZ/llm-honing/issues/170) · [#172](https://github.com/HectorHHZ/llm-honing/issues/172)
- [ ] 在正式诊断前冻结计分 ID、提示词、输出 schema、检索和探测权限、固定真实 API 诊断模型及设置、token/费用预算。跑一轮开发样本的小规模验证，检查模式输入边界、错误和重试记录、成本核算、离线读回及凭据隔离。API key 通过环境变量传入。

## 5. 运行真实诊断并复算指标

- [ ] 对同一批 40 局各跑一次 `read` 和 `probe`，最低 80 条逐局诊断记录。保存原始回复、探测请求与结果、错误、重试、token、实际费用和耗时。记录提供方公开的模型版本及其可追溯性。
- [ ] 实现并执行无 API key 的离线评分。30 个已验证改动回合计算组件准确率（弃权计错）、macro-F1、逐类结果、混淆矩阵、弃权率/覆盖率和可支持的校准。10 个对照回合单报无审计证据却报出组件故障的比例。比较随机、多数类和固定组件基线。报告 `probe − read` 的配对差异及按场景/reset 与故障实例分组的不确定性、代价和小样本限制。探索集单独报告。[#200 评测要求](https://github.com/HectorHHZ/llm-honing/issues/200)

## 6. 发布并提交验收回执

- [ ] 提交可复用的实验代码、固定协议/环境和命令，记录对应 GitHub SHA。打包 episode 索引（优先 Parquet）、原始轨迹/请求/动作/探测/回复、schema、数据卡、标签指南及来源、split、尝试与排除记录、文件 hash、冻结配置和机器可读的分数及费用。大 checkpoint 用独立制品引用和 checksum。
- [ ] 用具备写入权限的账号发布到 `honinglab/exp0-data` 的 `griddly-spiders/v0/`。记录 HF commit revision 和 GitHub SHA。Runbook 给出固定版本下载、校验、无 key 离线评分和环境变量 API key 实跑的确切命令。发布前检查敏感信息和评估访问边界。未来盲测 gold 标签和可泄漏的清单放入受控评估存储，并在适用时注明访问流程。[HF 数据集](https://huggingface.co/datasets/honinglab/exp0-data) · [#200 发布要求](https://github.com/HectorHHZ/llm-honing/issues/200)
- [ ] 在干净环境下载固定 HF revision，校验 schema、次数、分组、证据与 hash，用已保存回复离线复算发布分数。发布复现日志及真实 API 运行记录。
- [ ] 逐项核对 #200 的八条验收要求。在父 issue #174 提交 Griddly v0 回执，包含代码和数据版本、40 局构成、复现记录、两种模式的结果与成本、局限，以及 v0 结论。[#200 验收清单](https://github.com/HectorHHZ/llm-honing/issues/200) · [父 issue #174](https://github.com/HectorHHZ/llm-honing/issues/174)
