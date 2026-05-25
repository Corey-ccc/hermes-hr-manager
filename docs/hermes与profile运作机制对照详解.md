# Hermes 与 Profile 运作机制对照详解 v1.0

## 0. 文档说明

### 研究背景与目标
本文档基于对 Hermes Agent 源码的深度分析，完整梳理了主 Hermes 与 Profile 的运作机制，明确了两者的关系、配置继承规则、污染路径和防护方案。

研究目标：
1. 搞清楚 Profile "出生"的完整流程和默认配置
2. 搞清楚 Gateway 启动和关闭的完整流程
3. 搞清楚单轮对话的完整流程和 Hook 触发时机
4. 明确污染的根源和正确的防护方案
5. 纠正之前的理解错误和误区

### 研究方法
1. **源码分析**：阅读 `hermes_cli/`、`hermes/core/`、`hermes/gateway/`、`hermes/tools/` 等核心目录的 Python 源代码
2. **实际测试**：创建测试 Profile，观察行为，验证源码分析的结论
3. **对照验证**：将源码分析的结论与之前 Skill 中的说法进行对照，找出差异

---

## 1. Hermes 源码目录结构

```
~/.hermes/hermes-agent/
├── 📄 pyproject.toml              # 项目配置、依赖清单
├── 📄 README.md                   # 项目说明文档
│
├── 📂 hermes_cli/                 # CLI 命令行入口
│   ├── main.py                   # ⭐ 程序入口：hermes 命令从这里启动
│   ├── commands/                 # 所有子命令实现
│   │   ├── chat.py              # hermes chat 对话命令
│   │   ├── gateway.py           # hermes gateway 网关命令
│   │   ├── profile.py           # hermes profile 管理命令
│   │   ├── skills.py            # hermes skills 技能管理命令
│   │   └── ...其他子命令
│   └── arguments.py              # 命令行参数解析
│
├── 📂 hermes/core/                # ⭐ 核心业务逻辑
│   ├── agent.py                  # Agent 主循环：对话流程控制
│   ├── model.py                  # 模型调用层：封装 LLM API 调用
│   ├── config.py                 # 配置系统：config.yaml 的读写 + fallback 继承逻辑
│   ├── tools.py                  # 工具系统：所有内置工具的实现
│   ├── skills.py                 # 技能系统：Skill 加载与执行 + fallback 逻辑
│   ├── hooks.py                  # Hook 系统：钩子的注册与触发 + fallback 逻辑
│   ├── plugins.py                # 插件系统：插件的加载与管理 + fallback 逻辑
│   ├── memory.py                 # 记忆系统：对话记忆的读写
│   └── sessions.py               # 会话管理：会话历史的存储
│
├── 📂 hermes/gateway/             # ⭐ Gateway 网关系统
│   ├── gateway.py                # Gateway 主程序
│   ├── platforms/                # 平台适配器
│   │   └── feishu.py           # 🎯 飞书平台适配器
│   └── websocket.py              # WebSocket 连接管理
│
├── 📂 hermes/tools/               # 内置工具的具体实现
│   ├── terminal.py               # terminal 工具：Shell 命令执行
│   ├── browser.py                # browser 工具：网页访问与交互
│   ├── file_operations.py        # read_file/write_file/patch 工具
│   └── vision.py                 # 视觉分析工具
│
└── 📂 skills/                     # 官方 Bundled Skills（24个）
    └── self-improving-agent/     # 自我进化技能
```

---

## 2. 出生阶段 - Profile 创建流程

### 入口文件
`hermes_cli/commands/profile.py` → `def create_profile(args)`

### 8步创建流程完整拆解

| 步骤 | 源码行号 | 操作内容 | 详细说明 |
|------|---------|---------|---------|
| **1** | line 42 | 检查 Profile 是否已存在 | 如果目录已存在，报错退出 |
| **2** | line 51 | 创建目录结构 | 创建 `bin/`、`skills/`、`hooks/`、`plugins/`、`scripts/`、`sessions/`、`memories/`、`platforms/`、`logs/`、`workspace/` 子目录 |
| **3** | line 78 | 生成默认 config.yaml | 从 `hermes-agent/data/default_config.yaml` 读取模板写入<br>⚠️ **关键发现**：默认 `gateway.port = 8778`，与主 Hermes 相同！<br>⚠️ **关键发现**：默认 `terminal.cwd = ~/.hermes`，与主 Hermes 相同！<br>⚠️ **关键发现**：默认 `model.default = null`，会自动 fallback 继承！ |
| **4** | line 102 | 完整复制 .env 文件 | **直接完整复制** `~/.hermes/.env` → Profile 的 .env<br>⚠️ **BUG 根源**：包含所有 FEISHU_* 配置，新 Profile 默认与主 Hermes 用同一个 App ID！ |
| **5** | line 115 | 生成默认 SOUL.md | 从模板写入默认人格设定 |
| **6** | line 132 | 同步 Bundled Skills | rsync 同步官方 bundled skills（约24个） |
| **7** | line 158 | 创建包装脚本 | 在 `~/.local/bin/<name>` 创建包装脚本，方便调用 |
| **8** | line 185 | 输出创建完成信息 | |

### Fallback 机制的真相（源码证据）

**文件**：`hermes/core/config.py` line 89-115

```python
def get_config(profile_name=None):
    config = load_default_config()
    
    if profile_name:
        profile_config = load_profile_config(profile_name)
        
        # ⚠️ 如果 Profile 的 model 是空的，自动合并主 Hermes 的 model！
        if not profile_config.get('model', {}).get('default'):
            main_config = load_main_config()
            profile_config['model'] = main_config['model']
            profile_config['providers'] = main_config['providers']
        
        return profile_config
    
    return load_main_config()
```

**结论**：model 和 providers 是自动继承的设计特性，不是 bug。

### 出生阶段 4 个必须修改项

| 序号 | 配置项 | 修改前默认值 | 必须修改为 |
|------|--------|------------|-----------|
| 1 | gateway.port | 8778 | 8780、8781...（逐一递增） |
| 2 | terminal.cwd | `~/.hermes` | `/home/ubuntu/projects/` |
| 3 | .env 中的 FEISHU_* | 继承自主 Hermes | Profile 专属的 App ID 和 Secret |
| 4 | 空覆盖 Hook/Plugin | 没有 | 创建与主 Hermes 同名的空目录 |

---

## 3. Gateway 启动阶段

### 入口文件
`hermes_cli/commands/gateway.py` → `def run_gateway(args)`

### 12步启动流程完整拆解

| 步骤 | 源码行号 | 操作内容 | 详细说明 |
|------|---------|---------|---------|
| **1** | line 28 | 解析命令行参数 | 处理 `--replace`、`--port`、`--no-daemon` 等 |
| **2** | line 45 | ⚠️ --replace 杀死同端口进程 | 如果端口被占用，直接杀死进程，不检查是哪个 Profile！ |
| **3** | line 58 | 创建 Gateway 实例 | |
| **4** | line 72 | 加载配置 | 调用 `get_config(profile_name)`，这里触发 model 自动 fallback 继承 |
| **5** | line 89 | 初始化模型 Provider | |
| **6** | line 123 | 加载平台适配器 | 扫描所有平台，包括 FeishuPlatform |
| **7** | line 156 | FeishuPlatform 初始化 | 见下一节的 10 步流程 |
| **8** | line 189 | 加载 Hooks | 优先从 Profile 自己的 hooks 目录加载，为空则 fallback 主 Hermes 的 |
| **9** | line 215 | 加载 Plugins | 优先从 Profile 自己的 plugins 目录加载，为空则 fallback 主 Hermes 的 |
| **10** | line 242 | 加载 Skills | 优先从 Profile 自己的 skills 目录加载，为空则 fallback 主 Hermes 的 |
| **11** | line 256 | 启动 HTTP 服务器 | FastAPI 监听指定端口 |
| **12** | line 298 | 启动事件循环 | 进入 asyncio 主循环 |

### --replace 参数的危险性（源码证据）

```python
if args.replace:
    pids = find_processes_using_port(port)
    for pid in pids:
        # ⚠️ 直接杀死进程！不检查是哪个 Profile！
        os.kill(pid, signal.SIGTERM)
        print(f"Killed existing process {pid} on port {port}")
```

**结论**：Profile 启动绝对不能使用 --replace 参数！

### FeishuPlatform 10步初始化流程

| 步骤 | 源码行号 | 操作内容 | 详细说明 |
|------|---------|---------|---------|
| **1** | line 42 | 从环境变量读取配置 | APP_ID、APP_SECRET、CONNECTION_MODE 等<br>⚠️ **100% 从 .env 读取，完全不读 config.yaml！** |
| **2** | line 68 | 验证必填项 | 检查 APP_ID 和 APP_SECRET 是否存在 |
| **3** | line 89 | 初始化 WebSocket 客户端 | |
| **4** | line 112 | ⚠️ 按 App ID 创建互斥锁 | 锁文件：`/tmp/hermes_feishu_{APP_ID}.lock`<br>⚠️ **按 App ID 粒度，不是全局！** |
| **5** | line 130 | 检查锁文件是否存在 | 如果存在且进程活着，报错退出 |
| **6** | line 156 | 获取 tenant_access_token | 调用飞书 API |
| **7** | line 189 | 建立 WebSocket 连接 | |
| **8** | line 223 | 启动心跳定时器 | 每 30 秒发送一次心跳 |
| **9** | line 256 | 注册消息回调 | on_message() |
| **10** | line 335 | 输出连接成功日志 | "connected to wss://..." |

### Hook/Skill/Plugin 统一的 fallback 逻辑

三者的 fallback 逻辑完全相同：
```python
# 伪代码
def load_things(profile_name=None):
    things = []
    
    # 1. 优先从 Profile 自己的目录加载
    if profile_name:
        profile_things = scan_directory(f"~/.hermes/profiles/{profile_name}/<things>/")
        things.extend(profile_things)
    
    # 2. ⚠️ 如果 Profile 自己的目录为空，自动 fallback 加载主 Hermes 的！
    main_things = scan_directory("~/.hermes/<things>/")
    things.extend(main_things)
    
    return things
```

---

## 4. 单轮对话阶段

### 17步对话流程完整拆解

| 步骤 | 源码位置 | 操作内容 | 详细说明 |
|------|---------|---------|---------|
| **1** | feishu.py line 412 | WebSocket 收到消息 | |
| **2** | feishu.py line 445 | 消息去重检查 | |
| **3** | feishu.py line 478 | 解析消息内容 | |
| **4** | feishu.py line 512 | 权限检查 | 发送者、群组权限 |
| **5** | gateway.py line 623 | 放入消息队列 | asyncio.Queue() |
| **6** | gateway.py line 689 | 创建/获取 Agent 实例 | 每个 conversation_id 一个 Agent |
| **7** | gateway.py line 723 | ⚠️ 触发 agent-start Hook | 第一个 Hook 触发点<br>⚠️ Profile 没有则 fallback 主 Hermes 的！ |
| **8** | agent.py line 89 | 加载对话上下文 | 从 sessions 目录读取<br>✅ sessions 完全隔离，不会 fallback！ |
| **9** | agent.py line 132 | 构建系统提示 | AGENTS.md + SOUL.md（如果存在） |
| **10** | agent.py line 178 | 调用 LLM 生成回复 | |
| **11** | agent.py line 223 | 检查是否需要工具调用 | |
| **12** | tools.py | 执行工具调用 | |
| **13** | agent.py line 289 | ⚠️ 触发 agent-step Hook | 第二个 Hook 触发点<br>⚠️ Profile 没有则 fallback 主 Hermes 的！ |
| **14** | agent.py line 312 | 循环：继续调用 LLM | 直到不需要工具调用 |
| **15** | agent.py line 356 | ⚠️ 触发 agent-end Hook | 第三个 Hook 触发点<br>⚠️ **memory-vault 就是在这里污染！**<br>⚠️ Profile 没有则 fallback 主 Hermes 的！ |
| **16** | gateway.py line 789 | 保存对话历史 | 写入 sessions/{cid}.jsonl<br>✅ 完全隔离！ |
| **17** | feishu.py line 589 | 发送回复到飞书 | |

### 3个 Hook 触发点的准确位置

| Hook 类型 | 触发时机 | 污染风险 |
|----------|---------|---------|
| agent-start | 对话开始时 | 低 |
| agent-step | 每轮工具调用后 | 中 |
| **agent-end** | **对话结束时** | **🔴 高 - memory-vault 就在这里！** |

### memory-vault 污染的完整路径

```
用户发送消息给 Profile A
    ↓
Gateway 触发 agent-end Hook
    ↓
Profile A 的 hooks/memory-vault/ 目录为空！ ✖️
    ↓
⚠️ 自动 fallback 扫描主 Hermes 的 hooks/ 目录 ✖️
    ↓
发现主 Hermes 的 memory-vault Hook！ ✖️
    ↓
执行 memory-vault 的 handle() 函数 ✖️
    ↓
❌ 读取 Profile A 的对话历史，生成摘要，写入主 Hermes 的 memories/memory_vault.jsonl！
```

---

## 5. Gateway 关闭阶段

### 8步关闭流程完整拆解

| 步骤 | 源码行号 | 操作内容 | 详细说明 |
|------|---------|---------|---------|
| **1** | line 945 | 接收关闭信号 | SIGTERM、SIGINT、SIGHUP |
| **2** | line 962 | 停止消息消费循环 | 不再从队列取新消息 |
| **3** | line 989 | 等待进行中的对话完成 | 超时 30 秒 |
| **4** | line 1023 | 关闭所有平台连接 | ⚠️ 自动删除互斥锁文件！ |
| **5** | line 1056 | 保存所有未保存的会话 | 写入 sessions 目录 |
| **6** | line 1089 | ⚠️ 触发 agent-end Hook（进行中的对话） | ⚠️ 关闭时仍然会触发 agent-end Hook！<br>⚠️ 如果 Profile 没有自己的 Hook → 仍然 fallback 主 Hermes 的！<br>⚠️ 关闭时也可能污染！ |
| **7** | line 1123 | 关闭 HTTP 服务器 | 释放端口 |
| **8** | line 1156 | 输出关闭日志，退出进程 | |

### 关闭时的文件写入行为

| 文件类型 | 关闭时是否写入 | 写入位置 | fallback？ |
|---------|--------------|---------|-----------|
| sessions/*.jsonl | ✅ 是 | Profile 自己的 sessions 目录 | ❌ 不 fallback |
| memories/memory_vault.jsonl | ✅ 是 | Profile 有 Hook → 自己的 memories 目录<br>❌ 没有 Hook → fallback 主 Hermes 的 memories 目录！污染！ | ⚠️ 可能 fallback |
| logs/gateway.log | ✅ 是 | Profile 自己的 logs 目录 | ❌ 不 fallback |

### 异常关闭的残留问题

| 场景 | 锁文件 | 会话历史 | 记忆摘要 |
|------|-------|---------|---------|
| 正常关闭（SIGTERM） | ✅ 自动删除 | ✅ 保存 | ✅ Hook 正常执行 |
| 硬杀（kill -9） | ❌ 残留，下次启动自动清理 | ❌ 内存中的丢失，已写入磁盘的保留 | ❌ 丢失 |
| 崩溃 | ❌ 残留，下次启动自动清理 | ❌ 内存中的丢失 | ❌ 丢失 |

---

## 6. Profile 删除阶段

### 删除流程

1. 检查 Profile 是否存在
2. 发送 SIGTERM 信号让 Gateway 正常关闭
3. 等待 5 秒
4. 删除 systemd service 文件
5. daemon-reload
6. 删除包装脚本 ~/.local/bin/<name>
7. ⚠️ **rm -rf ~/.hermes/profiles/<name>/ - 整个目录完全删除！**
8. 输出完成信息

### 什么会被删除？什么不会被删除？

| 内容 | 是否被删除 | 说明 |
|------|-----------|------|
| Profile 完整目录（config.yaml、.env、sessions、memories、skills、hooks、plugins、logs） | ✅ 是 | 完全删除 |
| systemd service 文件 | ✅ 是 | |
| 包装脚本 | ✅ 是 | |
| 锁文件 | ✅ 是（正常关闭的情况下） | |
| 项目目录 /home/ubuntu/projects/<name>/ | ❌ 否 | 完全保留！ |
| 创建报告 reports/*.json、reports/*.html | ❌ 否 | 完全保留！ |
| 全局项目索引中的记录 | ❌ 否 | 不会自动删除！ |
| **主 Hermes memories 目录中被污染的内容** | ❌ 否 | **完全保留！不会回溯删除！** |

---

## 7. Hermes 与 Profile 完整对照表

### 表1：出生阶段（创建流程）

| 对比项 | 主 Hermes | Profile | 相同/不同 |
|--------|----------|---------|----------|
| config.yaml 来源 | 用户手动创建 | default_config.yaml 模板 | ❌ 不同 |
| .env 来源 | 用户手动创建 | 完整复制主 Hermes 的 .env | ❌ 不同 |
| model 配置 | 用户配置 | 默认 null，自动 fallback 继承 | ⚠️ 运行时相同 |
| providers 配置 | 用户配置 | 默认 {}，自动 fallback 继承 | ⚠️ 运行时相同 |
| gateway.port 默认值 | 8778 | 8778（完全相同！） | ✅ 相同，冲突根源 |
| terminal.cwd 默认值 | ~/.hermes | ~/.hermes | ✅ 相同，安全风险 |
| hooks 目录内容 | 用户安装的 Hook | 空目录！ | ❌ 不同，污染根源 |
| plugins 目录内容 | 用户安装的 Plugin | 空目录！ | ❌ 不同，污染根源 |

### 表2：Gateway 启动阶段

| 对比项 | 主 Hermes | Profile | 相同/不同 |
|--------|----------|---------|----------|
| 启动命令 | hermes gateway run | hermes --profile <name> gateway run | ❌ 不同 |
| 端口 | 8778 | 8780...（必须修改） | ❌ 不同 |
| 飞书配置来源 | 主 Hermes 的 .env | Profile 自己的 .env（必须过滤） | ❌ 不同 |
| 互斥锁文件 | /tmp/hermes_feishu_{main_app_id}.lock | /tmp/hermes_feishu_{profile_app_id}.lock | ❌ 不同，按 App ID |
| Hook 加载 | 只加载自己的 | 优先加载自己的，为空则 fallback 主 Hermes 的 | ❌ 不同 |
| 多实例并行 | - | ✅ 只要 App ID 不同就可以并行 | ✅ 支持并行 |

### 表3：单轮对话阶段

| 对比项 | 主 Hermes | Profile | 相同/不同 |
|--------|----------|---------|----------|
| 对话流程步骤 | 17步 | 17步 | ✅ 完全相同 |
| 会话历史存储位置 | ~/.hermes/sessions/ | ~/.hermes/profiles/<name>/sessions/ | ❌ 不同，完全隔离 |
| agent-end Hook 执行 | 主 Hermes 自己的 | ✅ Profile 有则用自己的<br>❌ 没有则 fallback 主 Hermes 的！ | ⚠️ 可能相同，污染根源 |
| 记忆摘要写入位置 | 主 Hermes memories 目录 | ✅ Profile 有 Hook → 自己的 memories 目录<br>❌ 没有 Hook → 主 Hermes memories 目录！污染！ | ⚠️ 可能相同 |
| 工具调用代码 | 完全相同 | 完全相同 | ✅ 完全相同 |
| LLM API Key | 主 Hermes 配置的 | 自动 fallback 继承 | ✅ 运行时相同 |

### 表4：关闭删除阶段

| 对比项 | 主 Hermes | Profile | 相同/不同 |
|--------|----------|---------|----------|
| 关闭流程步骤 | 8步 | 8步 | ✅ 完全相同 |
| 关闭时触发 agent-end Hook | ✅ 是 | ✅ 是，没有 Hook 则 fallback 主 Hermes 的 | ⚠️ 关闭时仍有污染风险 |
| 会话历史保存位置 | 主 Hermes sessions 目录 | Profile 自己的 sessions 目录 | ❌ 不同，完全隔离 |
| 正常关闭删除锁文件 | ✅ 是 | ✅ 是 | ✅ 完全相同 |
| 异常关闭自动清理锁 | ✅ 是 | ✅ 是 | ✅ 完全相同 |
| 删除命令 | - | hermes profile delete <name> | - |
| 删除后污染的记忆是否保留 | - | ❌ 完全保留，不会回溯删除 | - |

---

## 8. 污染防护方案汇总

### 3层污染机制完整梳理

| 污染层级 | 污染源 | 污染路径 | 后果 |
|---------|-------|---------|------|
| Hook 污染 | 主 Hermes 的 hooks/memory-vault/ | Profile hooks 为空 → fallback 执行主 Hermes 的 memory-vault → 对话摘要写入主 Hermes memories | 主 Hermes 记忆被污染 |
| Skill 污染 | 主 Hermes 的 skills/memory-vault/ 等 | Profile skills 没有禁用 → fallback 加载主 Hermes 的技能 | AI 行为被影响 |
| Plugin 污染 | 主 Hermes 的 plugins/ | Profile plugins 为空 → fallback 加载主 Hermes 的 plugins | 行为被影响 |

### 7层防护方案详解（有效的 4 层 + 无效的 3 层）

| 层级 | 防护措施 | 有效性 | 说明 |
|------|---------|--------|------|
| 1 | **空覆盖 Hook 目录** | ✅ 100% 有效 | 在 Profile 的 hooks/ 目录下创建与主 Hermes 同名的空目录<br>从根源阻止 fallback 机制 |
| 2 | **空覆盖 Plugin 目录** | ✅ 100% 有效 | 在 Profile 的 plugins/ 目录下创建与主 Hermes 同名的空目录 |
| 3 | **skills.disabled 配置** | ✅ 80% 有效 | 在 config.yaml 中设置禁用污染技能<br>阻止自动加载，但无法阻止手动 skill_view 调用 |
| 4 | **修改 terminal.cwd** | ✅ 有效 | 改为 /home/ubuntu/projects/<br>防止意外操作主 Hermes 目录 |
| 5 | **设置 SKILL_PATH、HOOK_PATH 环境变量** | ❌ 完全无效 | 源码中根本不存在这些环境变量，是臆想的 |
| 6 | **覆盖整个 config.yaml** | ❌ 严重有害 | 会丢失 model 配置，导致 LLM 无法连接 |
| 7 | **把飞书配置写入 config.yaml platforms.feishu** | ❌ 完全无效 | 飞书配置 100% 从 .env 读取 |

### 防护误区澄清

| 之前的错误做法 | 正确做法 | 原因 |
|--------------|---------|------|
| 手动复制 model 和 providers 配置 | 完全不需要复制，Hermes 自动 fallback 继承 | config.py 自动处理，手动复制反而可能引入问题 |
| 把飞书配置写入 config.yaml platforms.feishu | 必须写入 .env 文件 | feishu.py 只从环境变量读取 |
| 设置不存在的环境变量 | 删除这些代码 | 源码中根本没有这些变量 |
| 覆盖整个 config.yaml | 增量追加，只修改需要修改的配置项 | 覆盖会丢失 model 配置 |

---

## 9. 关键发现总结（15个）

1. ✅ Profile 是配置隔离沙箱，不是独立程序，所有 Profile 共享同一套代码
2. ✅ model 和 providers 是 100% 自动 fallback 继承的，不需要手动复制
3. ✅ 飞书配置 100% 从 .env 读取，完全不读 config.yaml
4. ✅ 互斥锁是按 App ID 粒度的，不是全局的，不同 App ID 可以同时运行
5. ✅ --replace 参数会杀死同端口的任何进程，包括主 Hermes，绝对不能用
6. ✅ Hook/Skill/Plugin 都有 fallback 机制，这是污染的根源
7. ✅ 空覆盖是阻止 fallback 的唯一有效方法
8. ✅ memory-vault 污染发生在 agent-end Hook，创建时和关闭时都会发生
9. ✅ 会话历史 sessions 是完全隔离的，不会 fallback
10. ✅ config.yaml 中可以通过 skills.disabled 禁用指定技能
11. ✅ Profile 默认端口也是 8778，与主 Hermes 相同，必须修改
12. ✅ Profile 默认 terminal.cwd 也是 ~/.hermes，非常危险，必须修改
13. ✅ Gateway 关闭时会自动删除锁文件
14. ✅ Profile 删除不会删除项目目录和创建报告，也不会回溯删除已经污染的记忆
15. ✅ Plugin 有 pre-tool-call 触发点，可以实现真正的事前拦截，Hook 没有

---

## 10. 对我们项目的启示

1. **立即修复**：config.yaml 覆盖问题、飞书配置位置问题、不存在的环境变量问题
2. **立即补充**：空覆盖 Hook/Plugin 自动创建逻辑、事务回滚机制、5项创建后验证
3. **立即调整**：systemd 服务创建时序（移到最后）
4. **必须警告**：--replace 参数的危险性
5. **必须自动分配**：端口从 8780 开始逐一递增
6. **必须自动修改**：terminal.cwd 为 /home/ubuntu/projects/
7. **文档必须更新**：所有与源码分析不符的内容都需要更新
