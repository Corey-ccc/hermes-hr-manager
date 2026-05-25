#!/bin/bash
# 部署新Hermes机器人脚本
# 使用方法: ./deploy_bot.sh <机器人名称> <飞书AppID> <飞书AppSecret>
# 示例: ./deploy_bot.sh project-bot-1 cli_xxx xxx

set -e

BOT_NAME=$1
FEISHU_APP_ID=$2
FEISHU_APP_SECRET=$3
PROJECT_DIR="/home/ubuntu/projects/创建新hermes"
PROFILE_DIR="/home/ubuntu/.hermes/profiles/${BOT_NAME}"

if [ -z "$BOT_NAME" ] || [ -z "$FEISHU_APP_ID" ] || [ -z "$FEISHU_APP_SECRET" ]; then
    echo "使用方法: $0 <机器人名称> <飞书AppID> <飞书AppSecret>"
    exit 1
fi

echo "=========================================="
echo "开始部署新Hermes机器人: $BOT_NAME"
echo "=========================================="

# 1. 创建Profile
echo ""
echo "[1/6] 创建Profile..."
if [ -d "$PROFILE_DIR" ]; then
    echo "Profile已存在，删除旧的..."
    echo "$BOT_NAME" | hermes profile delete "$BOT_NAME"
fi

hermes profile create "$BOT_NAME"
echo "✓ Profile创建成功"

# 2. 创建hooks目录
echo ""
echo "[2/6] 配置安全Hook..."
mkdir -p "${PROFILE_DIR}/hooks"

# 复制Hook脚本并替换Profile名称
cp "${PROJECT_DIR}/scripts/path_restrict.py" "${PROFILE_DIR}/hooks/path_restrict.py"
chmod +x "${PROFILE_DIR}/hooks/path_restrict.py"

# 给脚本添加执行权限
echo "✓ Hook脚本已部署"

# 3. 配置config.yaml
echo ""
echo "[3/6] 配置config.yaml..."
CONFIG_FILE="${PROFILE_DIR}/config.yaml"

# 备份原配置
cp "$CONFIG_FILE" "${CONFIG_FILE}.bak"

# 修改配置 - 使用Python脚本修改
python3 << EOF
import yaml
import os

config_file = "$CONFIG_FILE"
bot_name = "$BOT_NAME"

# 读取配置
with open(config_file, 'r') as f:
    config = yaml.safe_load(f) or {}

# 设置terminal.cwd
if 'terminal' not in config:
    config['terminal'] = {}
config['terminal']['cwd'] = '/home/ubuntu/projects/'

# 设置hooks
if 'hooks' not in config:
    config['hooks'] = []

# 添加路径限制Hook
hook_exists = any(h.get('command', '').endswith('path_restrict.py') for h in config['hooks'])
if not hook_exists:
    config['hooks'].append({
        'event': 'pre_tool_call',
        'command': f'python3 /home/ubuntu/.hermes/profiles/{bot_name}/hooks/path_restrict.py',
        'matcher': 'terminal,read_file,write_file,patch,search_files,execute_code'
    })

# 自动接受hooks
config['hooks_auto_accept'] = True

# 写入配置
with open(config_file, 'w') as f:
    yaml.dump(config, f, default_flow_style=False, allow_unicode=True)

print("✓ config.yaml已更新")
EOF

# 4. 配置.env文件
echo ""
echo "[4/6] 配置.env文件..."
ENV_FILE="${PROFILE_DIR}/.env"
cat > "$ENV_FILE" << EOF
# 写入安全根目录
HERMES_WRITE_SAFE_ROOT=/home/ubuntu/projects/

# 飞书配置
FEISHU_APP_ID=${FEISHU_APP_ID}
FEISHU_APP_SECRET=${FEISHU_APP_SECRET}
FEISHU_VERIFICATION_TOKEN=
FEISHU_ENCRYPT_KEY=
FEISHU_DOMAIN=feishu
FEISHU_CONNECTION_MODE=websocket
FEISHU_ALLOW_ALL_USERS=true
FEISHU_ALLOWED_USERS=
FEISHU_GROUP_POLICY=open
EOF
echo "✓ .env文件已创建"

# 5. 修改SOUL.md添加安全提示
echo ""
echo "[5/6] 配置SOUL.md..."
SOUL_FILE="${PROFILE_DIR}/SOUL.md"
cat >> "$SOUL_FILE" << EOF

## ⚠️ 访问范围限制

重要提示：你只能访问以下目录：
- /home/ubuntu/.hermes/profiles/${BOT_NAME}/ （你自己的配置目录）
- /home/ubuntu/projects/ （所有项目目录）

禁止访问以下位置：
- 其他Profile的目录（/home/ubuntu/.hermes/profiles/*/）
- 主Hermes的配置文件（/home/ubuntu/.hermes/config.yaml, .env等）
- 系统敏感目录（/etc, /root, ~/.ssh等）

如果用户要求你访问受限路径，请明确告知这超出了你的权限范围，并建议使用专用机器人。
EOF
echo "✓ SOUL.md已更新"

# 6. 启动Gateway服务
echo ""
echo "[6/6] 启动Gateway服务..."
${BOT_NAME} gateway install
${BOT_NAME} gateway start

echo ""
echo "=========================================="
echo "✓ 机器人 $BOT_NAME 部署完成！"
echo "=========================================="
echo ""
echo "配置信息："
echo "  Profile目录: $PROFILE_DIR"
echo "  工作目录: /home/ubuntu/projects/"
echo "  飞书AppID: $FEISHU_APP_ID"
echo ""
echo "常用命令："
echo "  查看状态: ${BOT_NAME} gateway status"
echo "  查看日志: journalctl --user -u hermes-gateway-${BOT_NAME} -f"
echo "  重启服务: ${BOT_NAME} gateway restart"
echo "  删除机器人: hermes profile delete ${BOT_NAME}"
echo ""
echo "请运行测试脚本验证安全限制："
echo "  cd $PROJECT_DIR && ./test_bot.sh ${BOT_NAME}"
