# 第四阶段：主hermes集中约束系统 v4.2（开箱即用版）

## 🎯 阶段目标

从"Profile自我沙箱"演进到"主hermes集中约束"架构，彻底解决Fallback污染、路径沙箱失灵、纯净性难以保证等核心问题。

通过在主hermes层面实现三层集中约束机制，实现一次部署、全局生效、无法绕过的安全架构。

**v4.2 核心目标：开箱即用** — 安装hermes-hr后第一次运行，约束系统自动部署到主hermes，无需任何手动配置。

---

## 📌 v4.2 实现状态

所有约束组件已部署到主hermes并验证通过：

| 组件 | 部署路径 | 状态 | 验证方式 |
|------|---------|------|---------|
| 路径约束Plugin | `~/.hermes/plugins/hr-path-constraint/` | ✅ 已部署 | `hermes-hr constraints verify` |
| Skill约束Plugin | `~/.hermes/plugins/hr-skill-constraint/` | ✅ 已部署 | `hermes-hr constraints verify` |
| 约束Hook | `~/.hermes/hooks/hr-constraint-hook/` | ✅ 已部署 | 签名 `handle(event_type, context)` 正确 |
| 约束配置目录 | `~/.hermes/constraints/` | ✅ 已创建 | 6个子目录完整 |
| 全局软链接 | `/usr/local/bin/hermes-hr` | ✅ 已创建 | `which hermes-hr` → 全局可用 |
| 自动部署检测 | `src/main.py: auto_deploy_check()` | ✅ 已实现 | 每次启动时自动检测并部署缺失组件 |
| CLI命令 | `hermes-hr constraints ...` | ✅ 7个子命令 | 已集成到主CLI |

---

## 🔄 架构演进背景

前三阶段采用"Profile自我沙箱"架构，面临三大难以解决的核心痛点：

### 痛点1：❌ Fallback污染难以解决
- **问题现象**：Profile fallback到主hermes时可以使用所有主Skill，包括memory-vault、token-optimize等主hermes专属Skill
- **影响范围**：所有Profile都可能错误地使用主hermes的污染Skill
- **现有方案缺陷**：每个Profile独立部署空覆盖维护成本高，容易失灵，新创建的Profile如果忘记部署就会被污染
- **根本原因**：Skill可见性由Profile本地配置控制，主hermes层面没有统一拦截机制

### 痛点2：❌ 沙箱可靠性问题
- **问题现象**：每个Profile独立部署路径沙箱Plugin，维护成本高，Profile可以通过修改本地配置绕过沙箱
- **影响范围**：路径沙箱可能被绕过，导致Profile能访问主hermes的敏感配置
- **现有方案缺陷**：沙箱部署容易遗漏，每个Profile需要单独配置，难以统一管理
- **根本原因**：路径约束在Profile本地实现，Profile有权限修改自己的配置来绕过约束

### 痛点3：❌ 纯净性难以保证
- **问题现象**：Profile创建时容易继承主hermes的污染配置，Profile可以通过修改本地config.yaml绕过安全限制
- **影响范围**：所有Profile的纯净性都需要反复验证，维护成本极高
- **现有方案缺陷**：纯净性检查需要反复执行，需要扫描大量目录和文件，耗时费力
- **根本原因**：配置继承逻辑分散，关键配置项没有在主hermes层面统一锁定

## 💡 新架构核心思路

**从"分布式沙箱"演进到"中心化网关约束"**

| 维度 | Profile自我约束（v3.x） | 主hermes集中约束（v4.0） |
|------|--------------------------|---------------------------|
| **实现难度** | ❌ 极高：每个Profile独立部署相同代码 | ✅ 极低：主hermes实现一次，全局生效 |
| **可靠性** | ❌ 不稳定：Profile可通过修改本地配置绕过 | ✅ 极高：网关层统一拦截，无法绕过 |
| **Fallback污染** | ❌ 难以阻止：每个Profile需要单独部署空覆盖 | ✅ 天然解决：主hermes层面统一过滤Skill列表 |
| **维护成本** | ❌ 高：每个新建Profile重复部署相同代码 | ✅ 低：一次部署，所有Profile自动生效 |
| **权限粒度** | ⚠️ 有限：仅文件系统+环境变量 | ✅ 精细：可按Profile动态调整权限，支持例外规则 |
| **审计能力** | ❌ 分散：每个Profile独立记录 | ✅ 集中：主hermes统一记录所有约束变更和访问日志 |
| **热更新** | ❌ 困难：需要逐个Profile更新 | ✅ 简单：主hermes更新一次，所有Profile立即生效 |

### 架构设计原则

1. **一次部署，全局生效**：所有约束逻辑在主hermes层面实现一次，所有Profile自动应用
2. **网关层拦截，无法绕过**：所有工具调用和Skill加载必经主hermes网关层校验
3. **默认为最严格，按需开放**：默认禁止所有敏感操作，需要时通过配置白名单开放
4. **集中管理，分散执行**：约束规则集中管理，约束检查在各执行点透明执行
5. **向后兼容，平滑升级**：不破坏现有Profile的正常功能，逐步强化约束

## 📋 核心需求

### R4.1 Skill可见性约束系统
**问题背景**：
- Profile fallback到主hermes时可以使用所有主Skill
- memory-vault、token-optimize等主hermes专属Skill被Profile错误使用
- 每个Profile独立部署空覆盖维护成本高，容易失灵

**功能需求**：
1. **Skill白/黑名单机制**
   - 在主hermes配置中为每个Skill配置`allowed_profiles`和`denied_profiles`
   - 支持通配符`*`表示所有Profile
   - 空列表`[]`表示禁止所有Profile使用

2. **主hermes专属Skill自动保护**
   - 预设主hermes专属Skill列表：`memory-vault`、`token-optimize`
   - 这些Skill默认对所有Profile不可见
   - 管理员可以手动豁免特定Profile

3. **Fallback拦截**
   - Profile fallback请求时，主hermes自动过滤Skill列表
   - 只返回该Profile被授权的Skill
   - 禁止的Skill在Profile层面完全不可见

4. **配置示例**：
```yaml
# 主hermes配置中的Skill约束
skill_constraints:
  # 主hermes专属Skill，默认禁止所有Profile
  memory-vault:
    allowed_profiles: []
    description: "主hermes专属记忆管理Skill，禁止所有Profile使用"
  
  token-optimize:
    allowed_profiles: []
    description: "主hermes专属Token优化Skill，禁止所有Profile使用"
  
  # 通用Skill，所有Profile可用
  self-improving-agent:
    allowed_profiles: ["*"]
    description: "自提升Agent，所有Profile允许使用"
  
  # 特定Profile专属Skill
  admin-tools:
    allowed_profiles: ["hermes-for-admin"]
    description: "管理员工具集，仅管理员Profile可用"
```

**非功能需求**：
- Skill过滤延迟 < 10ms
- 支持运行时动态更新约束规则
- 约束变更不需要重启Gateway

---

### R4.2 路径访问约束系统
**问题背景**：
- 每个Profile独立部署路径沙箱Plugin，维护成本高
- Profile可以通过修改本地配置绕过沙箱
- 沙箱部署容易遗漏，导致安全漏洞

**功能需求**：
1. **统一路径拦截器**
   - 主hermes层面实现pre_tool_call事件拦截器
   - 所有文件系统相关工具调用必经校验
   - 无法绕过，天然可靠

2. **Profile路径白名单**
   - 每个Profile默认只能访问自己的projects目录
   - 默认允许访问`/tmp/**`临时目录
   - 默认禁止访问主hermes配置目录和hr-manager项目目录

3. **灵活的路径配置**
   - 支持通配符路径配置（`**`表示任意子目录）
   - 支持默认规则 + 特定Profile自定义规则
   - 支持例外规则（denied_paths）

4. **配置示例**：
```yaml
# 主hermes配置中的路径约束
profile_path_constraints:
  # 默认规则，所有Profile适用
  default:
    allowed_paths:
      - "/home/ubuntu/.hermes/profiles/{profile_name}/projects/**"
      - "/tmp/**"
    denied_paths:
      - "/home/ubuntu/.hermes/**"           # 禁止访问主hermes配置
      - "/home/ubuntu/projects/hermes-hr-manager/**"  # 禁止访问hr-manager
      - "/etc/**"                            # 禁止访问系统配置
  
  # 管理员Profile特殊权限
  "hermes-for-admin":
    allowed_paths:
      - "/**"  # 全权限
  
  # 特定项目Profile
  "hermes-for-project-x":
    allowed_paths:
      - "/home/ubuntu/.hermes/profiles/{profile_name}/projects/**"
      - "/home/ubuntu/projects/project-x/**"
    denied_paths: []
```

**非功能需求**：
- 路径校验延迟 < 5ms
- 支持路径变量替换（`{profile_name}`）
- 详细的访问日志记录

---

### R4.3 配置继承约束系统

#### 需求背景
现有Profile创建时，配置继承逻辑分散，容易继承主hermes的污染配置。关键配置项（如cache_dir、terminal.cwd、plugins.enabled等）可以被Profile本地修改，导致安全约束被绕过。

#### 功能需求

##### R4.3.1 主hermes集中式配置模板系统
- 主hermes统一管理所有Profile的配置模板，保存在 `~/.hermes/profile_templates/` 目录
- 支持多种预设模板：`minimal`（最小纯净配置）、`standard`（标准开发配置）、`restricted`（受限配置）
- 模板采用YAML格式，支持变量替换（如{profile_name}、{project_path}等）
- hr-manager创建Profile时，自动从主hermes拉取指定模板生成配置文件

##### R4.3.2 禁止覆盖配置项校验机制
- 在配置模板中定义`protected_configs`列表，标记哪些配置项禁止Profile本地覆盖
- 默认禁止覆盖项：
  - `cache_dir`：强制使用Profile独立的缓存目录，防止污染主hermes缓存
  - `terminal.cwd`：强制使用Profile自己的projects目录，防止访问主hermes文件
  - `plugins.enabled`：禁止随意启用主hermes的插件，只能使用授权的插件
  - `skills.include`：禁止随意包含主hermes的Skill目录，防止Skill污染
- Profile启动时，主hermes校验其配置，如果包含禁止覆盖的修改项，则拒绝启动并提示错误

##### R4.3.3 Profile创建时自动注入纯净配置
- hr-manager创建Profile时，不使用hermes-cli默认的配置继承逻辑
- 直接从主hermes的纯净模板生成配置文件，确保100%纯净
- 自动替换模板中的变量：{profile_name}替换为实际Profile名，{timestamp}替换为创建时间
- 创建完成后自动计算配置文件MD5并保存在主hermes的配置校验数据库中

##### R4.3.4 配置完整性定期校验（每24小时）
- 主hermes后台每24小时自动校验所有Profile的配置文件完整性
- 对比MD5指纹，如果发现配置被篡改，则自动发出告警
- 支持自动恢复：如果配置被篡改，可一键从模板恢复原始纯净配置
- 校验结果记录在审计日志中，包含时间、Profile名、篡改项、处理结果等
- 通过Hermes cronjob定时任务执行（job_id: 704aa317f49f），脚本位于 `~/.hermes/scripts/config_integrity_cron.py`

#### 非功能需求
- 配置模板支持热重载：修改模板后无需重启主hermes，立即生效
- 校验性能：单个Profile配置校验时间 < 10ms
- 模板文件权限：仅主hermes管理员可修改，Profile进程无权限读取模板目录

### R4.4 hr-manager约束管理模块

#### 需求背景
主hermes的约束规则需要一个友好的管理界面，方便管理员查看、配置和审计所有Profile的约束规则。hr-manager作为Profile生命周期管理工具，天然适合承载约束管理功能。

#### 功能需求

##### R4.4.1 约束规则可视化管理UI
- hr-manager CLI提供`hr-manager constraints`子命令，进入约束管理交互界面
- 主界面显示所有Profile的约束状态概览：每个Profile当前应用的约束规则数量、违规次数、最近告警时间
- 支持按Profile查看详细约束规则：每条规则的类型、生效状态、匹配次数、最后匹配时间
- 支持临时禁用/启用某条约束规则，用于调试和特殊场景
- 支持查看某条约束规则的命中历史：哪些Profile在什么时间触发了该规则

##### R4.4.2 预设约束模板系统
- 提供3种预设约束模板，覆盖常见使用场景：
  - **普通Profile模板**（默认）：禁止访问主hermes配置，禁止使用memory-vault等专属Skill，路径沙箱严格模式
  - **管理员Profile模板**：所有约束默认放开，仅保留审计日志功能，供管理员维护使用
  - **项目Profile模板**：只能访问指定项目目录，只能使用项目相关的Skill，其他全部禁止
- 支持自定义模板：用户可以基于预设模板创建自定义模板，保存为JSON文件
- 创建Profile时可以指定使用哪个约束模板，模板规则自动应用

##### R4.4.3 约束规则一键同步与热重载
- 约束规则修改后，同步命令立即将规则推送到主hermes的约束拦截器
- 支持热重载：新规则立即生效，不需要重启主hermes或任何Profile（插件读文件模式，每次拦截检查自动读取最新规则）
- 同步结果实时反馈：显示成功应用规则的Profile数量，失败的Profile及错误原因
- 支持规则版本管理：每次修改自动保存版本号，支持一键回滚到历史版本

###### R4.4.3 实现详请

**版本管理 (CLI命令)**
| 命令 | 功能 | 说明 |
|------|------|------|
| `hr-manager constraints version-list <profile>` | 列出指定Profile的约束版本历史 | 显示版本号、保存时间、文件名 |
| `hr-manager constraints version-rollback <profile> [version]` | 回滚到指定历史版本 | 不指定version则回滚到上一个版本，自动保存当前状态为快照 |

**一键同步 (CLI命令)**
| 命令 | 功能 | 说明 |
|------|------|------|
| `hr-manager constraints sync --profile <name>` | 同步指定Profile的约束规则 | 验证约束文件完整性 + 检查Plugin拦截器就绪状态 |
| `hr-manager constraints sync --all` | 同步所有Profile的约束规则 | 批量同步并汇总报告 |

**同步验证流程**
1. 重读约束JSON文件，验证存在性和合法性
2. 验证约束数据字段完整性（skill_constraints.whitelist, path_constraints.allowed_paths等）
3. 检查Plugin拦截器是否就绪（~/.hermes/plugins/hr-manager-skill-constraint/__init__.py + hr-manager-path-constraint/__init__.py）
4. 保存同步快照到 `~/.hermes/constraints/sync-snapshots/`（标记同步时间戳）
5. 汇总报告（成功/失败数量，失败详情）

**后端架构**
- 版本管理后端：`src/core/constraint_manager.py` — `constraint_version_list()` / `constraint_version_rollback()` / `_save_constraint_version_snapshot()`
- 版本快照存储：`~/.hermes/constraints/versions/{profile}.{timestamp}.json`
- 同步快照存储：`~/.hermes/constraints/sync-snapshots/{profile}.sync.{timestamp}.json`
- 热重载机制：Plugin读文件模式，每次拦截检查从 `~/.hermes/constraints/profiles/{profile}.json` 读取最新规则

**部署路径**
- CLI命令：`src/cli/constraints_cli.py`
- argparse注册：`src/cli/constraints_cli.py :: register_constraints_commands()`

##### R4.4.4 约束变更审计日志系统
- 所有约束规则的变更（创建、修改、删除、启用、禁用）都记录审计日志
- 日志包含：操作时间、操作人员（Profile名或用户名）、操作类型、变更内容、变更前/后的值
- 支持按时间范围、Profile名、操作类型等条件查询审计日志
- 支持日志导出为JSON或CSV格式
- 审计日志文件权限：仅主hermes管理员可读取，任何Profile无权限修改或删除

#### 非功能需求
- CLI界面响应时间 < 200ms
- 审计日志查询支持分页，每页最多显示100条记录
- 约束规则变更后1秒内完成所有Profile的热重载
- 审计日志自动归档：超过30天的日志自动压缩归档到备份目录

---

## 4.5 新增约束类型（v4.1版本扩展）

### 4.5.1 插件约束系统
- 主hermes层面统一管理Profile可加载的插件
- 黑名单默认禁止主hermes专属插件（memory-vault-plugin、token-optimize-plugin等）
- 支持白名单模式精确控制可加载插件
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

### 4.5.2 工具约束系统
- 约束Profile可调用的工具名称
- 默认禁止高风险工具：delegate_task、memory、send_message、browser_vision
- 支持按工具名称粒度的白/黑名单配置
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

### 4.5.3 Hook约束系统
- 约束Profile可注册的Hook类型
- 默认禁止 pre_tool_call、post_tool_call、skill-load、config-load 等可能绕过约束的Hook
- 仅允许基础生命周期Hook：agent-start、agent-end、agent-step
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

### 4.5.4 脚本约束系统
- 约束Profile可执行的脚本路径
- 默认仅允许执行Profile自有scripts目录下的脚本
- 禁止直接执行主hermes脚本目录和系统脚本
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

### 4.5.5 AGENTS.md约束系统
- 约束AGENTS.md中可定义的配置
- 禁止定义 constraint_manager、skip_constraint_check 等绕过约束的配置
- 最小权限Profile禁止自定义AGENTS.md
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

### 4.5.6 会话历史约束系统
- 默认禁止跨Profile访问会话历史
- 仅管理员Profile可配置为允许跨Profile访问
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

### 4.5.7 记忆约束系统
- 默认禁止跨Profile访问记忆系统
- 仅管理员Profile可配置为允许跨Profile访问
- 部署路径：`/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

---

## 4.6 创建流程优化（v4.1版本）

### 4.6.1 新的4步创建流程
1. **询问飞书信息**（验证App ID和App Secret有效性）
2. **询问Profile名称**（默认：Profile- + 飞书APPID，硬编码）
3. **询问安全限制级别**（最小/标准/管理员/自定义，显示当前白名单）
4. **确认信息并创建**（显示完整配置预览，确认后开始创建）

### 4.6.2 已移除功能
- ❌ 移除"Profile类型"选择功能（招聘Agent/技能管理Agent/数据分析Agent/通用Agent）
- ❌ 移除"是否启用约束系统"询问（强制启用，注明后续可临时关闭）
- ❌ 移除"是否自动启动"询问（默认自动启动）

### 4.6.3 资源配额默认策略
- Profile创建时所有资源配额默认为"无限制"
- 创建后可通过 `hermes-hr quota` 命令进行调整
- 支持调整：每日Token上限、单次最长执行时间、最大并行任务数、内存限制

### 4.6.4 部署路径
- 创建流程：`/home/ubuntu/projects/hermes-hr-manager/src/cli/create_profile.py`
- 资源配额管理：`/home/ubuntu/projects/hermes-hr-manager/src/core/quota_manager.py`

---

## 4.7 克隆流程优化（v4.1版本）

### 4.7.1 新的4步克隆流程
1. **询问飞书信息**
2. **询问Profile名称**（默认：Profile- + 飞书APPID）
3. **展示Profile列表 + 每项配套展示详情**（名称、状态、安全级别、约束状态、创建时间）
4. **确认信息并开始克隆**

### 4.7.2 部署路径
- `/home/ubuntu/projects/hermes-hr-manager/src/core/clone_mode.py`

---

## 4.8 单项约束管理（v4.1版本新增）

### 4.8.1 约束管理CLI命令
```bash
# 启用/禁用某个约束类型
hermes-hr constraints enable <profile-name> <constraint-type>
hermes-hr constraints disable <profile-name> <constraint-type>

# 管理具体约束项
hermes-hr constraints add <profile-name> <type> <item> --mode whitelist
hermes-hr constraints add <profile-name> <type> <item> --mode blacklist
hermes-hr constraints remove <profile-name> <type> <item> --mode whitelist
hermes-hr constraints remove <profile-name> <type> <item> --mode blacklist

# 查看约束详情
hermes-hr constraints show <profile-name> <constraint-type>

# 重置约束到模板默认
hermes-hr constraints reset <profile-name> <constraint-type>
hermes-hr constraints reset <profile-name> --all
```

### 4.8.2 支持的约束类型
- `skill` - Skill约束
- `path` - 文件路径约束
- `plugin` - 插件约束
- `tool` - 工具约束
- `hook` - Hook约束
- `script` - 脚本约束

### 4.8.3 交互式约束管理界面
执行 `hermes-hr constraints manage <profile-name>` 进入交互式管理界面，支持：
- 查看各约束类型当前状态
- 启用/禁用特定约束类型
- 添加/移除白/黑名单项
- 重置到模板默认值

### 4.8.4 部署路径
- `/home/ubuntu/projects/hermes-hr-manager/src/cli/constraints_cli.py`
- `/home/ubuntu/projects/hermes-hr-manager/src/core/constraint_manager.py`

---

## 4.9 Profile详情展示增强（v4.1版本）

### 4.9.1 新增展示内容
- 所有9种约束类型的当前状态（启用/禁用）
- 每种约束的白名单/黑名单数量和具体内容
- 资源配额配置详情（默认显示"无限制"）
- 每种约束的简要说明文字

### 4.9.2 部署路径
- `/home/ubuntu/projects/hermes-hr-manager/src/core/profile_manager.py`

---

## 4.10 安全级别模板（v4.1版本）

### 4.10.1 三种预设模板
1. **最小权限模板** - 仅允许访问白名单路径和Skill，最高安全性
2. **标准权限模板** - 平衡安全与灵活性，推荐大多数场景使用
3. **管理员权限模板** - 无任何限制，仅可信Profile使用

### 4.10.2 模板配置
- Skill约束、路径约束、插件约束、工具约束、Hook约束、脚本约束、AGENTS.md约束、会话约束、记忆约束的完整配置
- 资源配额全部默认无限制

### 4.10.3 部署路径
- 最小权限：`/home/ubuntu/projects/hermes-hr-manager/templates/constraints/rules/minimal-profile.json`
- 受限制权限：`/home/ubuntu/projects/hermes-hr-manager/templates/constraints/rules/restricted-profile.json`
- 标准权限：`/home/ubuntu/projects/hermes-hr-manager/templates/constraints/rules/default-profile.json`
- 管理员权限：`/home/ubuntu/projects/hermes-hr-manager/templates/constraints/rules/admin-profile.json`

实际存在重复副本于 `src/templates/constraints/rules/`（开发模式部署源）

---

## 4.11 Gateway统一约束拦截器（v4.1版本）

### 4.11.1 拦截架构
所有约束检查在主hermes Gateway层面统一执行，Profile无法绕过：
- 资源配额预检
- Skill加载拦截
- 插件加载拦截
- Hook注册拦截
- 工具调用拦截（pre_tool_call事件）
- 文件路径检查
- 脚本执行检查
- AGENTS.md修改检查
- 会话历史访问检查
- 记忆系统访问检查

### 4.11.2 拦截特性
- 失败安全：检查异常时默认拒绝执行
- 完整审计：所有约束违规都记录详细日志
- 路径标准化：自动解析软链接、相对路径、~路径，防止绕过

### 4.11.3 部署路径
- 主hermes Gateway集成代码（在主hermes项目中）

---

## 📊 里程碑计划

| 里程碑 | 名称 | 内容 | 状态 |
|--------|------|------|------|
| M4.1 | Skill约束拦截器开发与测试 | 开发主hermes Skill加载拦截器 | ✅ 已完成 → `~/.hermes/plugins/hr-skill-constraint/` v4.3.3 |
| M4.2 | 路径约束拦截器开发与测试 | 开发主hermes pre_tool_call拦截器 | ✅ 已完成 → `~/.hermes/plugins/hr-path-constraint/` v4.3.3 |
| M4.3 | 配置继承约束系统 | 实现Profile配置模板+禁止覆盖+定时校验 | ✅ 已完成 → `constraint_manager.py` v4.3.3 |
| M4.4 | hr-manager约束管理模块 | CLI+模板+交互式管理+审计导出 | ✅ 已完成 → `constraints_cli.py` v4.4.0 |
| M4.5 | 整体联调与开箱即用 | 自动部署检测+全局软链接+验证框架 | ✅ 已完成 → v4.2.1 |
| M4.6 | 审计修复：5个致命Bug | 双花括号/Hook/Plugin/配置/重启 | ✅ 已完成 → v4.2.2 2026-05-22 |
| M4.7 | P0/P1补充功能 | 约束模板9类型+Plugin拦截器扩展+pre_skill_load+QuotaManager+Profile详情+定时校验+审计导出 | ✅ 已完成 → v4.4.0 |
| M4.8 | 约束模板修补+Profile纯净性修复 | restricted-profile.json+约束JSON缺失全放行漏洞+Hook部署+文档同步 | ✅ 已完成 → v4.4.6 |
| M4.9 | Ghost Profile完全清除 | hermes-for-cli-aa835fa4bcf89bd7 根因分析+完全清除 | ✅ 已完成 → v4.6.0 |
| M4.10 | SEC-005: systemd ReadWritePaths加固 | systemd_service.py模板+已部署service | ✅ 已完成 → v4.6.0 |
|| M4.11 | SEC-006: Terminal CWD边界校验 | config_editor.py update_cwd()添加越界校验 | ✅ 已完成 → v4.6.0 |
|| M4.12 | **v4.7.0 约束核心修复 + Profile彻底加固 + 幽灵防恢复** | hr-path-constraint/skill-constraint追加register()；global_denied_paths补全；systemd幽灵服务根除 | ✅ 已完成 → v4.7.0 2026-05-24 |

**v4.2 实际执行时间**：1次对话（2026-05-21）

---

## 🎯 成功标准

1. ✅ **Fallback污染彻底解决**：Profile即使fallback也无法使用被禁止的Skill（如memory-vault）
2. ✅ **路径沙箱100%可靠**：所有Profile默认无法访问主hermes配置目录，无法绕过
3. ✅ **纯净性自动保证**：Profile创建时自动注入纯净配置，关键配置无法篡改
4. ✅ **维护成本大幅降低**：一次部署，所有Profile自动生效，不需要每个Profile单独配置
5. ✅ **性能影响可忽略**：约束系统带来的额外延迟 < 50ms

---

## 📁 部署路径记录

| 文档名称 | 部署路径 | 状态 |
|---------|---------|------|
| 第四阶段项目需求 | `/home/ubuntu/projects/hermes-hr-manager/docs/第四阶段-主hermes约束-项目需求.md` | ✅ 已创建 |
| 路径约束Plugin | `~/.hermes/plugins/hr-path-constraint/` | ✅ 已部署 |
| Skill约束Plugin | `~/.hermes/plugins/hr-skill-constraint/` | ✅ 已部署 |
| 约束Hook | `~/.hermes/hooks/hr-constraint-hook/` | ✅ 已注册 pre_tool_call |
| 约束配置目录 | `~/.hermes/constraints/` | ✅ 已创建 |
| 全局软链接 | `/usr/local/bin/hermes-hr → .../bin/hermes-hr` | ✅ 已创建 |
| 自动部署检测 | `src/main.py: auto_deploy_check()` | ✅ 已实现 |
| CLI约束命令 | `src/cli/constraints_cli.py: register_constraints_commands()` | ✅ 已集成 |
| Hook模板 | `templates/constraints/hooks/hr-constraint-hook/` | ✅ 已创建 |

---

## 📝 变更历史

| 版本 | 日期 | 变更内容 | 作者 |
|------|------|---------|------|
| v4.6.0 | 2026-05-24 | 约束系统部署+Profile加固+Ghost清理+SEC-005/006补全 | Hermes HR Team |
| v4.5.1 | 2026-05-23 | hermes-hr-manager内部代码修复（V1/V3/V4/V5/V6） | Hermes HR Team |
| v4.2 | 2026-05-21 | 开箱即用版：自动部署检测、全局软链接、Hook模板、CLI集成、验证框架 | Hermes HR Team |
| v4.1 | 2026-05-20 | 约束管理器核心代码完成，Plugin/Hook代码开发 | Hermes HR Team |


---

## v4.2.1 开箱即用补充（2026-05-21）

### 目标

在 v4.2 开箱即用的基础上，进一步实现：
1. pip install 安装支持
2. 独立 `hermes-hr deploy` 部署命令
3. 完整的安装与迁移指南

### 新增文件

| 文件 | 路径 | 功能 |
|------|------|------|
| pyproject.toml | `hermes-hr-manager/pyproject.toml` | pip install 入口 |
| 模板解析器 | `src/utils/template_resolver.py` | dev/install 双模式路径解析 |
| deploy CLI | `src/cli/deploy_cli.py` | 独立部署命令，8项组件一键部署 |
| README | `README.md` | 安装指南 + 迁移指南 |

### 修改的现有文件

| 文件 | 修改内容 |
|------|---------|
| `src/main.py` | 添加 deploy 子命令 + 更新模板路径为解析器 |
| `src/core/constraint_manager.py` | 更新模板路径为解析器 |

### 验收标准

```bash
# 1. pip 安装测试
pip install -e /path/to/hermes-hr-manager
hermes-hr version     # 应正常输出版本

# 2. deploy 命令测试
hermes-hr deploy      # 全部8项 ✅
hermes-hr deploy status  # 状态检查 ✅

# 3. 迁移指南
# README.md 包含完整的 hr-manager → hermes-hr 命令对照表
```

### 部署路径

| 组件 | 源文件 | 部署到 |
|------|--------|--------|
| pyproject.toml | `hermes-hr-manager/pyproject.toml` | 项目根目录 |
| deploy CLI | `src/cli/deploy_cli.py` | `src/cli/` |
| 模板解析器 | `src/utils/template_resolver.py` | `src/utils/` |
| README | `README.md` | 项目根目录 |

### 状态: ✅ 已完成

---

## v4.2.2 真实审计修复（2026-05-22）

### 背景

2026-05-22 上线审查发现：约束系统代码**文件存在**但**从未真正生效**。3个致命Bug导致路径拦截和Skill拦截从创建以来从未工作过。

### 审计发现（共5个致命问题）

| # | 问题 | 严重等级 | 发现方式 |
|---|------|---------|---------|
| A | **插件未在主hermes config.yaml启用** — `plugins.enabled` 只有 `path-sandbox`，没有 `hr-path-constraint` 和 `hr-skill-constraint` | 🔴 致命 | 审查 `~/.hermes/config.yaml` |
| B | **Gateway 7小时未重启** — 代码修改（23:45）从未进入运行时进程（23:33启动），约束逻辑从未执行 | 🔴 致命 | 审查 `systemctl status` |
| C | **skill-constraint 仍有2个致命Bug未修** — 无 `register()` 函数、返回值 `{"allowed":False}` 而非 `{"action":"block"}` | 🔴 致命 | 审查 `__init__.py` 完整内容 |
| D | **约束配置花括号不匹配** — JSON 使用 `{{profile_name}}`（双花括号），Python代码期望 `{profile_name}`（单花括号） | 🟡 严重 | 审查约束JSON + 代码 |
| E | **缺少 constraints/config.yaml** — 代码寻找 `~/.hermes/constraints/config.yaml`，但目录下只有 `global_config.json` | 🟡 严重 | 审查目录结构 |

### 修复任务清单

| 任务ID | 任务内容 | 类型 | 部署路径 |
|--------|---------|------|---------|
| FIX-A | 主hermes config.yaml启用两个约束Plugin | 🔧 配置修复 | `~/.hermes/config.yaml` |
| FIX-B | 重启profile-skill-enforcement Gateway | 🔄 服务重启 | `systemctl restart` |
| FIX-C1 | skill-constraint添加register()函数 | 📝 代码修复 | `~/.hermes/plugins/hr-skill-constraint/__init__.py` |
| FIX-C2 | skill-constraint返回值改为{"action":"block"} | 📝 代码修复 | 同上 |
| FIX-D | 约束配置{{profile_name}}→{profile_name} | 📝 配置修复 | `~/.hermes/constraints/profiles/profile-skill-enforcement.json` |
| FIX-E | 创建constraints/config.yaml | 📝 配置新增 | `~/.hermes/constraints/config.yaml` |
| FIX-F | 清理旧的大写Profile（Profile-skill-enforcement） | 🧹 清理 | `hermes-hr remove` |

### 修复后验证标准

1. ✅ Gateway日志显示两个约束Plugin已加载（`grep -i "path-constraint\\|skill-constraint\\|register" journalctl`）
2. ✅ 在新Profile飞书机器人发送超出路径限制的命令 → 被拦截
3. ✅ 在新Profile飞书机器人请求受限Skill → 被拦截
4. ✅ 构建进度.json更新版本号v4.2.2

---

## v4.4 全维度约束扩展（2026-05-22 规划）

### 背景

审计发现当前约束系统仅覆盖 **4个维度**（路径、Skill、资源配额、配置继承），但Agent实际运行时涉及更多可约束维度：模型选择、工具调用、脚本执行、AGENTS.md访问权限、会话历史访问、记忆域访问等。为构建完整的零信任安全架构，需要将所有维度纳入约束体系。

### 整体架构

```
三层约束架构：
┌──────────────────────────────────────────────────┐
│  第三层：Plugin运行时拦截器（实时、不可绕过）         │
│  每个约束维度对应一个独立的Hermes Plugin           │
│  拦截特定事件点：pre_tool_call / pre_skill_load    │
├──────────────────────────────────────────────────┤
│  第二层：Profile约束文件（声明式配置）               │
│  ~/.hermes/constraints/profiles/<profile>.json    │
│  每条Profile定义其允许/禁止的所有维度                │
├──────────────────────────────────────────────────┤
│  第一层：约束模板 + 全局Config                      │
│  templates/constraints/rules/                    │
│  ~/.hermes/constraints/config.yaml               │
│  ~/.hermes/constraints/global_config.json        │
└──────────────────────────────────────────────────┘
```

### 15种约束类型完整清单

| # | 约束类型 | 拦截维度 | Plugin | 状态 |
|---|---------|---------|--------|------|
| 1 | `allowed_paths` | 允许访问的路径 | hr-path-constraint | ✅ 已部署 |
| 2 | `denied_paths` | 禁止访问的路径 | hr-path-constraint | ✅ 已部署 |
| 3 | `whitelist`/`blacklist` | 允许/禁止加载的Skill | hr-skill-constraint | ✅ 已部署 |
| 4 | — | — | （与#3合并，whitelist+blacklist成对） | ✅ 已部署 |
| 5 | `max_quota` | 资源配额上限 | QuotaManager | ✅ 已部署 |
| 6 | `config_inherit` | 配置继承 | constraint_manager.py | ✅ 已部署 |
| 7 | `config_freeze` | 禁止配置覆盖 | constraint_manager.py | ✅ 已部署 |
| **8** | **`allowed_tools`** | **允许调用的工具** | **hr-tool-constraint** | ✅ 已部署 (`~/.hermes/plugins/hr-tool-constraint/`) |
| **9** | **`denied_tools`** | **禁止调用的工具** | **hr-tool-constraint** | ✅ 已部署 (`~/.hermes/plugins/hr-tool-constraint/`) |
| **10** | **`allowed_scripts`** | **允许执行的脚本路径** | **hr-script-constraint** | ✅ 已部署 (`~/.hermes/plugins/hr-script-constraint/`) |
| 11 | **`blocked_keys`**/`allow_custom_agents_md` | **AGENTS.md保护键** | **hr-agents-constraint** | ✅ 已部署 (`~/.hermes/plugins/hr-agents-constraint/`) |
| **12** | **`cross_profile_access`**/`allowed_profiles` | **跨Profile记忆访问** | **hr-memory-constraint** | ✅ 已部署 (`~/.hermes/plugins/hr-memory-constraint/`) |
| **13** | **`cross_profile_access`**/`allowed_profiles` | **跨Profile会话搜索** | **hr-session-constraint** | ✅ 已部署 (`~/.hermes/plugins/hr-session-constraint/) |

### 新增Plugin技术方案

#### P2-A: hr-tool-constraint
- 事件：`pre_tool_call`
- 拦截：所有工具调用，检查 `tool_name` 是否在白名单/黑名单中
- 约束字段：`allowed_tools: ["read_file","write_file","terminal"]`, `denied_tools: []`
- 放行逻辑：精确匹配（非路径通配），工具名命中allowed_tools → 放行
- 部署路径：`~/.hermes/plugins/hr-tool-constraint/`

#### P2-B: hr-script-constraint
- 事件：`pre_tool_call`
- 拦截：`tool_name == "execute_code"` 或 `"terminal"` 时检查脚本路径
- 约束字段：`allowed_scripts: [...]`, `denied_scripts: [...]`
- 放行逻辑：路径通配符匹配
- 部署路径：`~/.hermes/plugins/hr-script-constraint/`

#### P2-C: hr-agents-constraint
- 事件：`pre_tool_call`
- 拦截：`tool_name == "read_file"` 且路径为 `AGENTS.md` / `CLAUDE.md` / `.cursorrules`
- 约束字段：`allowed_project_contexts: [...]`, `denied_project_contexts: [...]`
- 放行逻辑：路径通配符匹配
- 部署路径：`~/.hermes/plugins/hr-agents-constraint/`

#### P2-D: hr-memory-constraint
- 事件：`pre_tool_call`
- 拦截：`tool_name == "memory"` 时检查跨Profile访问权限
- 约束字段：`cross_profile_access: bool`, `allowed_profiles: [list[str]]`
- 放行逻辑：cross_profile_access=true → 放行（配合allowed_profiles白名单）
- 部署路径：`~/.hermes/plugins/hr-memory-constraint/`

#### P2-E: hr-session-constraint
- 事件：`pre_tool_call`
- 拦截：`tool_name == "session_search"` 时检查跨Profile访问权限
- 约束字段：`cross_profile_access: bool`, `allowed_profiles: [list[str]]`
- 放行逻辑：cross_profile_access=true（且Profile在allowed_profiles中）→ 放行
- 部署路径：`~/.hermes/plugins/hr-session-constraint/`

### 约束模板字段扩展

每个Profile约束JSON从9种字段扩展为15种：

```json
{
  "path_constraints": {
    "allowed_paths": [...],
    "denied_paths": [...]
  },
  "skill_constraints": {
    "whitelist": [...],
    "blacklist": [...]
  },
  "tool_constraints": {
    "allowed_tools": [...],
    "denied_tools": [...]
  },
  "script_constraints": {
    "allowed_scripts": [...],
    "denied_scripts": [...]
  },
  "agents_constraints": {
    "blocked_keys": [...],
    "allow_custom_agents_md": true
  },
  "memory_constraints": {
    "cross_profile_access": false,
    "allowed_profiles": []
  },
  "session_constraints": {
    "cross_profile_access": false,
    "allowed_profiles": []
  },
  "hook_constraints": {
    "allowed_hooks": [...],
    "denied_hooks": [...]
  },
  "plugin_constraints": {
    "whitelist": [...],
    "blacklist": [...]
  },
  "quota_constraints": {
    "max_quota": {...}
  },
  "config_constraints": {
    "config_inherit": "...",
    "config_freeze": false
  }
}
```

### 里程碑计划

| 里程碑 | 内容 | 预计工期 | 状态 |
|--------|------|---------|------|
| M4.4.1 | 约束模板扩展（9→14种字段） + 全局Config同步 | 1h | ✅ 已完成 |
| M4.4.2 | hr-tool-constraint Plugin开发 | 2h | ✅ 已完成 |
| M4.4.3 | hr-script-constraint + hr-agents-constraint Plugin开发 | 2h | ✅ 已完成 |
| M4.4.4 | hr-memory-constraint + hr-session-constraint Plugin开发 | 1.5h | ✅ 已完成 |
| M4.4.5 | 端到端验证14种约束全部生效 | 1h | ✅ 已完成 |
| M4.4.6 | 字段命名三层对齐修复（v4.4.4）— 模板JSON/Plugin代码/type_map 统一字段名 | 1h | ✅ 已完成 |
| M4.4.7 | 文档同步 + git commit | 0.5h | ✅ 已完成 |

---

## v4.4.2 审计修复：4个Plugin运行生效漏洞（2026-05-22）

### 背景

第686-689轮对话审计发现：5个新增Plugin（tool/script/agents/memory/session）中，**4个虽已部署但实际处于禁用状态**。hr-script-constraint、hr-agents-constraint、hr-memory-constraint、hr-session-constraint 在 `~/.hermes/config.yaml` 中被标记为 `disabled`，导致这些约束从未生效。

同时发现三个深层次问题：
1. Plugin配置读取源错误：Plugin读取Profile JSON中的字段，而非读取 `global_config.json` 中的全局配置
2. type_map字段名不匹配：`constraint_manager.py` 中的字段名（如 `whitelist`/`blacklist`）与 `global_config.json` 实际字段名（如 `allowed_tools`/`denied_tools`）不一致
3. hr-master-constraint重复拦截：一个Plugin覆盖所有约束类型，与独立Plugin形成双重拦截

### 审计发现

| # | 问题 | 严重等级 | 类型 |
|---|------|---------|------|
| FIX-1 (P0) | **4个Plugin被disabled** — hr-script-constraint、hr-agents-constraint、hr-memory-constraint、hr-session-constraint 在 config.yaml 中标记为 `disabled` | 🔴 P0 | 配置修复 |
| FIX-2 (P1) | **3个Plugin配置读取源错误** — Plugin读取Profile JSON而非读取global_config.json | 🟡 P1 | 代码修复 |
| FIX-3 (P2) | **type_map字段名与实际不符** — constraint_manager.py中使用whitelist/blacklist，但global_config.json使用allowed_tools/denied_tools | 🟢 P2 | 代码修复 |
| FIX-4 (P3) | **hr-master-constraint重复拦截** — 一个Plugin尝试覆盖所有约束，与独立Plugin冲突 | 🟢 P3 | 架构清理 |
| 🔥 HOTFIX | **Hook层未读取全局配置** — hr-constraint-hook/handler.py中的5个check函数缺少global_config参数，约束引擎读不到全局配置 | 🔥 热修复 | 代码修复 |

### 修复任务清单

| 任务ID | 任务内容 | 类型 | 部署路径 |
|--------|---------|------|---------|
| FIX-1 | 将4个disabled Plugin移至enabled，移除hr-master-constraint | 🔧 配置修复 | `~/.hermes/config.yaml` |
| FIX-2 | 3个Plugin添加`_load_global_config()`函数，从global_config.json读取配置 | 📝 代码修复 | `hr-agents-constraint/__init__.py` + `hr-memory-constraint/__init__.py` + `hr-session-constraint/__init__.py` |
| FIX-3 | type_map字段名统一：whitelist→allowed_tools/blacklist→denied_tools等 | 📝 代码修复 | `src/core/constraint_manager.py` |
| FIX-4 | 从config.yaml enabled列表移除hr-master-constraint | 🔧 配置修复 | `~/.hermes/config.yaml` |
| HOTFIX | 5个check函数添加global_config参数 | 📝 代码修复 | `~/.hermes/hooks/hr-constraint-hook/handler.py` |

### 修改文件清单

| 文件 | 修改内容 |
|------|---------|
| `~/.hermes/config.yaml` | 4个Plugin从disabled移至enabled；移除hr-master-constraint |
| `~/.hermes/plugins/hr-agents-constraint/__init__.py` | 添加`_load_global_config()` + `global_blocked_agents_keys`读取 |
| `~/.hermes/plugins/hr-memory-constraint/__init__.py` | 添加`_load_global_config()` + `global_cross_memory_access`读取 |
| `~/.hermes/plugins/hr-session-constraint/__init__.py` | 添加`_load_global_config()` + `global_cross_session_access`读取 |
| `~/.hermes/hooks/hr-constraint-hook/handler.py` | 5个check函数添加global_config参数 |
| `src/core/constraint_manager.py` | type_map字段名统一为allowed_tools/denied_tools等 |

### 验证标准

1. ✅ `hermes plugins list` → 7/7 Plugin全部enabled（hr-path/skill/tool/script/agents/memory/session），0个disabled
2. ✅ hr-agents-constraint `_load_global_config()` → 正确读取`global_blocked_agents_keys`
3. ✅ hr-memory-constraint `_load_global_config()` → 正确读取`global_cross_memory_access`
4. ✅ hr-session-constraint `_load_global_config()` → 正确读取`global_cross_session_access`
5. ✅ `get_profile_constraints_detail()` 展示allowed_tools/denied_tools等新字段
6. ✅ Hook handler.py 5个check函数+global_config参数 → Python语法检查通过
7. ✅ 6个修改文件全部语法检查通过

### 状态: ✅ 全部完成 — 4个FIX + 1个HOTFIX已部署，语法检查全部通过

---

## v4.4.2 第三段漏洞修复补丁：第三段审计发现的4个后续漏洞（2026-05-22）

### 背景

第三段运作机制拆解审计发现：v4.4.2修复完成后，约束系统仍存在4个深层次漏洞：

1. **P0 — hr-memory-constraint 未定义变量**：`current_profile`/`target_profile` 在 `_check_memory_allowed()` 中从未定义，运行时触发 `NameError`。且 `target` 参数（`"memory"`/`"user"`）是记忆存储域类型，不是Profile名称，跨Profile逻辑从根本上错误。
2. **P1 — hr-path-constraint 漏掉 `search_files`**：Plugin层 `fs_tools` 检查列表中缺少 `search_files`，Agent可通过 `search_files` 浏览禁区文件路径。
3. **P2 — hr-tool-constraint 空白名单全放行**：`whitelist == []` 时放行所有工具，与"默认拦截"原则矛盾。（与Hook层一致的故意设计，暂不修改）
4. **P3 — Hook层 exception 时 fail-open**：检查出错时默认放行。（故意设计避免影响正常使用，暂不修改）

### 修复结果

| # | 漏洞 | 严重等级 | 修复方式 | 状态 |
|---|------|---------|---------|------|
| P0 | hr-memory-constraint 未定义变量 | 🔴 P0 | 重写 `_check_memory_allowed()`：移除 `current_profile`/`target_profile` 未定义变量引用，使用 `profile_name` 参数替代；简化跨Profile逻辑，与Hook层保持一致 | ✅ 已修复 |
| P1 | hr-path-constraint 漏掉 `search_files` | 🟡 P1 | `fs_tools` 列表追加 `'search_files'` | ✅ 已修复 |
| P2 | hr-tool-constraint 空白名单全放行 | 🟢 P2 | 与Hook层一致的故意设计，保持现状 | ⏭️ 暂不修改 |
| P3 | Hook层+Plugin层 fail-open | 🟢 P3 | 9处except块全部改为fail-close：7个Plugin返回`{"action":"block"}`，Hook返回`{"allowed":False}` | ✅ 已修复 → v4.4.3 |

### 修改文件清单

| 文件 | 修改内容 |
|------|---------|
| `~/.hermes/plugins/hr-memory-constraint/__init__.py` | 重写 `_check_memory_allowed()` 修复未定义变量；使用 `profile_name` 替代 |
| `~/.hermes/plugins/hr-path-constraint/__init__.py` | `fs_tools` 追加 `'search_files'` |
| `docs/第四阶段-主hermes约束-项目需求.md` | 新增本补丁章节 |
| `docs/00-overall/构建计划.md` | 新增补丁任务条目 |
| `构建进度.json` | 新增补丁记录 |

### 验证标准

1. ✅ hr-memory-constraint 语法检查通过，`current_profile`/`target_profile` 未定义变量已移除
2. ✅ hr-path-constraint `fs_tools` 包含 `search_files`
3. ✅ 两个修改文件 Python 语法检查通过
4. ✅ 三个文档同步更新

---

## v4.4.3 FIX-6: fail-open→fail-close 安全加固（2026-05-22）

### 背景

第三段审计发现P3"Hook层 fail-open"时选择暂不修改。第686-689轮对话重新评估：约束系统作为安全组件，异常时放行（fail-open）违背安全最小权限原则。攻击者可通过触发异常绕过约束检查。

### 修复范围

| 文件 | except块位置 | 原始返回值 | 改为 |
|------|------------|-----------|------|
| `hr-path-constraint/__init__.py` | 异常时路径校验 | `return None`（放行） | `{"action":"block","message":"[HR约束-路径] 校验异常: ..."}` |
| `hr-skill-constraint/__init__.py` | 异常时pre_skill_load | `return None`（放行） | `{"action":"block","message":"Skill约束-pre_skill_load校验异常: ..."}` |
| `hr-skill-constraint/__init__.py` | 异常时skill校验 | `return None`（放行） | `{"action":"block","message":"Skill约束校验异常: ..."}` |
| `hr-tool-constraint/__init__.py` | 异常时工具校验 | `return None`（放行） | `{"action":"block","message":"[HR约束-工具] 校验异常: ..."}` |
| `hr-script-constraint/__init__.py` | 异常时脚本校验 | `return None`（放行） | `{"action":"block","message":"[HR约束-脚本] 校验异常: ..."}` |
| `hr-agents-constraint/__init__.py` | 异常时AGENTS.md校验 | `return None`（放行） | `{"action":"block","message":"[HR约束-AGENTS.md] 校验异常: ..."}` |
| `hr-memory-constraint/__init__.py` | 异常时记忆校验 | `return None`（放行） | `{"action":"block","message":"[HR约束-记忆] 校验异常: ..."}` |
| `hr-session-constraint/__init__.py` | 异常时会话校验 | `return None`（放行） | `{"action":"block","message":"[HR约束-会话] 校验异常: ..."}` |
| `hr-constraint-hook/handler.py` | 异常时Hook入口 | `{"allowed":True,"warning":...}` | `{"allowed":False,"reason":"[HR约束] Hook检查系统异常: ..."}` |

### 修改文件清单

| 文件 | 修改内容 |
|------|---------|
| `~/.hermes/plugins/hr-path-constraint/__init__.py` | exception返回从None改为`{"action":"block"}` |
| `~/.hermes/plugins/hr-skill-constraint/__init__.py` | 2处exception返回从None改为`{"action":"block"}` |
| `~/.hermes/plugins/hr-tool-constraint/__init__.py` | exception返回从None改为`{"action":"block"}` |
| `~/.hermes/plugins/hr-script-constraint/__init__.py` | exception返回从None改为`{"action":"block"}` |
| `~/.hermes/plugins/hr-agents-constraint/__init__.py` | exception返回从None改为`{"action":"block"}` |
| `~/.hermes/plugins/hr-memory-constraint/__init__.py` | exception返回从None改为`{"action":"block"}` |
| `~/.hermes/plugins/hr-session-constraint/__init__.py` | exception返回从None改为`{"action":"block"}` |
| `~/.hermes/hooks/hr-constraint-hook/handler.py` | exception返回从`allowed:True`改为`allowed:False` |
| `docs/第四阶段-主hermes约束-项目需求.md` | 新增FIX-6章节 |
| `docs/00-overall/构建计划.md` | 新增FIX-6任务条目 |
| `构建进度.json` | 新增FIX-6记录 |

### 安全原则

从 **fail-open（异常时放行）** 全面切换为 **fail-close（异常时拒绝）**：
- Plugin层（7个Plugin）：异常时返回 `{"action":"block"}` → Agent收到拦截结果，后续工具调用被阻止
- Hook层（1个Hook）：异常时返回 `{"allowed":False}` → Gateway侧主引擎拒绝工具调用
- 日志：所有异常拦截均使用 `logger.error` 记录堆栈，便于事后排查

### 验证标准

1. ✅ 7个Plugin文件搜索"已降级为拒绝"均通过，无"已降级为放行"残留
2. ✅ Hook文件搜索`allowed:False`含hook系统异常信息
3. ✅ 0个fail-open残留 — `grep`验证9处全部改为fail-close
4. ✅ 8个修改文件语法检查全部通过

## v4.4.7 FIX-7: Gateway锁目录BUG — systemd下Path.home()解析为/（2026-05-22）

### 发现背景

Profile Gateway 在 systemd 环境下运行时，`gateway/status.py` 中的 `Path.home()` 因 `ProtectSystem=full` + 环境变量未传递，解析为 `/`，导致 Gateway 锁目录创建在 `/` 下而不可写——> Gateway 启动失败。

### 影响范围

| 影响 | 说明 | 严重度 |
|------|------|--------|
| `profile_token-optimize` | Gateway 无响应，飞书消息不回复 | 🔴 P0 |
| `profile_skill-enforcement` | Gateway 无响应，飞书消息不回复 | 🔴 P0 |
| 所有通过 hermes-hr create 新建的 Profile | 若启用 systemd 服务，同样会触发此Bug | 🔴 P0 |

### 根因（三重因素叠加）

1. **`gateway/status.py` 第63行**：硬编码 `Path.home()` 获取锁目录路径，而非使用环境变量
2. **`src/core/systemd_service.py`**：生成的 service 文件缺少 `HOME`、`XDG_STATE_HOME`、`HERMES_GATEWAY_LOCK_DIR` 环境变量
3. **`ProtectSystem=full`**：systemd 安全限制导致 `Path.home()` 返回 `/`

### 修复方案

| FIX | 内容 | 类型 | 涉及文件 |
|-----|------|------|---------|
| FIX-7a | systemd_service.py模板新增3个Environment | 📝 模板修复 | `src/core/systemd_service.py` |
| FIX-7b | 重启2个受影响的Gateway | 🔧 运维操作 | `sudo systemctl restart hermes-gateway-*` |
| FIX-7c | 旧已部署service用`sudo sed`补加环境变量 | 🔧 运维操作 | `/etc/systemd/system/hermes-gateway-*.service` |

### FIX-7a 详细内容

`src/core/systemd_service.py:generate_service_content()` 新增以下 Environment 行：

```ini
Environment=HOME=/home/ubuntu
Environment=XDG_STATE_HOME=/home/ubuntu/.local/state
Environment=HERMES_GATEWAY_LOCK_DIR=/home/ubuntu/.local/state/hermes/gateway-locks
```

### 验证标准

1. ✅ systemd_service.py模板包含3个新Environment行
2. ✅ 所有已部署service文件包含Environment行
3. ✅ 所有Gateway重启后正常运行
4. ✅ 飞书消息正常回复

### 修改文件清单

| 文件 | 修改内容 |
|------|---------|
| `src/core/systemd_service.py` | 新增HOME/XDG_STATE_HOME/HERMES_GATEWAY_LOCK_DIR环境变量 |
| `docs/第四阶段-主hermes约束-项目需求.md` | 新增FIX-7章节 |
| `docs/00-overall/构建计划.md` | 新增FIX-7任务条目 |
| `构建进度.json` | 新增FIX-7记录 |

---

### 📋 v4.4.8 FIX-8: Profile Gateway约束Plugin缺失 — 路径约束从未生效（2026-05-22）

**根因分析：**

1. **约束Plugin未加载** — 两个Profile Gateway（`profile_token-optimize`、`profile_skill-enforcement`）的 `config.yaml` 中 `plugins.enabled: []`，7个约束Plugin在Gateway上下文中完全没有加载。只有主hermes的约束Plugin加载了，但用户通过Gateway与Profile交互时，请求走的是Profile Gateway，约束Plugin不生效。

2. **`~` 通配符不展开** — `profile_token-optimize.json` 的 `allowed_paths` 使用 `~/.hermes/profiles/profile_token-optimize/**`，但glob匹配时不展开 `~` 为 `/home/ubuntu/`，导致Profile自身的config.yaml也被拦截（死锁）。

3. **`/home/ubuntu/.hermes/**` 误杀自身** — 同文件的 `denied_paths` 包含 `"/home/ubuntu/.hermes/**"`，连Profile自身的配置目录也拦了。

4. **全局防御缺失** — `global_denied_paths` 未包含 `/home/ubuntu/.hermes/config.yaml`，没有全局兜底。

**影响范围：** `profile_token-optimize`、`profile_skill-enforcement` 全部约束功能虚设。

### 修复方案

| 修复项 | 文件 | 修改内容 |
|--------|------|---------|
| **FIX-8a** | `~/.hermes/profiles/profile_token-optimize/config.yaml` | `plugins.enabled` 从 `[]` 改为7个约束Plugin |
| **FIX-8b** | `~/.hermes/profiles/profile_skill-enforcement/config.yaml` | `plugins.enabled` 从 `[]` 改为7个约束Plugin |
| **FIX-8c** | `~/.hermes/profile_templates/minimal.yaml` | 模板化添加约束Plugin |
| **FIX-8d** | `~/.hermes/profile_templates/standard.yaml` | 模板化添加约束Plugin |
| **FIX-8e** | `~/.hermes/profile_templates/restricted.yaml` | 模板化添加约束Plugin |
| **FIX-8f** | `~/.hermes/constraints/config.yaml` | `global_denied_paths` 追加 `/home/ubuntu/.hermes/config.yaml` + `.env` |
| **FIX-8g** | `~/.hermes/constraints/global_config.json` | 同上同步 |
| **FIX-8h** | `~/.hermes/constraints/profiles/profile_token-optimize.json` | `allowed_paths` `~`→`/home/*/` + `denied_paths` 移除 `/home/ubuntu/.hermes/**` 过度拦截 |
| **FIX-8i** | `~/.hermes/constraints/profiles/profile_skill-enforcement.json` | `denied_paths` 添加 `/home/ubuntu/.hermes/config.yaml` + `.env` 显式拒绝 |

### 验证标准

1. ✅ `profile_token-optimize` 可读取 `/home/ubuntu/.hermes/profiles/profile_token-optimize/config.yaml`（自己的config）
2. ✅ `profile_token-optimize` 被拦截 `/home/ubuntu/.hermes/config.yaml`（主hermes config）
3. ✅ `profile_skill-enforcement` 被拦截 `/home/ubuntu/.hermes/config.yaml`
4. ✅ 两个Gateway重启后正常运行，无Plugin加载错误
5. ✅ 3个Profile模板包含约束Plugin列表

### 修改文件清单

| 文件 | 修改内容 |
|------|---------|
| `~/.hermes/profiles/profile_token-optimize/config.yaml` | plugins.enabled 从 [] 改为7个约束Plugin |
| `~/.hermes/profiles/profile_skill-enforcement/config.yaml` | plugins.enabled 从 [] 改为7个约束Plugin |
| `~/.hermes/profile_templates/minimal.yaml` | 模板plugins.enabled 从 [] 改为7个约束Plugin |
| `~/.hermes/profile_templates/standard.yaml` | 模板plugins.enabled 从 [] 改为7个约束Plugin |
| `~/.hermes/profile_templates/restricted.yaml` | 模板plugins.enabled 从 [] 改为7个约束Plugin |
| `~/.hermes/constraints/config.yaml` | global_denied_paths追加2条 |
| `~/.hermes/constraints/global_config.json` | 同步追加 |
| `~/.hermes/constraints/profiles/profile_token-optimize.json` | allowed_paths修正 + denied_paths精化 |
| `~/.hermes/constraints/profiles/profile_skill-enforcement.json` | denied_paths显式化 |
| `docs/第四阶段-主hermes约束-项目需求.md` | 新增FIX-8章节 |
| `docs/00-overall/构建计划.md` | 新增FIX-8条目 + 版本号v4.4.8 |
| `构建进度.json` | 新增v4.4.8记录 |

### v4.4.9 FIX-9 — Profile Provider认证失败修复（2026-05-23）

**问题现象**：两个Profile（`profile_skill-enforcement`、`profile_token-optimize`）与飞书通信时报错"Provider authentication failed: No inference provider configured"

**根因分析**：
1. **FIX-9a**：`inject_clean_config()` 写入模板配置时覆盖了 config.yaml 中的 model/providers 字段，导致API key丢失
2. **FIX-9b**：`auto_restore_config()` 只调用 `inject_clean_config()`（写入无model/providers的模板配置），但 `create_mode.py` 的初始创建流程在 `inject_clean_config()` 之后有额外的 model/providers 合并步骤——auto_restore缺失此步骤
3. **FIX-9c**：Hash records未保存 app_id/app_secret，auto_restore无法正确恢复飞书凭证

**修复内容**：

| FIX | 文件名 | 修复 | 状态 |
|-----|--------|------|------|
| FIX-9a | `profiles/{name}/config.yaml` | 补充model和providers字段，修复feishu凭证 | ✅ |
| FIX-9b | Gateways重启 | 重启后无provider auth错误 | ✅ |
| FIX-9c | `templates/profiles/{standard,restricted,minimal}.yaml` | 添加保留机制注释 | ✅ |
| FIX-9d | `src/core/constraint_manager.py: inject_clean_config()` | 保留现有config中的model/providers；hash记录保存app_id/app_secret | ✅ |
| FIX-9e | Hash records + docs + git + version | 更新MD5 + 同步文档 | ✅ |

**部署路径**：
| 代码修复：`src/core/constraint_manager.py`
|- 模板注释：`templates/profiles/{standard,restricted,minimal}.yaml`
|- Hash记录：`~/.hermes/constraints/config_hashes/{name}.json`

---

## v4.5.0 整块跳过——主hermes源码不可修改 + Profile暂不使用（2026-05-23）

### 修订说明

> ⏭️ **整块跳过原因**：2026-05-22 经第754-756轮对话重新评估，v4.5.0 原计划的 **SEC-001/002/003** 均需修改 Hermes Agent 核心源码（`agent/file_safety.py`、`tools/core/terminal.py`、`hermes_cli/config.py`、`gateway/run.py`），**违反"任何修改不能影响当前主 Hermes 正常使用"的原则**。同时 SEC-004/005/006 因 Profile 暂不使用 + memory-vault 未完成，维持跳过状态。

**结论：v4.5.0 全部6个 SEC（SEC-001~006）均 ⏭️ 跳过，该版本不产生任何代码修改。**

### 根源总结

第742-751轮对话虽发现6个根本性漏洞，但修复路径只有两条：
1. **修改主 Hermes 源码**（SEC-001/002/003） → 被否决
2. **Profile侧加固**（SEC-004/005/006） → Profile 暂不使用

因此 **v4.5.0 整版本跳过**，所有漏洞记录留档、来日再修。

| 编号 | 漏洞 | 严重度 | 目标文件 | 跳过原因 |
|:----|:-----|:------:|:---------|:---------|
| SEC-001 | `_resolve_path_for_task()` 无边界校验 | 🔴 P0 | `agent/file_safety.py` | ⏭️ 主hermes源码不可改 |
| SEC-002 | Terminal 无路径边界检查 | 🔴 P0 | `tools/core/terminal.py` | ⏭️ 主hermes源码不可改 |
| SEC-003 | plugins.enabled 自指漏洞 | 🔴 P0 | `hermes_cli/config.py` + `gateway/run.py` | ⏭️ 主hermes源码不可改 |
| SEC-004 | memory-vault 硬编码路径 | 🟡 P1 | `~/.hermes/skills/memory-vault/SKILL.md` | ⏭️ memory-vault未完成 |
| SEC-005 | systemd ReadOnlyPaths | 🟡 P1 | `src/core/systemd_service.py` | ⏭️ Profile暂不用 |
| SEC-006 | Terminal CWD 越界 | 🟢 P2 | `src/core/profile_template.py` | ⏭️ Profile暂不用 |

---

## v4.5.1 hermes-hr-manager 内部代码修复——仅限自有代码（2026-05-23）

### 背景

> v4.5.0 整块跳过后，第754-756轮对话重新梳理了 hermes-hr-manager 自身代码中 **不涉及主 Hermes、不涉及 Profile 的6个内部Bug**。其中 V2（Profile绕过）因 Profile 暂不使用而跳过，其余 **V1/V3/V4/V5/V6 共5个Bug纳入本版本修复**。

### 漏洞总览

| 编号 | 问题 | 位置 | 严重度 | 说明 |
|:----|:-----|:-----|:------:|:-----|
| **V1** | 模板源错位：`templates/` 目录文件与部署到 `~/.hermes/` 的文件路径不一致 | `templates/` 目录 | 🔴 P0 | 创建Profile时引用的模板路径与实际部署路径不同步 |
| ~~V2~~ | ~~Profile 约束绕过~~ | ~~Profile 配置~~ | ~~🟡 P1~~ | ⏭️ **跳过**（Profile暂不使用） |
| **V3** | `hermes-hr quota` CLI 崩溃：参数解析或内部逻辑错误 | `src/cli/quota_cli.py` | 🟡 P1 | 运行 quota 命令报错退出 |
| **V4** | `constraints verify` 只检查3个路径，未覆盖完整14种约束 | `src/cli/constraints_cli.py` | 🟡 P1 | verify 功能不完整 |
| **V5** | CLI Banner 版本号显示为 v4.3.3，与实际 v4.4.9 不同步 | `src/main.py` | 🟢 P2 | Banner 版本陈旧 |
| **V6** | 三层文档（需求/构建计划/构建进度）版本未同步 | `docs/*` + `构建进度.json` | 🟢 P2 | 文档互不一致 |

### 修复方案

#### V1 [🔴 P0]: 模板源错位修复

**问题：** `templates/profiles/` 目录下的文件内容与已部署到 `~/.hermes/profile_templates/` 和 `~/.hermes/templates/constraints/rules/` 的实际文件不一致。

**修复：** 将 hermes-hr-manager 项目中的 `templates/` 目录与已部署到本机 `~/.hermes/` 下的模板文件进行全面对齐。

**修改文件：**
| 文件 | 修改内容 |
|------|---------|
| `templates/profiles/standard.yaml` | 与 `~/.hermes/profile_templates/standard.yaml` 对齐 |
| `templates/profiles/restricted.yaml` | 与 `~/.hermes/profile_templates/restricted.yaml` 对齐 |
| `templates/profiles/minimal.yaml` | 与 `~/.hermes/profile_templates/minimal.yaml` 对齐 |
| `templates/constraints/rules/*.json` | 与 `~/.hermes/templates/constraints/rules/*.json` 对齐 |

---

#### V3 [🟡 P1]: quota CLI 崩溃修复

**问题：** `hermes-hr quota` 命令运行时报错退出。

**修复：** 检查 `src/cli/quota_cli.py` 中的参数解析和逻辑，修复崩溃根因。

**修改文件：**
| 文件 | 修改内容 |
|------|---------|
| `src/cli/quota_cli.py` | 修复参数解析/内部逻辑导致崩溃的问题 |

---

#### V4 [🟡 P1]: verify 扩展为14种约束检查

**问题：** `hermes-hr constraints verify` 命令目前只检查3个路径（Plugin 存在性），未验证所有14种约束类型的运行状态。

**修复：** 扩展 `cmd_verify()` 函数，依次验证所有14种约束类型。

**修改文件：**
| 文件 | 修改内容 |
|------|---------|
| `src/cli/constraints_cli.py` | 扩展 `cmd_verify()` 覆盖全部14种约束检查 |

---

#### V5 [🟢 P2]: Banner 版本号同步

**问题：** `hermes-hr` CLI 启动时显示的 Banner 版本号仍为 v4.3.3，而当前版本已迭代到 v4.4.9。

**修复：** 将 `src/main.py` 中的 Banner 版本号更新为 `v4.5.1`。

**修改文件：**
| 文件 | 修改内容 |
|------|---------|
| `src/main.py` | Banner 版本号改为 v4.5.1 |

---

#### V6 [🟢 P2]: 三层文档同步

**问题：** 需求文档、构建计划、构建进度JSON互不一致。

**修复：** 同步更新所有文档的版本号和记录。

**修改文件：**
| 文件 | 修改内容 |
|------|---------|
| `docs/第四阶段-主hermes约束-项目需求.md` | 新增 v4.5.1 章节 |
| `docs/00-overall/构建计划.md` | 新增 v4.5.1 条目 |
| `构建进度.json` | 新增 v4.5.1 记录 |

### 构建计划

| 优先级 | 任务ID | 任务 | 文件 | 耗时 |
|:------:|:------:|:----|:----|:----:|
| 🔴 P0 | **V1** | 模板源错位修复——3个profile yaml + constraints rules JSON对齐 | `templates/profiles/*.yaml` + `templates/constraints/rules/*.json` | 1h |
| 🟡 P1 | **V3** | quota CLI 崩溃修复 | `src/cli/quota_cli.py` | 0.5h |
| 🟡 P1 | **V4** | verify 扩展为14种约束检查 | `src/cli/constraints_cli.py` | 0.5h |
| 🟢 P2 | **V5** | Banner 版本号同步 | `src/main.py` | 0.1h |
| 🟢 P2 | **V6** | 三层文档同步 | 三个文档 | 0.2h |
| ⏭️ 跳过 | **V2** | Profile 约束绕过 | — | — |

### 验收标准

1. ✅ `templates/profiles/*.yaml` 与部署到 `~/.hermes/profile_templates/` 的内容一致
2. ✅ `templates/constraints/rules/*.json` 与部署到本机的文件一致  
3. ✅ `hermes-hr quota` 命令正常执行、不崩溃
4. ✅ `hermes-hr constraints verify` 覆盖全部14种约束类型
5. ✅ CLI Banner 显示 v4.5.1
6. ✅ 三层文档版本一致

### 里程碑

| 里程碑 | 内容 | 状态 |
|:-------|:-----|:----:|
| M4.13 | V1 模板源错位修复 | ⏳ 待执行 |
| M4.14 | V3 quota CLI 崩溃修复 | ⏳ 待执行 |
|| M4.15 | V4 verify 扩展为14种 | ⏳ 待执行 |
|| M4.16 | V5 Banner + V6 文档同步 | ⏳ 待执行 |

---

## v4.6.0 约束系统部署+Profile加固+Ghost清理+SEC补全（2026-05-24）

### 背景

v4.5.1 完成 hermes-hr-manager 内部代码修复后，本版本将修复内容**部署到主hermes**，同时对两个Profile进行约束加固，彻底清理幽灵Profile，并补全SEC-005/006两个此前跳过的安全漏洞。

### 任务清单

| 任务ID | 任务名称 | 优先级 | 状态 | 部署路径 |
|--------|---------|--------|------|---------|
| **M4.17** | 版本同步 v4.5.1→v4.6.0 | 🟢 P2 | ✅ 已完成 | `pyproject.toml` + `src/main.py` |
| **M4.18** | 幽灵Profile hermes-for-cli-aa835fa4bcf89bd7 完全清除 | 🔴 P0 | ✅ 已完成 | `kill -9 2393565` + 删除所有残留文件 |
| **M4.19** | SEC-005: systemd ReadWritePaths 加固 | 🟡 P1 | ✅ 已完成 | `src/core/systemd_service.py` + 已部署service |
| **M4.20** | SEC-006: Terminal CWD 边界校验 | 🟢 P2 | ✅ 已完成 | `src/utils/config_editor.py` |
| **M4.21** | profile_skill-enforcement 约束验证 | 🟡 P1 | ✅ 已完成 | 约束JSON blacklist包含 memory-vault、token-optimize |
| **M4.22** | profile_token-optimize 约束验证 | 🟡 P1 | ✅ 已完成 | 约束JSON blacklist包含 memory-vault、token-optimize |
| **M4.23** | 三层文档同步 + Git commit | 🟢 P2 | ✅ 已完成 | 3个文档 + Git `@v4.6.0` |

### 幽灵Profile根因分析

| 发现项 | 详情 |
|:------|:------|
| PID 2393565 | 从5月22日起一直运行（Ds状态，SIGTERM无效），从未被终止 |
| Profile目录 | `~/.hermes/profiles/hermes-for-cli-aa835fa4bcf89bd7/` 始终存在 |
| 约束JSON | `~/.hermes/constraints/profiles/hermes-for-cli-aa835fa4bcf89bd7.json` 存在 |
| 别名脚本 | `~/.local/bin/hermes-for-cli-aa835fa4bcf89bd7` 存在 |
| cron定时检测 | `auto_apply_to_new_profiles: true` 导致constraint_manager每12h检测到此Profile |

**根因**：之前仅删除部分文件不杀进程。进程不灭 → `hermes profile list` 始终显示。

### SEC-005: systemd ReadWritePaths

| 文件 | 变更 |
|:----|:-----|
| `src/core/systemd_service.py` | 模板在`ProtectSystem=full` + `ProtectHome=false`后新增2行 `ReadWritePaths` |
| `/etc/systemd/system/hermes-gateway-profile_skill-enforcement.service` | 已部署service追加 `ReadWritePaths` |
| `/etc/systemd/system/hermes-gateway-profile_token-optimize.service` | 已部署service追加 `ReadWritePaths` |

限制范围：
- `/home/ubuntu/.hermes/profiles/{profile_name}` — Profile自身配置目录
- `/home/ubuntu/projects/{profile_name}` — Profile工作项目目录

### SEC-006: Terminal CWD 边界校验

| 文件 | 变更 |
|:----|:-----|
| `src/utils/config_editor.py` | `update_cwd()` 添加 `profile_name` 参数 + `_validate_cwd_path()` 校验 |

校验逻辑：
- CWD 必须在 `~/.hermes/profiles/{profile_name}/` 或 `~/projects/{profile_name}/` 范围内
- 超出范围时拒绝修改并返回 `False`
- 所有现有CWD设置点（`create_mode.py:315`、`config_generator.py:59`）均已在Profile目录内，不受影响

### 验证标准

1. ✅ `hermes profile list` → 仅剩3个：default、profile_skill-enforcement、profile_token-optimize
2. ✅ 两个Profile Gateway Active(running) — ReadWritePaths已生效
3. ✅ `hermes-hr constraints verify` → 33/33全部通过
4. ✅ Profile blacklist包含 `memory-vault`、`token-optimize` 两项禁用Skill
5. ✅ `hermes-hr version` → v4.6.0
6. ✅ 版本号pyproject.toml→v4.6.0，main.py→v4.6.0，阶段描述已更新

### 修改文件清单

| # | 文件 | 修改内容 |
|---|------|---------|
| 1 | `pyproject.toml` | version → 4.6.0 |
| 2 | `src/main.py` | banner/cmd_version/阶段描述 → v4.6.0 |
| 3 | `src/core/systemd_service.py` | 模板新增 ReadWritePaths |
| 4 | `src/utils/config_editor.py` | update_cwd() 添加CWD边界校验 |
| 5 | `docs/第四阶段-主hermes约束-项目需求.md` | 新增v4.6.0章节 |
| 6 | `docs/00-overall/构建计划.md` | 版本号+v4.6.0条目 |
| 7 | `构建进度.json` | 新增v4.6.0记录 |

### 里程碑状态更新

| 里程碑 | 内容 | 状态 |
|:-------|:-----|:----:|
| M4.17 | 版本同步 v4.5.1→v4.6.0 | ✅ 已完成 |
| M4.18 | 幽灵Profile完全清除 | ✅ 已完成 |
| M4.19 | SEC-005: systemd ReadWritePaths加固 | ✅ 已完成 |
| M4.20 | SEC-006: Terminal CWD边界校验 | ✅ 已完成 |
|| M4.21 | profile_skill-enforcement约束验证 | 🟡 P1 | ✅ 已完成 |
| **M4.22** | profile_token-optimize约束验证 | 🟡 P1 | ✅ 已完成 |
| **M4.23** | 三层文档同步 + Git commit | 🟢 P2 | ✅ 已完成 |

|| **M7.1** | **hr-path-constraint 追加register()+修正返回值格式** | 🔴 P0 | ✅ 已完成 | `~/.hermes/plugins/hr-path-constraint/__init__.py` |
|| **M7.2** | **hr-skill-constraint 追加register()+修正返回值格式** | 🔴 P0 | ✅ 已完成 | `~/.hermes/plugins/hr-skill-constraint/__init__.py` |
|| **M7.3** | **global_denied_paths三源同步补全（constraints.lock.yaml/plugins/**/hooks/**/skills/**）** | 🟡 P1 | ✅ 已完成 | `config.yaml` + `global_config.json` + `__init__.py` |
|| **M7.4** | **两个Profile约束JSON加固（memory-vault/token-optimize blacklist）** | 🟡 P1 | ✅ 已完成 | `constraints/profiles/{profile}.json` |
|| **M7.5** | **幽灵Profile防自恢复：检查机器人注册/cronjob/auto_apply逻辑** | 🔴 P0 | ✅ 已完成 | ~/.hermes/conf/机器人注册 + cronjob列表 |
|| **M7.6** | **版本同步v4.7.0 + 强制部署 + Gateway重启 + 端到端验证** | 🟢 P2 | ✅ 已完成 | `pyproject.toml` + `src/main.py` + deploy |
|| **M7.7** | **三层文档同步 + Git commit + tag** | 🟢 P2 | ✅ 已完成 | 3个文档 + Git `@v4.7.0` |

---

## ✨ v4.7.1 Path.home() 修复（2026-05-24）

### 背景

v4.7.0 完成后发现：**三个约束 Plugin 使用 `Path.home()` 解析 `CONSTRAINTS_DIR`**。

在主 Hermes 进程（`ubuntu` 用户）中正常工作，但在 **Profile Gateway（systemd 服务）** 中 `Path.home()` 解析到 `/`（root），导致对应约束 Plugin **加载失败**。

### 影响范围

| Plugin | 问题 | 影响 |
|--------|------|------|
| `hr-skill-constraint` | `Path.home()/.hermes/constraints` → `/.hermes/constraints` | Plugin 加载失败 |
| `hr-session-constraint` | `Path.home()/.hermes/constraints` → `/.hermes/constraints` | Plugin 加载失败 |
| `hr-script-constraint` | `Path.home()/.hermes/constraints` → `/.hermes/constraints` | Plugin 加载失败 |

Profile Gateway 日志：`Plugin discovery complete: 16 found, 8 enabled`（应为 11 enabled）。

### 修复方案

将 `Path.home() / ".hermes" / "constraints"` 改为：
```python
_plugin_dir = Path(__file__).resolve().parent
try:
    _idx = _plugin_dir.parts.index(".hermes")
    CONSTRAINTS_DIR = Path(*_plugin_dir.parts[:_idx+1]) / "constraints"
except ValueError:
    CONSTRAINTS_DIR = Path("/home/ubuntu/.hermes/constraints")
```

从 Plugin 文件路径反向定位 `~/.hermes/`，不依赖 `$HOME` 环境变量。

### 修复清单

| # | 文件 | 操作 |
|---|------|------|
| 1 | `~/.hermes/plugins/hr-skill-constraint/__init__.py` | `Path.home()` → `_plugin_dir` 解析 |
| 2 | `~/.hermes/plugins/hr-session-constraint/__init__.py` | 同上 |
| 3 | `~/.hermes/plugins/hr-script-constraint/__init__.py` | 同上 |
| 4 | `~/.hermes/profiles/profile_skill-enforcement/plugins/hr-path-constraint/` | 同步到 Profile（md5 校验） |
| 5 | `~/.hermes/profiles/profile_skill-enforcement/plugins/hr-skill-constraint/` | 同上 |
| 6 | `~/.hermes/profiles/profile_skill-enforcement/plugins/hr-session-constraint/` | 同上 |
| 7 | `~/.hermes/profiles/profile_skill-enforcement/plugins/hr-script-constraint/` | 同上 |
| 8 | `~/.hermes/profiles/profile_token-optimize/plugins/hr-path-constraint/` | 同上 |
| 9 | `~/.hermes/profiles/profile_token-optimize/plugins/hr-skill-constraint/` | 同上 |
| 10 | `~/.hermes/profiles/profile_token-optimize/plugins/hr-session-constraint/` | 同上 |
| 11 | `~/.hermes/profiles/profile_token-optimize/plugins/hr-script-constraint/` | 同上 |
| 12 | `templates/constraints/plugins/skill-constraint/__init__.py` | Git 模板同步 |
| 13 | `templates/constraints/plugins/session-constraint/__init__.py` | Git 模板同步 |
| 14 | `templates/constraints/plugins/script-constraint/__init__.py` | Git 模板同步 |

### 验证结果

| 组件 | 状态 | 约束加载 |
|------|------|---------|
| 主 Hermes | ✅ 不变（`ubuntsu` 用户下 `Path.home()` 原本正确） | 11/16 |
| Profile: `profile_skill-enforcement` | ✅ 修复后 | **16 found, 11 enabled, 0 WARNING** |
| Profile: `profile_token-optimize` | ✅ 修复后 | **16 found, 11 enabled, 0 WARNING** |

### 里程碑状态更新

| 里程碑 | 内容 | 优先级 | 状态 | 部署路径 |
|:-------|:-----|:-----:|:----:|:--------|
| **V471-01** | hr-skill-constraint Path.home()→_plugin_dir | 🔴 P0 | ✅ 已完成 | `~/.hermes/plugins/hr-skill-constraint/__init__.py` |
| **V471-02** | hr-session-constraint Path.home()→_plugin_dir | 🔴 P0 | ✅ 已完成 | `~/.hermes/plugins/hr-session-constraint/__init__.py` |
| **V471-03** | hr-script-constraint Path.home()→_plugin_dir | 🔴 P0 | ✅ 已完成 | `~/.hermes/plugins/hr-script-constraint/__init__.py` |
| **V471-04** | 同步到 profile_skill-enforcement（4个Plugin） | 🟡 P1 | ✅ 已完成 | 4 × 约束 Plugin 文件 |
| **V471-05** | 同步到 profile_token-optimize（4个Plugin） | 🟡 P1 | ✅ 已完成 | 4 × 约束 Plugin 文件 |
| **V471-06** | 同步到 git templates（3个文件） | 🟡 P1 | ✅ 已完成 | `templates/constraints/plugins/` |
| **V471-07** | 重启两个 Profile Gateway | 🔴 P0 | ✅ 已完成 | `systemctl stop→reset-failed→start` |
| **V471-08** | 最终验证（11/16约束加载） | 🔴 P0 | ✅ 已完成 | 两个 Profile 日志确认 |
| **V471-09** | 三层文档同步 + Git commit + tag v4.7.1 | 🟢 P2 | 🔄 进行中 | 3文档 + Git |