# Ubuntu / Docker 发布手册
默认只监听回环地址。本地验证和公网部署使用不同的入口设置。升级、恢复之前先核对目标实例，备份 SQL、工具记录和环境配置。保留数据时不要执行 `down -v`。

## Windows 本机使用

1. 启动 Docker Desktop。在 PowerShell 执行 `docker version`，确认同时有 Client 和 Server。
2. 在仓库根目录打开 PowerShell。如果还没有 `.env`，先运行 `python init_env.py`。已有部署请沿用原配置。

```powershell
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
```

3. 五个服务都为 healthy 后打开 [本机工作台](http://127.0.0.1/)，按下方说明创建账号或登录。应用只监听本机。Docker 版和 8018 端口的开发版使用独立数据库，账号分别初始化。
4. 临时停止用 `docker compose stop`，下次运行用 `docker compose up -d --wait`。修改 .env 的模型配置后运行 `docker compose up -d --wait backend` 以更新容器环境。代码有变化时加 `--build`。

首次构建需要下载 Docker Hub 镜像及 PyPI、npm 依赖。若报 EOF 或连接超时，先检查 Docker Desktop 的网络状态，再重试构建。两个 Dockerfile 均使用 BuildKit 缓存下载的依赖。避免分享 `docker compose config` 的完整输出，其中可能包含展开的口令。

## 账号与密码

首次打开工作区时，在“初始化口令”中粘贴根目录 `.env` 里 `APP_TOKEN=` 后面的值。选择 2–32 位用户名，设置 12–128 个字符的独立密码，确认后点击“创建账号并进入工作台”。模型密钥 `LLM_API_KEY` 只由后端使用。从尚未设置工作区账号的旧版本升级时，按页面提示完成一次初始化，原有数据会保留。若原访问口令曾分享给他人，初始化前请先轮换 `APP_TOKEN` 并重新创建后端容器。

每个工作区有一个账号。创建后仅用户名和密码可登录。刷新或关掉标签页不会主动注销，登录有效期为 12 小时。离开共用设备时点击右上角退出。退出仅撤销当前浏览器会话。

忘记密码时，在可信终端中从项目根目录执行对应命令。输入两次新密码，终端不会显示输入内容。重置后所有设备都要重新登录，终端会显示用户名。修改 `APP_TOKEN` 不能重置密码。

Docker 版

```sh
docker compose exec backend python auth.py
```

Windows 开发版

```powershell
Set-Location backend
..\.venv\Scripts\python.exe auth.py
Set-Location ..
```

## Ubuntu 安装与启动
建议使用干净的 Ubuntu 24.04 LTS 主机。确认磁盘、80/443 端口、管理员权限与云防火墙。按 [Docker Ubuntu 安装说明](https://docs.docker.com/engine/install/ubuntu/) 检查冲突软件包并添加官方 apt 仓库。新系统的示例命令如下。

```bash
sudo apt update
sudo apt install -y ca-certificates curl python3
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version
```

以下所有 docker 命令均要求已有相应权限。把仓库代码放入独立目录。每台新主机首次运行 python3 init_env.py 生成独立的 .env，脚本拒绝覆盖。当前开发机已生成。不要复制开发机的数据库和密钥到公开仓库。

|变量|配置|
|---|---|
|APP_TOKEN|仅首次初始化使用。由 init_env.py 生成 48 位随机十六进制值，每个环境独立保存|
|MYSQL_PASSWORD / MYSQL_ROOT_PASSWORD|各自独立随机十六进制。已初始化卷修改密码需同步变更 MySQL 用户|
|BIND_IP|默认 127.0.0.1。获准发布后按需改 0.0.0.0|
|SITE_ADDRESS / ORIGINS|本机默认 :80 和 http://127.0.0.1；域名示例 mb.example.com 和 https://mb.example.com，多个允许来源以英文逗号隔开|
|LLM_API_KEY / LLM_MODEL / LLM_URL|后端独享。默认 deepseek-flash 和 https://api.deepseek.com/chat/completions。空密钥进入离线模式|

```bash
chmod 600 .env
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 240
docker compose ps
docker compose logs --tail 60 backend frontend
curl -fsS http://127.0.0.1/health
```

在初次切换域名前，先用默认回环绑定验收。前端镜像用 Node 构建并由 Caddy 托管。MySQL 自动创建数据库和业务账号，后端在启动时执行 alembic upgrade head。Chroma 与应用使用同一后端构建目录及版本，通过 chroma run 独立启动。Redis 只做临时缓存，数据损失可从 SQL 恢复。健康检查探测依赖和服务可达性，异常退出自动重启，持续 unhealthy 需查日志。

首次部署可通过 SSH 隧道在浏览器里初始化账号。将主机名和用户名换成实际值，在自己的电脑上运行 `ssh -N -L 127.0.0.1:18080:127.0.0.1:80 用户名@服务器地址`，随后访问 `http://127.0.0.1:18080/`。如已正式配置域名和 HTTPS，可直接使用该域名。

## 发布与验收
- 有域名时设置 A 记录指向公网 IP，检查 AAAA 是否也正确。放行 80、443 TCP，管理端口限制来源。更新上述变量再运行 docker compose up -d。Caddy 负责 [自动 HTTPS](https://caddyserver.com/docs/automatic-https)，证书保存在 certs 卷。
- 无域名时可以先用 :80、对应 IP 来源测试静态页面与 /health。HTTP 无加密，禁止经公网 HTTP 传口令、个人信息或密钥。可用 SSH 端口转发访问回环监听的完整服务。生产使用域名及 HTTPS 后再登录。
- 确认只有 Caddy 对外映射，防火墙不开放 3306、6379、8000。当前工作区只允许一个账号，展示时不要公开密码。日志轮转上限每服务 3 × 10 MB，避免调试模式和打印环境变量。
- 用 docker compose exec redis redis-cli ping 验证 PONG。用 docker compose exec backend alembic current 和 /health 验证 MySQL、Chroma。上传一份虚构文档，检查命中、来源与追踪；提交“生成报告 学习”，观察状态及工具日志。
- 在浏览器完成账号初始化后，在部署主机运行 `python3 scripts/smoke.py --compose`。按提示输入用户名和密码，脚本会在测试前登录、结束时退出，并验证未登录时返回 401。脚本会创建虚构对话和报告，启用模型会计费。它还验证第二轮命中 Redis、重复提交报告共用任务 ID 和 MCP 成功记录。首轮来源单独打印，核实模型时需要看到“模型生成”。Windows 可把 `python3` 换成 `.\.venv\Scripts\python.exe`。
- 记下返回的会话 ID，在允许短暂停机的环境执行 `docker compose restart`，全部健康后运行 `python3 scripts/smoke.py --compose --after 会话ID`。该模式读取重启前的会话和追踪，再次查询知识库，不新增会话或任务。外部网络再用浏览器访问域名，验证证书及登录后聊天。脚本也支持 `python3 scripts/smoke.py https://你的域名 --compose`。
- 更新前备份，记录当前提交与镜像版本。拉取已审查版本，执行 docker compose up -d --build 并重复验收。失败时优先切回旧版镜像；涉及不兼容迁移，应在独立实例验证恢复。

## 备份与恢复
备份包含工作区用户名、密码哈希和业务内容，请严格限制访问。`login_sessions` 只导出表结构，恢复后需重新登录。若备份生成于账号功能上线前，启动时 Alembic 会创建两个新表，需要重新初始化账号。

在项目根目录执行 sh scripts/backup.sh。备份业务库 SQL 和独立工具 SQLite，向量可用 SQL 原文重建。建议每天低峰执行，保留最近 7 天及 4 份周备份，异地加密，单独托管 .env，定期演练。示例 cron 为 `15 3 * * * cd /srv/mindbridge && sh scripts/backup.sh`，主机上尚未安装定时任务。跨库无全局事务，严格一致性需要先暂停写请求。

仅在全新的隔离 Compose 项目恢复，使用不同项目名、空卷和不冲突端口。先 docker compose -p mbrestore up -d mysql redis chroma，等健康后导入备份。以下命令中的目录由操作者指定。

```bash
backup=backups/替换为时间戳
docker compose -p mbrestore exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" exec mysql -u bridge mindbridge' < "$backup/db.sql"
docker compose -p mbrestore build backend
if test -f "$backup/tools.db"; then
  docker compose -p mbrestore run --rm -T --no-deps backend sh -c 'cat > data/tools.db' < "$backup/tools.db"
fi
docker compose -p mbrestore up -d --build
```

空 Chroma 卷会在启动时重建索引。对照文档数、Trace、历史消息和工具记录，再完成切换。

2026-12-15 本机演练通过。Windows 在 PowerShell 中用 Git Bash 运行 `scripts/backup.sh`，本次设置 `$env:MSYS_NO_PATHCONV='1'`，避免容器内的绝对路径被改写。使用无网络、临时存储的 MySQL 8.4 容器导入 SQL，将工具库还原到内存 SQLite 并做完整性检查。未执行整套备用站点切换，异地备份及定时任务仍需按实际服务器配置。
