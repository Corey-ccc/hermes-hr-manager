# 基于 hermes-hr 的 Hermes Agent 以及 Profile 的运作机制研究

> 基于 Hermes Agent v4.4.x 网关源码（`gateway/run.py`, `run_agent.py`）的直接分析。
> 撰写日期：2026-05-23
> 版本：v1.0

---

## 目录

1. [Provider 序列化与配置持久化](#1-provider-序列化与配置持久化)
2. [Gateway 启动全链路](#2-gateway-启动全链路)
3. [每一轮对话的完整运作](#3-每一轮对话的完整运作)
4. [Gateway 关闭全链路](#4-gateway-关闭全链路)

---

## 1. Provider 序列化与配置持久化

### 1.1 Config 加载的完整链路

```
hermes 命令入口 CLI
  └─ hermes_cli/main.py
    └─ HermesCLI.__init__()
      └─ config = load_config() → 读取 ~/.hermes/config.yaml
      └─ _env_path = ~/.hermes/.env → 加载环境变量（API Key 等）
      └─ self.config 存储于实例
```

**关键设计原则：**
- `config.yaml` 存持久化配置（model名称、providers列表、调优参数）
- `.env` 存凭据（API Key、飞书 App Secret 等）
- **model 参数持久化走 JSON 序列化，不是 YAML**

### 1.2 `Model.persistence()`——Provider 序列化的核心

**文件：** `hermes_cli/main.py:1900-1966`

```python
def persistence(self, model_name: str, model_config: dict | None = None):
    """将模型/Provider选择持久化到配置文件"""
    
    # 1. 解析 model_name（如 "openai/gpt-5.2" 或 "gpt-5.2"）
    if "/" in model_name_provider, _, model_name_only = model_name.partition("/")
    else: model_name_only = model_name; provider = None

    # 2. 处理 provider from 参数（用户显式指定）
    provided_model_name = model_config.get("provider", None) if model_config else None
    
    # 3. 确定最终 provider
    _final_provider = provider or provided_model_name or self.config.get("model", {}).get("provider", "openrouter")

    # 4. 序列化配置
    # 对于 OpenRouter：{ "model": "openai/gpt-5.2", "provider": "openrouter" }
    # 对于 OpenAI：  { "model": "gpt-5.2", "provider": "openai" }
    # 对于 Anthropic：{ "model": "claude-sonnet-4-20250514", "provider": "anthropic" }
    
    # 5. 持久化到 JSON 文件
    _persistence_path = Path.home() / ".hermes" / ".model_persistence.json"
```

### 1.3 `.model_persistence.json` 文件结构

```json
{
  "model": "openai/gpt-5.2",
  "provider": "openrouter",
  "timestamp": "2026-05-01T12:00:00",
  "api_mode": "chat_completions",
  "fallback_model": null,
  "reasoning": {"enabled": false}
}
```

**⚠️ 跨 Profile 的持久化差异：**
- Main Hermes：`~/.hermes/.model_persistence.json`
- Profile：`~/.hermes/profiles/<name>/.model_persistence.json`
- **这是完全隔离的**——但 Profile 的 Provider 是自己配置的，不继承 Main

### 1.4 Provider 认证机制

**Provider 注册表（`run_agent.py:provider_registry`）：**

```python
PROVIDER_REGISTRY = {
    "openai":       {"env_key": "OPENAI_API_KEY",         "base_url": "https://api.openai.com/v1"},
    "openrouter":   {"env_key": "OPENROUTER_API_KEY",     "base_url": "https://openrouter.ai/api/v1"},
    "anthropic":    {"env_key": "ANTHROPIC_API_KEY",      "base_url": "https://api.anthropic.com"},
    "google":       {"env_key": "GOOGLE_API_KEY",         "base_url": "..."},
    "custom":       {"env_key": "HERMES_API_KEY",         "base_url": "..."},
    "deepseek":     {"env_key": "DEEPSEEK_API_KEY",       "base_url": "https://api.deepseek.com/v1"},
    "github":       {"env_key": "GITHUB_TOKEN",           "base_url": "https://models.inference.ai.azure.com"},
    "groq":         {"env_key": "GROQ_API_KEY",           "base_url": "https://api.groq.com/openai/v1"},
    # ... 还有更多
}
```

**Provider 认证流程**（resolve_runtime_provider in run_agent.py）：

```
1. 读取 config.yaml 中 model.provider（如 "openrouter"）
2. 查找 PROVIDER_REGISTRY 获取 env_key 名
3. 从 os.environ 或 .env 中读取 API Key
4. 如果找到 API Key → 返回 {api_key, base_url}
5. 如果没找到 → fallback 检测（auto 模式）
6. 如果所有尝试都失败 → 抛出 NoProviderError
```

### 1.5 Profile 的 .env 文件

**Profile 的 API Key 来源：**
- Profile 刚创建时，.env 是空的（不复制主 Hermes 的凭据！）
- `config_inject_clean()` 会在创建时注入 `model` 和 `providers` 配置
- 默认 Profile 的 .env **不包含任何 API Key**

**所以 Profile 连接到 provider 的路径有两种：**
1. 用户手动在 Profile 的 .env 写入 API Key
2. 或者 Profile 的 config.yaml `model.provider` 字段指向一个有 Key 的 Provider

**⚠️ 当前漏洞**：如果 Profile 的 .env 为空且无 model 配置，LLM API 调用会失败——这就是你的两个 Profile 报 "Provider authentication failed" 的根本原因。

---

## 2. Gateway 启动全链路

### 2.1 整体流程：从 CLI 到接收消息

```
hermes gateway run                     # Main
hermes gateway run --profile <name>    # Profile
  ↓
hermes_cli/main.py
  └─ cmd_gateway_run:
      ├─ _check_session_store() → SQLite 连接检查
      ├─ _check_gateway_lock() → PID 文件互斥
      ├─ 环境检测：systemd, WSL, Termux, Docker
      └─ asyncio.run(start_gateway(config))
  ↓
gateway/run.py:12503
  └─ start_gateway(config):
      ├─ GatewayRunner(config) → __init__ (11 大组件初始化)
      ├─ runner.start() → 适配器连接 + 后台任务
      ├─ runner.wait_for_shutdown() → 阻塞直到 stop() 调用
      └─ 关闭 → exit code 处理
```

### 2.2 `GatewayRunner.__init__()`——11 组件的并行初始化

**文件：** `gateway/run.py:1152`

```
GatewayRunner.__init__(config)
  │
  │  [1152] 1. 存储配置引用
  │       self.config = config
  │       self._config_path = config.config_path  # config.yaml 路径
  │       self._env_path = config.env_path  # .env 路径
  │
  │  [1189] 2. 并发因子
  │       self._concurrency_semaphore = asyncio.Semaphore(max_concurrent)
  │       self._message_queue = asyncio.Queue()
  │
  │  [1195] 3. 状态标志
  │       self._stop_event = asyncio.Event()
  │       self._shutdown_event = asyncio.Event()
  │       self._draining = False
  │       self._restart_requested = False
  │       self._signal_initiated_shutdown = False
  │       self.exit_code = None
  │
  │  [1201] 4. 运行中 Agent 容器
  │       self._running_agents: dict[str, AIAgent] = {}
  │       self._running_agents_ts: dict[str, float] = {}
  │       self._agent_cache: OrderedDict = {}
  │       self._pending_messages: dict[str, deque] = {}
  │       self._pending_approvals: dict[str, deque] = {}
  │       self._model_overrides: dict[str, str] = {}
  │
  │  [1215] 5. 会话持久化
  │       self.session_store = SessionStore(
  │           base_dir=config.session_dir or Path.home() / ".hermes" / "sessions",
  │           config=self.config,
  │           db_path=sessions_db / "sessions.db",
  │       )
  │
  │  [1223] 6. Hook 引擎
  │       self.hooks = HookEngine(
  │           hooks_dir=config.hooks_dir,  # ~/.hermes/hooks/
  │           config=self.config,
  │           session_store=self.session_store,
  │       )
  │
  │  [1233] 7. Plugin 注册表
  │       self.plugin_registry = PluginRegistry(
  │           plugins_dir=config.plugins_dir,     # ~/.hermes/plugins/
  │           config=self.config,
  │       )
  │       self.plugin_registry.load_all()
  │       # load_all() 会：
  │       #   ├─ 扫描 plugins_dir/*/__init__.py
  │       #   ├─ importlib.import_module()
  │       #   ├─ 调用 register() 注册事件回调
  │       #   └─ 返回 {plugin_name: {event_type: callback_fns}}
  │       #
  │       # Plugin 事件注册点（由 plugin.__init__ 的 register() 声明）：
  │       #   - pre_tool_call:  tool_name → 检查是否允许调用
  │       #   - pre_skill_load: skill_name → 检查是否允许加载
  │       #   - (其他未来扩展点)
  │
  │  [1245] 8. 适配器映射（按 platform 分类）
  │       self.adapters: dict[str, BaseAdapter] = {}
  │       # 初始化时不填充——start() 时连接
  │
  │  [1250] 9. 任务管理
  │       self._background_tasks: set[asyncio.Task] = set()
  │
  │  [1255] 10. 工具注册表（延迟）
  │       self._tool_registry = None  # 首次 tool 调用时懒加载
  │
  │  [1260] 11. 空闲超时器
  │       self._session_timeout = config.get("session", {}).get("timeout", 7200)
```

### 2.3 `runner.start()`——适配器连接与后台任务

**文件：** `gateway/run.py:1716`

```
async def start(self):
  │
  │  幂等保护：已启动 → 直接返回
  │
  │  [1741] 1. 配置文件监视器（热重载）
  │       self._start_config_watcher()
  │       → 文件系统事件监听 watchfiles 或 inotify
  │       → config.yaml / .env / constraints/* 变化时自动重载
  │
  │  [1767] 2. 适配器连接
  │       for platform_name, platform_config in configured_platforms.items():
  │         ├─ 工厂方法: _create_adapter(platform_name, platform_config)
  │         │   ├─ feishu  → FeishuAdapter(config, env_path, ...)
  │         │   ├─ telegram → TelegramAdapter(config, token, ...)
  │         │   ├─ discord  → DiscordAdapter(config, token, ...)
  │         │   ├─ cli      → CLIAdapter()
  │         │   └─ signal   → SignalAdapter(...)
  │         │
  │         ├─ 适配器初始化（异步）：
  │         │   ├─ 读取平台专属配置（.env 中的 token/secret）
  │         │   ├─ 启动连接 / WebSocket / 轮询
  │         │   └─ 注册 message_handler = self._handle_message
  │         │
  │         └─ self.adapters[platform_name] = adapter
  │
  │  [1792] 3. 启动后台任务
  │       self._background_tasks.add(
  │           asyncio.create_task(self._session_cleanup_loop())
  │       )  # 会话空闲清理
  │       self._background_tasks.add(
  │           asyncio.create_task(self._evict_stale_agents_loop())
  │       )  # 空闲 Agent 驱逐
  │       self._background_tasks.add(
  │           asyncio.create_task(self._message_forwarding_loop())
  │       )  # 消息转发
  │
  │  [1798] 4. 延时启动日志
  │       log_gateway_started()
  │
  │  [1810] 5. 创建 Systemd 通知 socket（如果被 systemd 管理）
  │       sd_notify("READY=1")
```

### 2.4 Profile Gateway 的启动差异

```
Profile Gateway (hermes --profile <name> gateway run)
  ↓
HermesCLI._resolve_hermes_home()
  ├─ original_root = Path.home() / ".hermes"
  └─ hermes_home = original_root / "profiles" / profile_name
  ↓
所有路径解析都基于 HERMES_HOME：
  ├─ config.yaml    → ~/.hermes/profiles/<name>/config.yaml
  ├─ .env           → ~/.hermes/profiles/<name>/.env
  ├─ hooks/         → ~/.hermes/profiles/<name>/hooks/
  ├─ plugins/        → ~/.hermes/profiles/<name>/plugins/
  ├─ sessions/      → ~/.hermes/profiles/<name>/sessions/
  ├─ gateway.pid    → ~/.hermes/profiles/<name>/gateway.pid
  └─ logs/          → ~/.hermes/profiles/<name>/logs/
```

**⚠️ 关键差异——不是所有的路径都被 Profile 覆盖了：**

| 路径 | Main | Profile | 是否隔离 |
|------|------|---------|---------|
| config.yaml | `~/.hermes/config.yaml` | `~/.hermes/profiles/<name>/config.yaml` | ✅ 隔离 |
| .env | `~/.hermes/.env` | `~/.hermes/profiles/<name>/.env` | ✅ 隔离 |
| hooks/ | `~/.hermes/hooks/` | `~/.hermes/profiles/<name>/hooks/` | ✅ 隔离（⚠️ 有 fallback） |
| plugins/ | `~/.hermes/plugins/` | `~/.hermes/profiles/<name>/plugins/` | ⚠️ 半隔离（有 fallback） |
| skills/ | `~/.hermes/skills/` | `~/.hermes/skills/` 各处搜索 | ⚠️ **不隔离** |
| sessions/ | `~/.hermes/sessions/` | `~/.hermes/profiles/<name>/sessions/` | ✅ 隔离 |
| memories/ | `~/.hermes/memories/` | 共享 | ❌ **不隔离** |
| 代码仓库 | `~/.hermes/hermes-agent/` | 共享 | ❌ **不隔离** |
| Python venv | `venv/` | 共享 | ❌ **不隔离** |
| ~/.hermes/scripts/ | 主 hermes | 共享 | ❌ **不隔离** |

### 2.5 适配器连接的深层细节——以 FeishuAdapter 为例

**文件：** `feishu_adapter.py: (插件目录)`

```
async def connect():
  │
  │ 1. 从 .env 读取飞书配置
  │    ├─ HERMES_FEISHU_APP_ID      → 机器人 App ID
  │    ├─ HERMES_FEISHU_APP_SECRET  → 机器人 App Secret
  │    └─ HERMES_FEISHU_CARD_VERIFICATION_TOKEN → 卡片验证令牌
  │    （⚠️ 100% 从 .env 读取，完全不读 config.yaml）
  │
  │ 2. 获取 tenant_access_token
  │    POST https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal
  │    {"app_id": ..., "app_secret": ...}
  │    → 返回 token（2小时过期，自动刷新）
  │
  │ 3. 建立 WebSocket 连接（长连接，接收事件推送）
  │    wss://open.feishu.cn/events/v1/ws
  │    Header: Authorization: Bearer <token>
  │    → 接收消息事件、群组事件等
  │
  │ 4. 注册事件路由
  │    ├─ im.message.receive_v1 → _handle_message
  │    ├─ im.message.reaction.created_v1 → _handle_reaction
  │    └─ card.action.trigger → _handle_card_action
  │
  │ 5. 设置心跳（每 30s PING）
  │
  │ 6. 返回 ready 状态
```

### 2.6 Config 热重载机制

**文件：** `gateway/run.py`

```python
async def _start_config_watcher(self):
    # 使用 watchdog 或 inotify
    # 监视文件：
    #   - config.yaml
    #   - .env
    #   - constraints/ 目录下的所有文件
    
    while not self._stop_event.is_set():
        changed = await watcher.poll()
        if changed:
            # 热重载步骤：
            # 1. 重新加载 .env → load_dotenv(override=True)
            # 2. 重新加载 config.yaml
            # 3. 如果是 Plugin 或 Hook 变了 → 重新注册
            # 4. 如果是 constraints 变了 → 刷新约束引擎
            # 5. 通知下次 _run_agent 重新解析
            
            self._config_dirty = True
            await self._reload_config()
```

---

## 3. 每一轮对话的完整运作

### 3.0 全景顺序图

```
User → 平台 → adapter → [_handle_message] → session解析 → 
  [agent:start hook] → _run_agent → resolve_runtime → 
  AIAgent.__init__ → _build_system_prompt(7层) → 
  run_conversation → API调用 → tool循环 →
  响应 → 保存transcript → [agent:end hook] → adapter.send → User
```

### 3.1 消息入口（适配器 → _handle_message）

**文件：** `gateway/run.py`

**平台适配器收到消息时：**

```
FeishuAdapter.on_message()
  └─ base.py: 创建 MessageEvent 对象
     ├─ text       ← 用户文本
     ├─ message_type ← TEXT / PHOTO / DOCUMENT
     ├─ source     ← SessionSource(platform, user_id, chat_id, ...)
     └─ media_urls ← 图片/文件 URL 列表
  
  └─ 回调 gateway 注册的 message_handler = GatewayRunner._handle_message
```

**`_handle_message` 的入口处理（run.py:3640-5370，横跨 1700 行）：**

```
async def _handle_message(self, event, source):
  │
  │  [3640] 1. 提取消息文本
  │
  │  [3670] 2. 命令拦截（/quick, /model, /reset, /new, /stop, /compact, /fast 等）
  │       └─ /quick → 快速队列
  │       └─ /model → 切换对话模型
  │       └─ /reset / /new → 清空会话并开启新对话
  │       └─ /stop → 中断当前 agent 线程
  │       └─ /queue → 不中断当前 agent，排队等待
  │       └─ /steer → 注入到当前 agent 的下一个 tool 迭代
  │
  │  [3970] 3. 正在运行的 agent 检测
  │       if _quick_key in self._running_agents:
  │         └─ stale eviction → 空闲超时检查（默认 1800s）
  │         └─ 正常中断 → 设置 _interrupt_requested = True
  │         └─ 排队 → /queue FIFO
  │
  │  [5350-5380] 4. 发射 agent:start hook
  │       await self.hooks.emit("agent:start", {
  │           "platform": ..., "user_id": ..., "session_id": ...,
  │           "message": msg[:500], "full_message": msg
  │       })
  │
  │  [5384] 5. 调用 _run_agent（同步线程池中运行，不阻塞 event loop）
  │       agent_result = await self._run_agent(...)
  │
  │  [5546] 6. 发射 agent:end hook
  │       await self.hooks.emit("agent:end", {
  │           "response": resp[:500], "full_response": resp
  │       })
  │
  │  [5598] 7. 保存 transcript（JSONL 或 SQLite）
  │       self.session_store.append_to_transcript(...)
  │
  │  [5713] 8. 通过适配器发送响应
  │       _adapter = self.adapters.get(source.platform)
  │       await _adapter.send(chat_id, response, ...)
```

**会话解析的核心——session_key 的生成规则：**

```python
# run.py: SessionStore.get_or_create_session()
def _session_key_for_source(source) -> str:
    # 格式: "agent:main:<platform>:<chat_type>:<user_or_chat_id>"
    # 例如: "agent:main:telegram:dm:123456789"
    #       "agent:main:feishu:group:oc_xxx"
    # 对于 gateway profile: "agent:<profile_name>:..."
    return f"agent:{profile_name}:{platform}:{chat_type}:{id}"
```

### 3.2 Provider 解析——每轮对话的凭据重新读取

**`_run_agent` 内部（run.py:10606）：**

```
def run_sync():
  [11012] 1. 重新加载 .env 文件（gateway 是长期进程，API Key 可能热更新）
       load_dotenv(_env_path, override=True)

  [11120] 2. 调用 _resolve_session_agent_runtime(source, session_key)
       ├─ _resolve_gateway_model(user_config) → config.yaml model.default
       ├─ 检查 _session_model_overrides (/model 命令)
       └─ _resolve_runtime_agent_kwargs()
            ├─ resolve_runtime_provider(requested=os.getenv("HERMES_INFERENCE_PROVIDER"))
            ├─ 读取 config.yaml model.provider → 或 "auto"
            ├─ 检查 .env 中所有 PROVIDER_REGISTRY 的 API Key
            ├─ 检查 auth.json（OAuth 状态）
            └─ 返回 {api_key, base_url, provider, api_mode, credential_pool}

  [11129-11135] 3. 异常捕获：
       except Exception as exc:
           return {
               "final_response": f"⚠️ Provider authentication failed: {exc}",
               ...
           }
```

### 3.3 AIAgent.__init__——Agent 实例化

**文件：** `run_agent.py:887`

**网关在 `_run_agent` 中创建 AIAgent（run.py:11276）：**

```
agent = AIAgent(
    model=turn_route["model"],           # 如 "openai/gpt-5.2"
    **turn_route["runtime"],             # {api_key, base_url, provider, api_mode}
    max_iterations=90,                   # 默认 90 次 tool 迭代
    quiet_mode=True,                     # 网关模式安静输出
    enabled_toolsets=enabled_toolsets,   # 按平台限制工具集
    ephemeral_system_prompt=combined_ephemeral,  # 平台+频道+网关提示
    prefill_messages=self._prefill_messages or None,
    reasoning_config=reasoning_config,
    session_id=session_id,
    platform=platform_key,
    user_id=source.user_id, user_name=source.user_name,
    chat_id=source.chat_id,
    gateway_session_key=session_key,
    session_db=self._session_db,
    fallback_model=self._fallback_model,
)
```

### 3.4 `_build_system_prompt`——7 层系统提示组装

**文件：** `run_agent.py:4784`

```
Layer 1: Agent Identity (SOUL.md / DEFAULT_AGENT_IDENTITY)
Layer 2: Tool-aware Behavioral Guidance
Layer 3: Gateway / User System Prompt (ephemeral_system_prompt)
Layer 4: Persistent Memory (MEMORY.md + USER.md)
Layer 5: External Memory Provider（可选 memory plugin）
Layer 6: Skills Guidance (SKILLS.md 列表)
Layer 7: Context Files (AGENTS.md, .cursorrules)
Layer 8: Timestamp & Model Identity
Layer 9: Platform-Specific Formatting Hint
```

#### Layer 6 详解：Skills Guidance——技能加载的 fallback 链

```python
# run_agent.py:4892
skills_prompt = build_skills_system_prompt(available_tools, available_toolsets)

# build_skills_system_prompt 内部：
# 1. 扫描 HERMES_HOME/skills/ 目录
# 2. 扫描 external_dirs（如果有配置）
# 3. 对每个 skill，读取 SKILL.md 的 frontmatter
# 4. 生成可用技能列表
```

**重要**：Skill 的扫描路径是 **所有** Hermes 配置目录下的 `skills/` 目录，包括：
- Profile 自己的 `~/.hermes/profiles/<name>/skills/`
- 主 Hermes 的 `~/.hermes/skills/`
- 配置中指定的 `external_skill_dirs`

**Skill 加载方式**：通过 `skill_view(name)` 工具加载 → 读取 SKILL.md → 注入到 Agent 的 system prompt 中
- ⚠️ **没有 pre_skill_load 的全局事件拦截点**——Agent 直接在 tool 调用时读取
- ⚠️ `plugin_registry` 在加载结束后才注册 `pre_skill_load` 事件

### 3.5 Tool 循环机制——`run_conversation()` 内部

**文件：** `run_agent.py:10151`

```
async def run_conversation(user_message, system_message, conversation_history, ...):
  [10179-10260] 前置准备
    ├─ _install_safe_stdio()
    ├─ _restore_primary_runtime()
    ├─ 重试计数器重置
    └─ iteration_budget 重置

  [10277] 记忆提醒计数器
    if self._turns_since_memory >= self._memory_nudge_interval:
        _should_review_memory = True

  [10301-10309] 添加用户消息
    messages.append({"role": "user", "content": user_message})

  [10311-10350] 系统提示（缓存/加载）
    if self._cached_system_prompt is None:
        从 session_db 尝试加载已存储的 system prompt

  [10393] 主 LLM 调用循环
    while self.iteration_budget.remaining > 0:
      ├─ 构建 API 请求（_build_api_kwargs）
      │   ├─ system = cached_system_prompt + ephemeral 注入
      │   ├─ messages = 历史 + 当前用户消息
      │   ├─ tools = get_tool_definitions()
      │   └─ tool_choice = "auto"
      │
      ├─ 调用 _interruptible_api_call(messages, ...)
      │   └─ 根据 api_mode 分发：
      │       ├─ "chat_completions"     → OpenAI SDK / OpenRouter
      │       ├─ "anthropic_messages"   → Anthropic SDK
      │       ├─ "codex_responses"      → OpenAI Responses API
      │       └─ "bedrock_converse"     → AWS Bedrock
      │
      ├─ 解析响应
      │   ├─ 有 tool_calls → _execute_tool_calls
      │   ├─ 无 tool_calls → 最终回复 → break
      │   └─ 错误 → retry
      │
      ├─ _execute_tool_calls(tool_calls)
      │   ├─ 并行/串行执行工具
      │   └─ 返回 tool_results → 追加到 messages
      │
      ├─ step_callback(iteration, prev_tools)  → agent:step hook
      └─ self.iteration_budget.consume()

  [10650-10730] 后处理
    ├─ 压缩检查（context_window > 70% → 标记）
    ├─ 记忆提醒（nudge 触发 → 持久化）
    └─ 技能提醒（每 10 次迭代 → 建议查看技能）

  return {"final_response": ..., "messages": [...], "api_calls": N, ...}
```

### 3.6 Tool 循环中的 Plugin 拦截点

**Plugin 的 `pre_tool_call` 事件在工具执行时触发：**

```
_execute_tool_calls(tool_calls)
  │
  ├─ 对每个 tool_call（tool_name, tool_args）：
  │   ├─ [Plugin 拦截] plugin_registry.emit("pre_tool_call", {
  │   │     "tool_name": tool_name,
  │   │     "tool_args": tool_args,
  │   │     "profile_name": profile_name or "main",
  │   │     "user_id": user_id,
  │   │     "platform": platform,
  │   │  })
  │   │   └─ 每个注册了 pre_tool_call 的 Plugin 按顺序调用
  │   │       ├─ 如果返回 {"action": "block", ...} → 拦截
  │   │       ├─ 如果返回 None → 放行
  │   │       └─ 如果异常 → 根据 fail-close 策略决定
  │   │
  │   ├─ [通过] 执行工具函数
  │   └─ [拦截] 返回错误消息给 Agent
  │
  └─ 返回所有 tool 结果
```

### 3.7 Hook 事件时序

```
agent:start（一次，turn 开始时）
  → 数据: {platform, user_id, session_id, message}
  → 用途：日志、审计、消息拦截

agent:step（N 次，每次 tool 迭代后）
  → 数据: {platform, user_id, session_id, iteration, tool_names, tools}
  → 用途：进度追踪

agent:reasoning（0-N 次，模型 reasoning 输出）
  → 数据: reasoning_content

agent:end（一次，turn 完成时）
  → 数据: {platform, user_id, session_id, message, response, full_response}
  → 用途：响应后处理
```

### 3.8 Plugin 加载机制——何时注册拦截器

```
PluginRegistry.load_all()
  │
  ├─ 扫描 HERMES_HOME/plugins/*/__init__.py
  │   ├─ Profile 的 plugins/ → ~/.hermes/profiles/<name>/plugins/
  │   └─ 不扫描主 hermes 的 plugins/（除非 fallback）
  │
  ├─ importlib.import_module(plugin_name)
  │   ├─ 调用 plugin.__init__ 中的 register() 函数
  │   │   例如：def register():
  │   │       return {
  │   │           "pre_tool_call": check_tool_allowed,
  │   │           "pre_skill_load": check_skill_allowed,
  │   │       }
  │   └─ 注册回调到 PluginRegistry 的事件映射表
  │
  └─ 返回 {plugin_name: {event_type: [callbacks]}}
```

### 3.9 输出流——3 种并行输出通道

```
1. 工具进度条（progress_callback）
   → "🔍 search_files: 搜索中..."
   → 累加编辑

2. Token 流（stream_delta_callback）
   → 最终回复逐词流式输出
   → 实时编辑消息

3. 中间助手消息（interim_assistant_callback）
   → "让我想想..." 等独立消息
```

---

## 4. Gateway 关闭全链路

### 4.0 整体关闭路径概览

```
触发方式                        处理路径                           退出码
───────────────────────────────────────────────────────────────────────
SIGTERM (systemctl stop)     → shutdown_signal_handler()        exit 0
SIGTERM (--replace takeover) → consume_takeover_marker()        exit 0
SIGINT (Ctrl+C)              → shutdown_signal_handler()        exit 1
SIGUSR1                      → request_restart(via_service)     exit 41
hermes restart (in-process)  → stop(restart=True)               exit 0
hermes restart --detach      → stop(detached_restart=True)      exit 0
hermes update                → stop() + shell update + restart  exit 0
启动失败（无平台连接）         → _request_clean_exit()            exit 1
```

### 4.1 信号处理器

**文件：** `gateway/run.py:12664`

```python
# SIGTERM/SIGINT → shutdown_signal_handler()
def shutdown_signal_handler():
    planned_takeover = consume_takeover_marker_for_self()
    if planned_takeover:
        pass  # 计划内关闭 → exit 0
    else:
        _signal_initiated_shutdown = True
    asyncio.create_task(runner.stop())

# SIGUSR1 → restart_signal_handler()
def restart_signal_handler():
    runner.request_restart(detached=False, via_service=True)

# 注册
if threading.current_thread() is threading.main_thread():
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, shutdown_signal_handler)
    if hasattr(signal, "SIGUSR1"):
        loop.add_signal_handler(signal.SIGUSR1, restart_signal_handler)
```

### 4.2 GatewayRunner.stop()——三阶段关闭

**文件：** `gateway/run.py:3037`

```python
async def stop(self, *, restart=False, detached_restart=False, service_restart=False):
```

#### 阶段 0：通知活跃会话

```python
[3095] await self._notify_active_sessions_of_shutdown()
    └─ 遍历 _running_agents → 对每个 chat 发送 "⚠️ Gateway 关闭中..."
    └─ 去重：同一个 chat 多个 session → 只发一条通知
    └─ 最佳努力（失败仅日志）
```

#### 阶段 1：Drain（等待运行中的 Agent 完成）

```python
[3100] active_agents, timed_out = await self._drain_active_agents(
    timeout=self._restart_drain_timeout  # 默认 60s
)
    └─ _snapshot_running_agents() → 快照当前 agent
    └─ 等待 self._running_agents 清空
    └─ 超时：
        ├─ 标记 resume_pending（重启恢复用）
        ├─ _interrupt_running_agents(reason)
        ├─ 等待最多 5s 让 agent 响应中断
        └─ _kill_tool_subprocesses("post-interrupt")

[3159] 若 detached_restart → _launch_detached_restart_command()
    └─ bash 等待当前进程退出后再启动新 gateway
```

#### 阶段 2：最终清理

```python
[3165] _finalize_shutdown_agents(active_agents)
    └─ 每个 agent 调用 on_session_finalize hook
    └─ 调用 _cleanup_agent_resources(agent)

[3168-3182] 清理缓存的空闲 agent
    └─ 锁定 _agent_cache_lock → 弹出所有缓存 agent → _cleanup_agent_resources()

[3184-3193] 断开所有适配器
    for platform, adapter in self.adapters.items():
        adapter.cancel_background_tasks()
        adapter.disconnect()
    └─ Telegram: 停止 getUpdates 轮询
    └─ Discord: 关闭 WebSocket
    └─ Feishu: 关闭 WebSocket

[3195-3199] 取消所有后台任务
[3201-3208] 清空内部状态
    self.adapters.clear()
    self._running_agents.clear()
    self._shutdown_event.set()

[3217] _kill_tool_subprocesses("final-cleanup")
    └─ process_registry.kill_all() → 杀死所有工具子进程
    └─ cleanup_all_environments() → 关闭所有 terminal env
    └─ cleanup_all_browsers() → 关闭所有 browser 实例

[3226-3230] shutdown_cached_clients()
    └─ 清理 httpx 客户端缓存

[3237-3244] 关闭 SQLite 会话数据库
    self.session_store._db.close()

[3246-3248] 释放 PID 文件和运行时锁
    remove_pid_file()
    release_gateway_runtime_lock()

[3258-3268] 写入 clean_shutdown 标记
    if not timed_out:
        .clean_shutdown.touch()
    else:
        跳过

[3275-3276] 记录重启失败计数
[3278-3284] 最终状态写入
    self._draining = False
    write_runtime_status("stopped", reason)
```

### 4.3 `_cleanup_agent_resources`——单个 Agent 的深度清理

**文件：** `gateway/run.py:2181`

```python
def _cleanup_agent_resources(self, agent):
    # Step 1: 关闭内存提供者
    if hasattr(agent, "shutdown_memory_provider"):
        session_messages = getattr(agent, "_session_messages", None)
        if isinstance(session_messages, list):
            agent.shutdown_memory_provider(session_messages)
        else:
            agent.shutdown_memory_provider()

    # Step 2: 关闭工具资源
    if hasattr(agent, "close"):
        agent.close()

    # Step 3: 关闭辅助异步客户端
    cleanup_stale_async_clients()
```

### 4.4 Post-Stop 逻辑

**文件：** `gateway/run.py:12797`

```python
await runner.wait_for_shutdown()

# 失败退出检查
if runner.should_exit_with_failure:
    return False  # → sys.exit(1)

# 停止 cron ticker
cron_stop.set()
cron_thread.join(timeout=5)

# 关闭 MCP server
shutdown_mcp_servers()

# 自定义退出码
if runner.exit_code is not None:
    raise SystemExit(runner.exit_code)

# 未计划重启 → exit 1（让 systemd 复活）
if _signal_initiated_shutdown and not runner._restart_requested:
    return False  # → sys.exit(1)
```

### 4.5 退出码对应关系

| 退出码 | 场景 | systemd 反应 |
|--------|------|-------------|
| 0 | 正常关闭（SIGTERM + no restart） | Restart=on-failure 不触发 |
| 0 | stop(restart=True) 计划内重启 | 上层 restart 逻辑处理 |
| 1 | 启动失败（无平台连接） | Restart=on-failure 触发 |
| 1 | 未计划重启的 SIGTERM | Restart=on-failure 触发 |
| 41 | SIGUSR1 / via_service restart | 特殊退出码 |

### 4.6 崩溃恢复机制

```
正常关闭：
  stop() → .clean_shutdown 写入 → exit 0
  下次启动：.clean_shutdown 存在 → 跳过 suspend_recently_active()

崩溃关闭：
  SIGKILL / OOM kill → .clean_shutdown 不存在
  下次启动：suspend_recently_active() → 每个会话标记 suspended

重启失败循环保护：
  stop() → _increment_restart_failure_counts(active_session_keys)
  3 次连续重启都活跃 → 第4次启动 → suspend 该会话

--replace 受控接管：
  新进程 → 写 takeover marker → SIGTERM 给旧进程
  旧进程 → exit 0（不触发 Restart=）
```

### 4.7 Profile Gateway 关闭的差异

Profile Gateway 与 Main Gateway 的 stop() 走完全相同的 `GatewayRunner.stop()` 路径。

关键差异在于影响面：

| 组件 | Main | Profile | 差异 |
|------|------|---------|------|
| 适配器 | 断开 Feishu/Telegram 等 | 连接失败或断开 | Profile 无适配器可断 |
| 会话 | `~/.hermes/sessions/` 暂停 | `~/.hermes/profiles/<name>/sessions/` 暂停 | 完全隔离 |
| 日志 | `~/.hermes/logs/` | `~/.hermes/profiles/<name>/logs/` | 完全隔离 |
| PID 文件 | `~/.hermes/gateway.pid` | `~/.hermes/profiles/<name>/gateway.pid` | 完全隔离 |
| 工具进程 | process_registry.kill_all() | 同样 kill_all() | 各 Gateway 进程独立 |
| Cron 线程 | cron_stop.set() | 同样操作 | 互不影响 |

---

## 附录：关键源码行号参考表

| 功能 | 文件 | 行号 |
|------|------|------|
| Provider 序列化 | `hermes_cli/main.py` | 1900-1966 |
| GatewayRunner.__init__ | `gateway/run.py` | 1152-1260 |
| _start_config_watcher | `gateway/run.py` | ~1500 |
| runner.start() | `gateway/run.py` | 1716-1810 |
| _handle_message | `gateway/run.py` | 3640-5370 |
| agent:start hook | `gateway/run.py` | 5350-5380 |
| _run_agent | `gateway/run.py` | 10606-11276 |
| Provider 解析失败处理 | `gateway/run.py` | 11129-11135 |
| AIAgent.__init__ | `run_agent.py` | 887 |
| _build_system_prompt | `run_agent.py` | 4784-4961 |
| Skills Guidance (Layer 6) | `run_agent.py` | 4892-4908 |
| run_conversation | `run_agent.py` | 10151-10730 |
| 主 LLM 调用循环 | `run_agent.py` | 10393 |
| agent:end hook | `gateway/run.py` | 5546 |
| stop() 方法 | `gateway/run.py` | 3037-3284 |
| _cleanup_agent_resources | `gateway/run.py` | 2181-2332 |
| 信号处理器 | `gateway/run.py` | 12664-12727 |
| Post-stop 退出逻辑 | `gateway/run.py` | 12797-12855 |
| Plugin 加载 | `gateway/run.py` | 1233 (plugin_registry.load_all) |
| pre_tool_call 拦截点 | `run_agent.py` | _execute_tool_calls 内部 |
| Profile 路径隔离 | `hermes_cli/main.py` | _resolve_hermes_home |