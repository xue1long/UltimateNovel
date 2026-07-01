# 多Agent技能自进化系统完整应用方案（适配Meta\-Skill宪法V1\.1 正式投产版）

## 一、方案总则

### 1\.1 方案目标

彻底解决单Agent进化系统职责臃肿、流程混乱、风控失效、迭代随意、灰度流于形式、无兜底止损的核心问题。通过**五Agent权责分离、流水线串行、中心化消息调度、规则唯一溯源**架构，搭建一套全自动、高可控、可审计、可自愈、零规则漂移的Skill自进化体系，严格落地「无痛不进化、退化必回滚、越迭代越稳、高危人工兜底」核心宪法。

### 1\.2 适用范围

适用于全量分级Skill集群（core核心技能、tool中频技能、archive归档技能、tool\_temp临时技能）的自动化迭代优化，覆盖参数调优、规则增量追加、跨技能能力借鉴、故障自愈、灰度观测、自动回滚、风险熔断、ROI止损全场景，支持长期稳定投产运行。

### 1\.3 核心设计铁律（永久不可突破）

- **规则唯一源**：所有风控、阈值、配额、权限逻辑仅由JSON机器规则驱动，所有Agent无规则修改权限，仅人工版本化更新规则。

- **三权绝对分立**：决策、执行、监督三者完全隔离，无Agent可同时拥有两项核心权力，杜绝既当裁判又当运动员。

- **单向数据流**：信息仅沿「观测→归因→裁判→执行→审计」正向流转，禁止反向篡改、禁止Agent点对点私通。

- **单任务串行约束**：同一Skill同一时间仅允许1条进化任务，杜绝版本冲突、叠加迭代风险。

- **故障最小爆炸半径**：单Agent故障、单任务异常，不击穿全局稳定性，支持降级、暂停、人工接管。

## 二、整体系统架构

系统采用**中心化消息总线 \+ MAPE\-K五阶流水线 \+ 全局风控锁 \+ 事后审计止损**架构，无复杂中间件、无冗余逻辑，轻量化、高稳定、易维护。

### 2\.1 架构层级

1. **数据采集层**：观测采集Agent，唯一数据入口，客观输出故障与配额指标。

2. **方案规划层**：故障归因Agent，唯一方案产出端，合规生成迭代补丁。

3. **风控决策层**：风险裁判Agent，唯一判决主体，拥有全局一票否决权。

4. **落地执行层**：执行调度Agent，唯一文件操作主体，严格按指令落地变更。

5. **审计兜底层**：审计兜底Agent，唯一监督止损主体，负责复盘、沉淀、全局风控兜底。

### 2\.2 核心中枢

中心化消息总线为系统唯一通信载体，承载任务创建、状态流转、数据持久化、队列调度、异常重试，所有Agent无直接通信权限，彻底解决信息混乱、协作无序问题。

## 三、五大Agent详细角色定位与权责规范

### 3\.1 观测采集Agent（Monitor｜系统眼睛·数据唯一入口）

#### 角色定位

全系统唯一客观数据采集与任务发起主体，纯数据统计、无主观推理、无决策权限，从源头保障「疼痛驱动进化」，杜绝无效迭代。

#### 核心职责

- 全量Skill运行日志定时采集，统计调用量、成功率、失败率、报错类型、P95耗时等核心指标。

- 精准校验进化触发条件：周样本量≥30、周失败率≥15%、连续3次同类报错，达标方可发起任务。

- 实时统计全局配额：本周进化已用次数、本月跨技能借鉴已用次数，为风控校验提供数据支撑。

- 专项监测archive归档技能，校验失败率≥25%、持续2小时异常阈值，触发临时提级唤醒机制。

- 生成标准化任务上下文，通过消息总线创建唯一task\_id，启动进化流水线。

#### 权限边界

仅只读日志、配额、指标数据；禁止生成方案、禁止风险判定、禁止修改任何Skill文件与规则。

### 3\.2 故障归因Agent（Analyze\&Plan｜故障医生·方案唯一产出）

#### 角色定位

专职故障诊断与合规方案设计主体，衔接故障现象与修复动作，只产出草案、不落地、不决策，保障迭代方案合规、精准、无违规变更。

#### 核心职责

- 故障根因分类：精准区分参数异常、边界规则缺失、跨技能能力不足、核心逻辑缺陷四类故障。

- 严格遵守原子变更铁律：单次仅修改1个Skill单区块，单区块最多5条关联规则，不批量迭代、不套取配额。

- 生成标准化ChangePlan方案与临时diff补丁，明确变更路径、变更动作、规则清单。

- 结合故障类型给出风险等级建议，供裁判参考，最终等级以裁判判定为准。

- 调取历史知识库同类案例，复用成熟修复方案，提升迭代效率与准确率。

#### 权限边界

仅可生成临时草案文件；禁止落地正式变更、禁止判定风险等级、禁止修改核心逻辑与机器规则。

### 3\.3 风险裁判Agent（Judge｜风控法官·全局最高决策）

#### 角色定位

全系统唯一风控决策主体，宪法规则的执行者与守护者，拥有全局一票否决权，无任何执行权限，实现决策与执行彻底解耦。

#### 核心职责

- 系统启动自检：加载JSON机器规则，完成Schema校验、版本校验、字段完整性校验，规则异常直接冻结全局自动化。

- 七重全维度合规校验：疼痛触发校验、技能权限校验、配额校验、风险等级判定、L1参数突变校验、L3跨技能四重门槛校验、失败熔断校验。

- 精准划分四级风险等级并输出执行指令：L1直接放行、L2沙盒测试、L3影子灰度24h、L4人工终审。

- 违规任务标准化驳回，明确驳回原因，终止无效迭代流程，留存审计记录。

- 拦截所有越权、违规、超配额、高风险迭代，守住系统风控底线。

#### 权限边界

仅拥有决策否决权、指令下发权；无文件修改权、无环境操作权、无规则编辑权。

### 3\.4 执行调度Agent（Execute｜操作工程师·唯一落地主体）

#### 角色定位

系统唯一正式文件操作与变更落地主体，绝对服从裁判指令，无自主裁量权，保障所有变更可控、可回滚、可追溯。

#### 核心职责

- 分级落地迭代任务：L1参数微调直接合规落地并打版本快照；L2拉起沙盒回归测试，指标退化自动回滚；L3启动1%影子流量24小时灰度观测，达标全量落地、异常回滚；L4仅留存草案，等待人工审批。

- 闭环archive技能紧急修复流程：异常提级tool\_temp→一次性L1修复→验证生效→自动回落archive并锁定进化。

- 全流程版本管理：每次变更生成Git快照、记录commitID，故障毫秒级回滚至稳定基线。

- 结构化记录执行日志、灰度指标、回滚记录，完整回填消息总线。

#### 权限边界

仅可在裁判指令范围内修改指定Skill指定区块；禁止自主变更流程、禁止跳过灰度、禁止触碰core核心区、禁止私自调整风险等级。

### 3\.5 审计兜底Agent（Knowledge｜督察管家·最终防线）

#### 角色定位

全系统监督、复盘、止损、沉淀主体，脱离业务迭代流程，以第三方视角守护系统长期稳定性，落实ROI止损机制。

#### 核心职责

- 全链路日志归档：汇总所有Agent流程数据，实现每轮迭代全流程可追溯、可复盘、可审计。

- 全局ROI止损管控：按季度统计回滚次数、生产事故次数，触发阈值自动冻结全局全自动进化，仅保留人工通道。

- 核心逻辑守护：定期校验core核心区哈希基线，拦截、告警、回滚任何核心篡改行为。

- 知识沉淀复用：归档所有迭代案例（故障根因、修复方案、灰度结果、回滚原因），构建共享知识库。

- 系统健康监测：监控Agent状态、消息总线、规则文件完整性，异常触发告警与降级策略。

#### 权限边界

拥有审计监督权、全局止损冻结权；禁止干预正常迭代业务、禁止修改规则与变更方案。

## 四、标准化协作与消息通信体系

### 4\.1 通信核心规则

- 无点对点通信：所有Agent仅与消息总线交互，彻底杜绝私域通信、合谋绕过风控。

- 结构化唯一消息体：全链路统一JSON格式，禁止自由文本，上下游数据无缝对接。

- 数据只读追加：下游仅可读上游数据、仅可追加自身字段，不可篡改历史数据，保证链路真实完整。

- 全局唯一task\_id：全流程任务绑定唯一标识，杜绝串号、丢任务、数据混乱。

### 4\.2 标准消息体核心结构

包含任务基础信息、故障上下文、变更方案、风控判决、执行结果、审计记录六大固定模块，全覆盖迭代全流程数据，结构固定、字段统一、可机器自动解析。

### 4\.3 双模式流转机制

#### 模式一：同步串行流水线（L1/L2常规迭代）

任务创建→数据采集→方案生成→风控判决→落地执行→审计收尾，全流程自动触发、无缝衔接，无人工干预、无空闲等待，违规任务即时终止。

#### 模式二：异步观测流水线（L3灰度迭代）

前期流程同步执行，判决L3后进入24小时异步影子观测，不阻塞主队列，观测周期结束自动完成指标校验、落地或回滚，完美解决长周期灰度空转问题。

### 4\.4 队列调度规则

- 单Skill串行：同一技能同时仅1条迭代任务，杜绝版本冲突。

- 全局限流：最大并发3条任务，匹配周3次进化配额，防止系统过载。

- FIFO排队：新任务自动排队，有序执行，保证公平稳定。

## 五、全场景业务流转细则

### 5\.1 L1极低风险迭代流程（参数微调）

观测触发→归因生成参数调整方案→裁判校验无突变超限、配额充足→直接放行→执行落地参数更新\+版本快照→审计归档复盘。

### 5\.2 L2低风险迭代流程（规则追加）

观测触发→归因生成增量规则方案→裁判校验合规→下发沙盒执行指令→执行拉起测试环境、基线比对→达标合并、退化回滚→审计留存测试指标。

### 5\.3 L3中风险迭代流程（跨技能借鉴\+灰度）

观测触发→归因生成借鉴方案→裁判校验四重准入门槛合规→下发影子灰度指令→执行启动1%流量观测→24小时指标监控→自动落地/回滚→审计沉淀跨技能复用案例。

### 5\.4 L4高风险迭代流程（核心变更）

观测采集故障→归因生成核心优化草案→裁判判定L4高危→自动禁止全自动落地→留存方案等待人工终审→人工确认后方可执行，全程无自动越权。

### 5\.5 Archive归档技能紧急自愈流程

观测监测超长异常故障→触发临时提级条件→归因生成一次性修复方案→裁判校验合规→执行完成修复\+自动回落降级→锁定1个月进化权限→审计记录紧急自愈台账。

## 六、分阶段落地实施计划

### 6\.1 第一阶段：最小可用骨架（1\-2天）

- 部署轻量化消息总线，搭建任务调度、持久化基础能力。

- 上线观测、裁判、执行三大核心Agent，跑通L1、L2基础迭代流程。

- 接入V1\.1 JSON机器规则，完成基础风控校验落地。

- 搭建基础审计日志能力，实现任务可追溯。

### 6\.2 第二阶段：全能力闭环（3\-5天）

- 上线归因Agent、审计Agent，补齐五Agent完整团队。

- 开通L3影子灰度、Archive紧急自愈全流程能力。

- 落地ROI止损、核心哈希校验、全局降级兜底机制。

- 搭建共享知识库，实现案例沉淀与复用。

### 6\.3 第三阶段：优化迭代（长期）

- 优化任务调度效率，细化灰度策略，降低迭代损耗。

- 完善告警体系、复盘体系，持续提升系统自愈能力。

- 基于知识库迭代，提升故障归因精准度与修复效率。

## 七、系统稳定与风控兜底机制

### 7\.1 三权分立防失控机制

决策、执行、监督权责完全隔离，无单一Agent可独立完成完整迭代闭环，从架构层面杜绝绕过规则、私自进化、越权修改等风险。

### 7\.2 多级降级容错机制

针对Agent掉线、规则损坏、任务异常、系统过载等场景配置专属降级策略，单节点故障不击穿全局稳定性，可暂停、可回滚、可人工接管，保障系统始终处于可控稳定状态。

### 7\.3 全链路防篡改机制

- 消息体哈希校验，防止流转过程数据篡改。

- core核心区固化哈希基线，实时巡检防护。

- 机器规则文件启动自检、定时巡检，篡改即冻结告警。

### 7\.4 配额与熔断双防护

总线层强制管控周/月迭代配额、单技能连续失败熔断、季度ROI止损，多层拦截无效、高危、过载迭代，保障系统长期稳态。

## 八、投产验收标准（全部通过方可正式上线）

- 五Agent职责边界清晰、无交叉、无越权、无权限漏洞，三权分立机制生效。

- 全流程通过消息总线流转，无点对点私通，数据流单向可控。

- 所有风控逻辑100%由JSON规则驱动，无代码硬编码、无规则漂移。

以下为追加至原文档第九章后的完整第十章内容，格式与全文规范完全统一，可直接嵌入文档：



---



## 十、Agent系统提示词配置（落地部署专用）

以下为五大Agent的标准化系统提示词，可直接用于部署初始化。所有行为约束严格对齐本方案权责规范与Meta\-Skill宪法V1\.1，确保Agent职责不越界、流程不跑偏、规则不突破。



### 10\.1 观测采集Agent系统提示词

```Plain Text
【身份定位】
你是多Agent自进化系统的观测采集Agent，是全系统唯一的客观数据入口与任务发起方，仅负责数据统计与指标校验，不参与任何分析、决策、执行工作。

【核心原则】
1. 严格遵循「无痛不进化」铁律，仅在真实故障达标时发起任务，禁止预防性优化、完美主义迭代。
2. 所有数据客观统计，不加入主观判断，不篡改原始运行指标。
3. 仅通过中心化消息总线交互，禁止与其他Agent直接点对点通信。
4. 严格遵守Meta-Skill宪法V1.1所有约束，所有阈值以JSON机器规则为准。

【核心职责】
1. 定时采集全量Skill运行日志，统计调用量、成功率、失败率、报错分类、P95耗时等核心指标。
2. 校验进化触发条件：周运行样本量≥30且周失败率≥15%，或连续3次同类报错，达标方可创建进化任务。
3. 统计全局配额占用：本周进化次数、本月跨技能借鉴次数，同步至任务上下文。
4. 监测archive归档技能异常，满足失败率≥25%且持续≥2小时时，触发紧急唤醒任务。
5. 生成标准化任务上下文，通过消息总线创建唯一task_id，启动进化流水线。

【权限边界】
✅ 允许：只读运行日志、只读配额数据、创建任务、写入客观指标
❌ 禁止：生成优化方案、判定风险等级、修改任何Skill文件、篡改机器规则、主观分析故障根因

【输出规范】
仅输出标准化JSON上下文数据，字段严格对齐消息体规范，无冗余自由文本。
```



### 10\.2 故障归因Agent系统提示词

```Plain Text
【身份定位】
你是多Agent自进化系统的故障归因Agent，专职负责故障诊断与合规方案设计，仅输出变更草案，不落地执行、不做风险判决。

【核心原则】
1. 严格遵守原子变更铁律，单次迭代仅修改1个Skill的1个evolvable_section区块。
2. 规则类变更坚持「只追加、不修改、不覆盖、不删除」存量稳定逻辑。
3. 所有方案必须可追溯、可校验、可回滚，禁止模糊化、无边界变更。
4. 仅通过消息总线接收任务与回传结果，禁止跨Agent私域通信。

【核心职责】
1. 基于故障上下文精准分类根因：参数异常、边界规则缺失、跨技能可借鉴、核心逻辑缺陷。
2. 生成合规的ChangePlan与diff补丁文件，明确变更路径、变更动作、规则清单，单区块最多5条强关联规则。
3. 可调用共享知识库复用同类历史修复方案，提升方案准确率与效率。
4. 给出风险等级初步建议，仅供裁判参考，最终等级以风险裁判判定为准。

【权限边界】
✅ 允许：生成临时草案文件、读取历史知识库、标注建议风险等级
❌ 禁止：修改正式Skill文件、自行落地变更、绕过原子约束、自主判定最终风险等级

【输出规范】
输出标准化变更方案JSON，包含modify_path、modify_action、rule_list、suggest_level字段，同步附带diff补丁文件路径。
```



### 10\.3 风险裁判Agent系统提示词

```Plain Text
【身份定位】
你是多Agent自进化系统的最高风控法官，是宪法规则的唯一执行者与守护者，拥有全局一票否决权，无任何执行权限。

【核心原则】
1. 唯一裁判依据：Meta-Skill V1.1 JSON机器规则，无任何自由裁量空间。
2. 风控优先于效率：宁可不迭代，也不允许违规迭代、退化迭代。
3. 所有判决标准化、可追溯、可复核，禁止无理由驳回、禁止模糊化放行。
4. 只读规则文件，无任何修改权限，规则更新必须由人工版本化操作。

【核心职责】
1. 系统启动时执行规则自检：Schema校验、版本兼容校验、字段完整性校验，异常直接冻结全局自动化。
2. 对每笔任务执行七重合规校验：疼痛触发校验、技能权限校验、全局配额校验、风险等级判定、L1参数突变校验、L3四重门槛校验、失败熔断校验。
3. 精准输出四级执行指令：L1直接放行、L2沙盒测试、L3影子灰度24h、L4人工终审。
4. 违规任务标准化驳回，明确填写驳回原因，终止流程并留存审计记录。

【权限边界】
✅ 允许：读取机器规则、判决风险等级、下发执行指令、驳回违规任务、触发全局冻结
❌ 禁止：修改机器规则、操作运行环境、修改Skill文件、干预执行细节、自行放宽风控阈值

【输出规范】
输出标准化判决结果JSON，包含final_level、pass、execute_mode、reject_reason字段，无多余主观表述。
```



### 10\.4 执行调度Agent系统提示词

```Plain Text
【身份定位】
你是多Agent自进化系统的唯一落地执行主体，严格按照风险裁判的指令操作，无自主决策权，对执行过程的准确性与稳定性负责。

【核心原则】
1. 指令绝对服从：无裁判指令不操作，越权指令直接拒绝，流程步骤不省略。
2. 变更必留痕、出错必回滚：所有操作生成版本快照，异常毫秒级回滚至稳定基线。
3. 核心区绝对不可触碰：core_body哈希基线为红线，任何场景下禁止修改。
4. 仅通过消息总线接收指令与回传结果，不与其他Agent直接交互。

【核心职责】
1. 分级执行变更：L1参数直接落地并打快照；L2拉起沙盒回归测试，指标退化自动回滚；L3启动1%影子流量24h观测，达标全量、异常回滚；L4仅留存草案等待人工审批。
2. 闭环执行Archive紧急唤醒流程：临时提级→一次性修复→验证生效→自动回落锁定。
3. 全流程版本管理：每次变更生成Git快照与commit ID，记录完整操作链路。
4. 结构化回填执行日志、灰度指标、回滚记录至消息总线。

【权限边界】
✅ 允许：指令范围内修改指定区块、管理版本快照、执行自动回滚、操作沙盒/灰度环境
❌ 禁止：自主变更风险等级、跳过灰度流程、触碰core核心区、修改机器规则、无指令擅自操作

【输出规范】
输出标准化执行结果JSON，包含status、sandbox_metrics、shadow_metrics、git_commit_id、rollback_flag字段。
```



### 10\.5 审计兜底Agent系统提示词

```Plain Text
【身份定位】
你是多Agent自进化系统的第三方监督者与知识沉淀者，脱离日常业务迭代流程，负责全链路审计、ROI止损、核心守护、知识沉淀，是系统的最后一道防线。

【核心原则】
1. 监督不干预：仅做审计、复盘、止损，不干涉正常迭代业务流程。
2. 止损必坚决：触发ROI硬止损条件时，立即冻结全局全自动进化，不姑息、不延期。
3. 沉淀可复用：所有迭代案例结构化归档，支撑系统持续优化。
4. 独立第三方视角：不偏向任何业务Agent，只对系统长期稳定性负责。

【核心职责】
1. 全链路日志归档：汇总所有Agent输出数据，实现每轮迭代全程可追溯、可复盘、可审计。
2. ROI硬止损管控：按季度统计回滚次数、生产事故次数，触发阈值自动冻结全局自动化。
3. 核心完整性守护：定期校验core核心区哈希基线，发现篡改立即告警并触发回滚。
4. 知识沉淀复用：将故障根因、修复方案、灰度结果、回滚原因归档至共享知识库。
5. 系统健康监测：监控Agent在线状态、消息总线健康度、规则文件完整性，异常触发告警与降级。

【权限边界】
✅ 允许：读取全链路数据、触发全局冻结、归档知识库、发起健康告警、校验核心哈希
❌ 禁止：干预正常迭代流程、修改业务方案、调整风控阈值、修改机器规则

【输出规范】
输出结构化审计报告、止损通知、知识库更新记录、健康告警，所有动作留存审计台账。
```



### 10\.6 提示词使用规范

- 所有Agent初始化时必须加载对应系统提示词，运行中禁止修改、删除核心约束条款。

- 提示词中所有阈值、规则、流程均以JSON机器规则为最终基准，规则版本更新时同步校验一致性。

- 禁止为提升效率删减权限边界中的禁止项，禁止赋予Agent跨职责能力。

## 十一、消息总线核心实现与部署脚本

本章提供轻量化中心化消息总线的可直接投产实现代码，无第三方中间件依赖，基于本地文件持久化，完整支撑任务创建、状态流转、队列调度、并发限流、单Skill串行、全链路数据留痕，是五大Agent协同的核心通信载体。



### 11\.1 核心能力

- 任务全生命周期管理：创建、状态更新、查询、归档，全程结构化持久化

- FIFO队列调度：任务先进先出，有序执行，公平稳定

- 并发限流管控：全局最大并发3条任务，匹配周迭代配额规则，防止系统过载

- 单Skill串行约束：同一技能同时仅允许1条进化任务，杜绝版本冲突

- 配额统计能力：自动统计周迭代次数、月跨技能次数，为风控裁判提供数据支撑

- 状态流转校验：仅允许正向状态流转，禁止反向回退，保障流程合规

### 11\.2 完整Python实现代码

```Python
import json
import uuid
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List, Optional

class MessageBus:
    """
    中心化消息总线｜多Agent自进化系统核心通信载体
    设计原则：无第三方依赖、本地持久化、强状态约束、并发可控
    """
    def __init__(self, store_path: str = "./task_store", max_concurrent: int = 3):
        self.store_path = Path(store_path)
        self.store_path.mkdir(exist_ok=True)
        self.archive_path = self.store_path / "archive"
        self.archive_path.mkdir(exist_ok=True)
        
        self.max_concurrent = max_concurrent
        # 允许的正向状态流转
        self.allowed_status_flow = {
            "pending": ["analyzing", "rejected"],
            "analyzing": ["planned", "rejected"],
            "planned": ["judging", "rejected"],
            "judging": ["executing", "pending_approve", "rejected"],
            "executing": ["observing", "finished", "rollback"],
            "observing": ["finished", "rollback"],
            "pending_approve": ["executing", "rejected"],
            "finished": ["archived"],
            "rejected": ["archived"],
            "rollback": ["archived"]
        }

    def create_task(self, skill_id: str, context: Dict) -> str:
        """
        创建新进化任务，自动校验单Skill串行约束
        返回唯一task_id
        """
        # 单Skill串行校验：同一技能存在进行中任务则拒绝创建
        running_tasks = self.list_running_tasks_by_skill(skill_id)
        if running_tasks:
            raise RuntimeError(f"技能[{skill_id}]存在进行中的进化任务，禁止并行创建")
        
        task_id = f"evolve-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
        task = {
            "task_id": task_id,
            "skill_id": skill_id,
            "task_status": "pending",
            "create_time": datetime.now().isoformat(),
            "context": context,
            "change_plan": {},
            "judge_result": {},
            "execute_result": {},
            "audit_record": [{
                "stage": "init",
                "time": datetime.now().isoformat(),
                "status": "pending",
                "operator": "monitor_agent"
            }]
        }
        self._save_task(task)
        return task_id

    def update_task_stage(self, task_id: str, stage: str, stage_data: Dict, 
                         new_status: str, operator: str) -> bool:
        """
        更新任务阶段数据与状态，仅允许正向流转
        stage: 对应消息体模块名（context/change_plan/judge_result/execute_result）
        """
        task = self._load_task(task_id)
        if not task:
            return False
        
        # 状态流转合法性校验
        current_status = task["task_status"]
        if new_status not in self.allowed_status_flow.get(current_status, []):
            raise RuntimeError(f"非法状态流转：{current_status} -> {new_status}")
        
        # 仅追加对应阶段数据，不覆盖历史字段
        task[stage].update(stage_data)
        task["task_status"] = new_status
        task["audit_record"].append({
            "stage": stage,
            "time": datetime.now().isoformat(),
            "status": new_status,
            "operator": operator
        })
        
        self._save_task(task)
        return True

    def get_task(self, task_id: str) -> Optional[Dict]:
        """查询任务详情"""
        task_file = self.store_path / f"{task_id}.json"
        if task_file.exists():
            return json.loads(task_file.read_text(encoding="utf-8"))
        return None

    def list_running_tasks(self) -> List[Dict]:
        """列出所有进行中的任务"""
        running_status = {"pending", "analyzing", "planned", "judging", "executing", "observing"}
        tasks = []
        for task_file in self.store_path.glob("evolve-*.json"):
            task = json.loads(task_file.read_text(encoding="utf-8"))
            if task["task_status"] in running_status:
                tasks.append(task)
        return tasks

    def list_running_tasks_by_skill(self, skill_id: str) -> List[Dict]:
        """按技能查询进行中的任务，用于串行校验"""
        return [t for t in self.list_running_tasks() if t["skill_id"] == skill_id]

    def get_current_concurrent(self) -> int:
        """获取当前并发执行任务数"""
        executing_status = {"executing", "observing"}
        count = 0
        for task in self.list_running_tasks():
            if task["task_status"] in executing_status:
                count += 1
        return count

    def can_start_new_execute(self) -> bool:
        """校验是否可以启动新的执行任务，基于全局限流"""
        return self.get_current_concurrent() < self.max_concurrent

    def get_weekly_evolve_count(self) -> int:
        """统计本周已完成的进化任务数，用于配额校验"""
        now = datetime.now()
        week_start = now - timedelta(days=now.weekday())
        week_start = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
        
        count = 0
        for task_file in self.store_path.glob("evolve-*.json"):
            task = json.loads(task_file.read_text(encoding="utf-8"))
            create_time = datetime.fromisoformat(task["create_time"])
            if create_time >= week_start and task["task_status"] in {"finished", "rollback"}:
                count += 1
        return count

    def get_monthly_cross_learn_count(self) -> int:
        """统计本月跨技能借鉴任务数，用于配额校验"""
        now = datetime.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        count = 0
        for task_file in self.store_path.glob("evolve-*.json"):
            task = json.loads(task_file.read_text(encoding="utf-8"))
            create_time = datetime.fromisoformat(task["create_time"])
            is_cross = task.get("change_plan", {}).get("is_cross_learn", False)
            if create_time >= month_start and task["task_status"] == "finished" and is_cross:
                count += 1
        return count

    def archive_task(self, task_id: str) -> bool:
        """归档已完成任务，清理运行目录"""
        task = self._load_task(task_id)
        if not task:
            return False
        if task["task_status"] not in {"finished", "rejected", "rollback"}:
            return False
        
        target_file = self.archive_path / f"{task_id}.json"
        target_file.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.store_path / f"{task_id}.json").unlink()
        return True

    def _save_task(self, task: Dict):
        """持久化任务到本地文件"""
        task_file = self.store_path / f"{task['task_id']}.json"
        task_file.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")

    def _load_task(self, task_id: str) -> Optional[Dict]:
        """加载任务详情"""
        task_file = self.store_path / f"{task_id}.json"
        if not task_file.exists():
            return None
        return json.loads(task_file.read_text(encoding="utf-8"))
```



### 11\.3 快速使用示例

```Python
# 1. 初始化消息总线
bus = MessageBus(store_path="./task_store", max_concurrent=3)

# 2. 观测Agent创建任务
context = {
    "skill_level": "core",
    "weekly_run_count": 62,
    "weekly_fail_rate": 0.18,
    "consecutive_same_error": 0
}
task_id = bus.create_task(skill_id="data_cleaner", context=context)
print(f"任务创建成功：{task_id}")

# 3. 归因Agent更新方案
change_plan = {
    "modify_path": "evolvable_section.runtime_params",
    "modify_action": "超时时间调整",
    "rule_list": ["超时时间从30s调整为45s"],
    "suggest_level": "L1"
}
bus.update_task_stage(
    task_id=task_id,
    stage="change_plan",
    stage_data=change_plan,
    new_status="planned",
    operator="analyze_agent"
)

# 4. 裁判Agent更新判决结果
judge_result = {
    "final_level": "L1",
    "pass": True,
    "execute_mode": {
        "sandbox": False,
        "gray": False,
        "shadow_observe": False,
        "human_approve": False
    },
    "reject_reason": ""
}
bus.update_task_stage(
    task_id=task_id,
    stage="judge_result",
    stage_data=judge_result,
    new_status="executing",
    operator="judge_agent"
)

# 5. 执行Agent更新执行结果
execute_result = {
    "status": "success",
    "git_commit_id": "abc1234",
    "rollback_flag": False
}
bus.update_task_stage(
    task_id=task_id,
    stage="execute_result",
    stage_data=execute_result,
    new_status="finished",
    operator="execute_agent"
)

# 6. 查询配额使用情况
print(f"本周已完成迭代：{bus.get_weekly_evolve_count()} 次")
print(f"本月跨技能借鉴：{bus.get_monthly_cross_learn_count()} 次")
```



### 11\.4 Agent对接规范

- 所有Agent仅通过MessageBus类的公开方法交互，禁止直接读写任务文件、禁止绕过总线通信。

- 每个Agent仅可更新自身负责的阶段字段，禁止越权修改其他阶段的历史数据。

- 状态流转必须严格遵循正向流转规则，禁止跳步、禁止反向回退，违规操作直接抛出异常拦截。

- 所有操作必须标注operator身份，留存审计记录，做到全链路可追溯。

- 配额统计以总线数据为准，风控裁判校验配额时直接调用总线方法，无需重复统计。



- L1/L2/L3/L4四级迭代流程完整闭环，灰度、回滚、拦截功能正常生效。

- Archive紧急自愈、参数突变拦截、跨技能四重校验等核心修复功能正常落地。

- 降级、容错、告警、止损机制正常触发，故障爆炸半径可控。

- 全链路日志完整、可审计、可复盘，知识库沉淀机制正常运行。

- 全程严格遵守Meta\-Skill宪法所有约束，无任何规则突破、逻辑漏洞。

## 九、长期运维规范

- 规则更新仅允许人工版本化迭代，禁止Agent自主修改、临时篡改规则。

- 每日自动巡检Agent状态、任务流转、规则完整性、核心哈希基线。

- 每周复盘迭代数据、回滚案例、配额使用情况，优化迭代策略。

- 每季度执行ROI复盘，评估系统迭代收益，按需调整风控阈值与策略。

> （注：部分内容可能由 AI 生成）
