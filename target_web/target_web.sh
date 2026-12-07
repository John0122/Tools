#!/usr/bin/env bash
# 在宿主机检测访问地址并准备证书，再由 Docker Compose 管理 Web 靶机。
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)

die() { printf '错误：%s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
用法：./target_web.sh [up|upgrade|down|status|logs|cert] [--host <宿主机 IPv4>] [--no-build]

  up      生成或复用证书，构建并启动容器（默认命令）
  upgrade 使用当前源码或离线包更新前后端容器，等待两者健康
  down    停止并移除容器，保留证书
  status  查看容器状态
  logs    持续查看服务日志
  cert    重新生成证书；随后执行 up 使运行中的服务载入新证书

up/cert 默认检测宿主机默认路由的 IPv4；多网卡时可用 --host 指定。
upgrade 默认沿用已部署的 IP 与域名，--host 优先于 TARGET_WEB_HOST，也可用域名环境变量覆盖。
源码升级按 VERSION 构建，离线升级校验并导入当前包的镜像。
TARGET_WEB_MAIN_HOST 配置主域名，默认 www.tools-tw-main.com。
TARGET_WEB_LINKS_HOST 配置外链测试域名，默认 www.tools-tw-links.com。
TARGET_WEB_MONITOR_ROUND 选择外链监测轮次 1 或 2，首次默认 1；upgrade 默认沿用当前轮次。
IP 地址链接页使用宿主机 IPv4 和固定公网样例 https://1.1.1.1/cdn-cgi/trace。
--no-build 仅用于 up，直接使用本地已有的两个镜像；完整构建需要本机 Go。
源码部署使用 VERSION 中的镜像标签，可用 TARGET_WEB_IMAGE_TAG 覆盖。
离线包中的 up 直接运行包内标签对应的镜像。首次部署请使用 ./deploy.sh 导入镜像。
对外开放 HTTP：38080（映射 8080）、HTTPS：38443（映射 8443）；后端内部 API：8000。
EOF
}

# 参考 FutureConsole：检测宿主机默认路由，不使用容器地址或 Docker 网桥地址。
detect_host() {
  local iface address=""
  case "$(uname -s)" in
    Darwin)
      iface=$(route -n get default 2>/dev/null | awk '/interface:/{print $2; exit}') || iface=""
      if [[ -n "$iface" ]]; then
        address=$(ipconfig getifaddr "$iface" 2>/dev/null) || address=""
      fi
      ;;
    Linux)
      if command -v ip >/dev/null 2>&1; then
        address=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i=="src") {print $(i+1); exit}}') || address=""
      fi
      ;;
  esac
  printf '%s' "$address"
}

compose() {
  docker compose --project-directory "$ROOT" -f "$ROOT/compose.yaml" "$@"
}

command=up
host=""
no_build=false
if [[ $# -gt 0 && "$1" != -* ]]; then
  command=$1
  shift
fi
while [[ $# -gt 0 ]]; do
  case "$1" in
    --host)
      [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || die "--host 后需要提供 IPv4 地址"
      host=$2
      shift 2
      ;;
    --no-build) no_build=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "未知参数：$1（使用 --help 查看用法）" ;;
  esac
done
case "$command" in
  up|upgrade|cert) ;;
  down|status|logs) [[ -z "$host" ]] || die "--host 仅用于 up、upgrade 或 cert" ;;
  *) die "未知命令：$command（使用 --help 查看用法）" ;;
esac

[[ "$no_build" == false || "$command" == up ]] || die "--no-build 仅用于 up"

# 离线升级从包完整性校验开始。deploy.sh 导入并核对镜像后用 up 启动，避免重复导入。
if [[ "$command" == upgrade && -f "$ROOT/bundle.env" ]]; then
  set -- --upgrade
  if [[ -n "$host" ]]; then set -- "$@" --host "$host"; fi
  exec bash "$ROOT/deploy.sh" "$@"
fi

# 离线包再次启动时沿用包内标签并跳过构建；只读取数据，不执行元数据文件。
if [[ -f "$ROOT/bundle.env" ]]; then
  bundle_tag=$(awk -F= '$1 == "image_tag" {print $2}' "$ROOT/bundle.env")
  [[ "$bundle_tag" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]] || die "离线包镜像标签无效，请重新解压完整部署包"
  export TARGET_WEB_IMAGE_TAG="$bundle_tag"
  if [[ "$command" == up ]]; then no_build=true; fi
elif [[ "$command" != cert ]]; then
  # 源码目录只读取一次标签，构建和 Compose 继承同一值。单独签发证书无需镜像。
  TARGET_WEB_IMAGE_TAG=$(bash "$ROOT/build.sh" --print-tag)
  export TARGET_WEB_IMAGE_TAG
fi

if [[ "$command" != cert ]]; then
  command -v docker >/dev/null 2>&1 || die "请先安装 Docker 和 Docker Compose v2"
  docker compose version >/dev/null 2>&1 || die "需要 Docker Compose v2"
  docker info >/dev/null 2>&1 || die "无法连接 Docker，请先启动 Docker 服务"
fi

case "$command" in
  up|upgrade|cert)
    if [[ "$command" == upgrade ]]; then
      . "$ROOT/scripts/upgrade-hosts.sh"
      inherit_upgrade_hosts "$ROOT" "$host"
      host=$TARGET_WEB_HOST
      printf '从当前源码升级到镜像标签 %s。\n' "$TARGET_WEB_IMAGE_TAG"
    fi
    [[ -n "$host" ]] || host=$(detect_host)
    [[ -n "$host" ]] || die "无法检测宿主机 IPv4，请使用 --host <本地 IP> 指定"
    # 证书与页面共用同一个宿主机 IPv4，用户通过主域名进入站点。
    export TARGET_WEB_HOST="$host"
    . "$ROOT/frontend/docker-entrypoint.d/site-domains.sh"
    configure_site_domains
    if [[ "$command" == cert ]]; then
      bash "$ROOT/scripts/generate-cert.sh" "$host" "$ROOT/certs" --force
      printf '执行 ./target_web.sh up --host %s 使服务载入新证书。\n' "$host"
      exit 0
    fi
    # 重建服务前校验轮次，输入错误时保留正在运行的实例。
    TARGET_WEB_MONITOR_ROUND=$(sh "$ROOT/scripts/monitor-round.sh")
    export TARGET_WEB_MONITOR_ROUND
    if [[ "$command" == upgrade ]]; then
      # 先检查地址并构建两个镜像。构建失败时，运行容器和现有证书都可以继续使用。
      printf '%s\n' "$host" | LC_ALL=C awk -f "$ROOT/frontend/docker-entrypoint.d/ip-origin.awk" || die "不是有效的 IPv4 地址：$host"
      bash "$ROOT/build.sh"
    fi
    bash "$ROOT/scripts/generate-cert.sh" "$host" "$ROOT/certs"
    if [[ "$command" == up && "$no_build" == false ]]; then bash "$ROOT/build.sh"; fi
    # 重建确保 IP 变化或证书续签后载入新文件，并等待健康检查通过。
    # 移除本 Compose 项目旧版 web 服务，释放端口供独立 frontend 使用。
    compose up -d --no-build --force-recreate --remove-orphans --wait --wait-timeout 60
    # 默认展示域名入口，宿主机 IP 同时用于域名解析和页面中的 IP 样例。
    printf '\n主站 HTTPS https://%s:38443/\n主站 HTTP http://%s:38080/\n' "$TARGET_WEB_MAIN_HOST" "$TARGET_WEB_MAIN_HOST"
    printf '主站外链测试目录（第 %s 轮） https://%s:38443/links/\n' "$TARGET_WEB_MONITOR_ROUND" "$TARGET_WEB_MAIN_HOST"
    printf '外链测试目标 https://%s:38443/fixtures/landing.html\n' "$TARGET_WEB_LINKS_HOST"
    printf '请在访问设备上将这两个域名解析到 %s。\n' "$host"
    printf '自签名证书会触发浏览器信任提示；可使用以下命令校验：\n'
    printf "curl --noproxy '*' --cacert %q %q\n" "$ROOT/certs/fullchain.pem" "https://$host:38443/healthz"
    ;;
  down) compose down ;;
  status) compose ps ;;
  logs) compose logs --follow --tail=100 ;;
esac
