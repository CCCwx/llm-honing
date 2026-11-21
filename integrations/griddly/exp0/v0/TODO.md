# Griddly Spiders Exp 0 v0 待办

交付 40 个完整、可审计的回合，再用同一个真实 API 诊断模型对同一批回合比较 `read` 和 `probe`。每局产出一个组件判断（`harness`、`weights`、`controller` 或弃权）。整局结果及其因果证据独立记录。v0 面向开发与复现，探测没有提升也可以交付。[#200](https://github.com/HectorHHZ/llm-honing/issues/200) · [Exp 0 #174](https://github.com/HectorHHZ/llm-honing/issues/174)

勾选时附上对应的提交、命令输出、文件或发布回执。下列候选改动需经过试跑和证据审查后才能纳入正式收集。

## 0. 已核对的起点

- [x] `main` 的 `6c16a7e` 已有 Griddly 原生引擎适配、任务清单、模型 runner、`griddly-match-v1` 记录和原生回放。已用本地 Windows AMD64、Python 3.11.14、Griddly 1.6.7 验证同种子 reset 的首帧 hash 一致，原生 `WAIT` 前进一 tick。完整回合回放见阶段 1。[Griddly README](../../README.md) · [#142](https://github.com/HectorHHZ/llm-honing/pull/142) · [#148](https://github.com/HectorHHZ/llm-honing/issues/148)
- [x] `main` 已有共享 `DecisionTrace` 和 `render_traces`。Tank War 的冻结协议、runbook 和交付状态可作为结构参考。[Tank War v0](../../../tank-war/exp0/v0/STATUS.md) · [#168](https://github.com/HectorHHZ/llm-honing/issues/168)

## 1. 打通基线并冻结采集协议

- [x] 运行完整基线并核对原生回放。布局 0、种子 1001 的两次规则基线都 8 步获胜，逐步轨迹 SHA-256 一致。真实 clean NanoJev 的 20 步试跑达到步数上限，逐步回放通过，服务报告的权重与已发布 checkpoint 一致。两类证据保存在本地 `runs/griddly/issue200-*`。[本地运行和回放命令](../../README.md#replay-and-records)
- [x] 游戏侧协议、环境、权重 pin、采集和验证命令已经写入本地实验分支。保留 `spiders-full-state-v1` 并与 #150 的布局划分和原生回放条件一致。公共 GitHub SHA 和备选 checkpoint 发布位置随发布回执记录。[协议](PROTOCOL.md) · [命令](RUNBOOK.md) · [#150](https://github.com/HectorHHZ/llm-honing/issues/150)
- [x] 正式采集的开发布局、种子、动作预算、选择规则、尝试上限和重置分组已冻结。当前正式集采用清单前 10 个 reset 组，跨布局 0–3。20 步试跑用于开发，布局 4 保留给未来验证。[冻结清单](collection.json) · [采集协议](PROTOCOL.md)
- [x] 已复用 #168 轨迹渲染和 #170 探测校验。按任务分配人确认的本轮口径，用 Codex CLI 运行与 #172 对齐的逐局诊断 schema，记录 CLI 提供的用量。订阅方式未提供的美元费用记为未知。#173 的 few-shot 示例属于后续模式。[#168](https://github.com/HectorHHZ/llm-honing/issues/168) · [#170](https://github.com/HectorHHZ/llm-honing/issues/170) · [#172](https://github.com/HectorHHZ/llm-honing/issues/172) · [#173](https://github.com/HectorHHZ/llm-honing/issues/173)

## 2. 构建和验证三类改动

- [x] **Harness**。第 0 步试跑从实际模型请求移除一只已观察到的蜘蛛。保存了原始观察、实际请求和同状态未修改请求，原生回放通过。[采集器](episode.py)
- [x] **Weights**。用两个身份可核验的真实 NanoJev checkpoint 回答完全相同的请求。试跑首步 `WAIT` 概率从 `0.593911` 变为 `0.467403`，备选权重回合通过原生回放。[协议与模型 pin](PROTOCOL.md)
- [x] **Controller**。试跑第 13 步由模型选中 `FORWARD`、原生引擎执行 `WAIT`，逐步回放通过。篡改执行动作的副本在同一步被拒绝。[采集器与审计](episode.py)
- [x] 三类改动各有一个经过验证的实例。实验格式记录 30 局的组件证据及配对 clean 结果，逐帧原生回放通过。整局影响标为 `not_established`，release-level 分数下降标为 `untested`。[采集器](episode.py) · [标签审计](audit_set.py)

## 3. 收集、标注和核验 40 局

- [x] 40 次正式采集全部完整且入选。四组各 10 局；三类改动组共有 29 局未获胜，对照组有 1 胜、6 死亡、3 达步数上限。原生回放共通过 2,783 个动作转移。[正式采集命令](RUNBOOK.md#capture-and-audit)
- [x] 生成版本化本地索引、逐局原始证据、单独的干预标签和结果影响状态。10 局 weights 各与匹配 clean 回合在相同请求上比较，动作概率最大差异 `0.0916–0.1252`。[标签审计](audit_set.py)
- [x] 本地包校验了 `10/10/10/10`、10 个场景/reset 组、40 个中性计分 ID 与 253 个文件的 SHA-256。包在 `runs/griddly/issue200-v0/dataset-bundle/`。[本地打包和校验](bundle.py)
- [x] 记录本地数据卡、参考动作不可用状态，以及 episode、决策、问题、token 和字节汇总。发布前保留实际发生的人工复核和标注修订记录。[数据卡](DATASET.md)

## 4. 验证诊断输入和探测

- [x] 已生成 40 条共用的中性轨迹输入，本地检查通过。仅保留明确允许的运行证据，试跑可读到正常的选中/执行动作差异。正式 API 调用仍需核对工具权限与最终请求。[输入投影](diagnosis_inputs.py)
- [x] 两个已验证 checkpoint 各完成 40 局的原请求和重渲染采集。按 #170 的 `0.01` 容差检查 160 个相同请求/权重的决策，最大概率偏差为 0。40 条额外探测输入与 `read` 的中性 ID 完全一致，答案字段、内部状态和 checkpoint hash 均不在诊断输入中。[探测实现](probes.py) · [#170](https://github.com/HectorHHZ/llm-honing/issues/170)
- [x] 已确认宿主终端已有 ChatGPT 登录态，并固定 `gpt-6.2-sol`、CLI 版本、计分 ID、提示词和 schema。开发样本的独立会话返回合法结构化诊断及真实用量记录。本地模拟检查验证了模式输入隔离、拒绝工具事件与续跑。[Codex 诊断入口](diagnose_codex.py)

## 5. 运行真实诊断并复算指标

- [x] 用 `gpt-6.2-sol` 对同一批 40 局各跑一次 `read` 和 `probe`。80 条独立会话诊断全部首次成功，并保存了真实回答、尝试记录、token 用量和耗时。每次美元费用记为未知。[结果](RESULTS.md)
- [x] 用保存的真实回复离线评分，并在 Python 3.11 和 3.13 完成一致性复算。验证组 `read` 答对 20/30，`probe` 答对 30/30；无注入对照误报从 0/10 变为 10/10。包含完整指标的包在本地 `runs/griddly/issue200-v0/evaluated-bundle/`。[结果](RESULTS.md) · [评分器](score.py)

## 6. 发布并提交验收回执

- [x] 发布前本地复核覆盖 40 局、2,783 次原生动作转移、160 个探测身份检查和 80 次 Codex 调用。完善版本化标签、切分清单、独立权重探测汇总、备用制品 SHA-256、下载校验命令和回执草稿。候选包包含可在干净 Python 环境中运行的离线校验器。[标签指南](LABELS.md) · [运行说明](RUNBOOK.md) · [回执草稿](RELEASE_RECEIPT.md)
- [ ] 将本地实验代码发布到 GitHub 并记录可引用的 SHA。备选 checkpoint 六个文件的 SHA-256 已核实，发布时须填入可下载的独立制品地址及不可变版本。
- [ ] 用具备写入权限的账号发布到 `honinglab/exp0-data` 的 `griddly-spiders/v0/`，记录 HF commit revision 和 GitHub SHA。当前运行环境未发现 Hugging Face 登录凭据。发布前检查敏感信息和评估访问边界。未来盲测 gold 标签和可泄漏的清单放入受控评估存储。[HF 数据集](https://huggingface.co/datasets/honinglab/exp0-data) · [#200 发布要求](https://github.com/HectorHHZ/llm-honing/issues/200)
- [ ] 在干净环境下载固定 HF revision，校验 schema、次数、分组、证据与 hash，用已保存回复离线复算发布分数。发布复现日志及 Codex 运行记录。
- [ ] 逐项核对 #200 的八条验收要求。在父 issue #174 提交 Griddly v0 回执，包含代码和数据版本、40 局构成、复现记录、两种模式的结果与成本、局限，以及 v0 结论。[#200 验收清单](https://github.com/HectorHHZ/llm-honing/issues/200) · [父 issue #174](https://github.com/HectorHHZ/llm-honing/issues/174)

本轮按分配人确认的口径使用 Codex。GitHub 的 #200 正文仍写真实 API 和环境变量 API key 的复跑要求。发布回执保留实际运行方式、可核对的 token 用量及美元成本不可用的说明。
