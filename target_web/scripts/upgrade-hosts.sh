#!/usr/bin/env bash
# 供源码和离线升级加载。调用方已选定目标镜像标签。
inherit_upgrade_hosts() {
  local root=$1 service ids container settings key value
  # 命令行指定的 IP 优先于环境和已有容器。
  TARGET_WEB_HOST=${2:-${TARGET_WEB_HOST:-}}
  # 跳过 compose run 的临时容器，只读取地址和前端持有的巡检轮次。
  local format='{{if ne (lower (index .Config.Labels "com.docker.compose.oneoff")) "true" -}}
{{range .Config.Env -}}
{{if eq (index (split . "=") 0) "TARGET_WEB_HOST" "TARGET_WEB_MAIN_HOST" "TARGET_WEB_LINKS_HOST" "TARGET_WEB_MONITOR_ROUND" -}}
{{println . -}}
{{end}}{{end}}{{end}}'

  for service in frontend backend; do
    # 环境中的显式值优先，其次取当前项目的前端配置，缺失项再从后端补齐。
    if [[ -n "${TARGET_WEB_HOST:-}" && -n "${TARGET_WEB_MAIN_HOST:-}" && -n "${TARGET_WEB_LINKS_HOST:-}" &&
          ( "$service" == backend || -n "${TARGET_WEB_MONITOR_ROUND:-}" ) ]]; then break; fi
    ids=$(docker compose --project-directory "$root" -f "$root/compose.yaml" ps --all --quiet "$service") || return 1
    # Compose 的 --quiet 只输出容器 ID，每个 ID 单独读取，停止状态的部署同样适用。
    for container in $ids; do
      settings=$(docker container inspect --format "$format" "$container") || return 1
      while IFS='=' read -r key value; do
        case "$key" in
          TARGET_WEB_HOST) TARGET_WEB_HOST=${TARGET_WEB_HOST:-$value} ;;
          TARGET_WEB_MAIN_HOST) TARGET_WEB_MAIN_HOST=${TARGET_WEB_MAIN_HOST:-$value} ;;
          TARGET_WEB_LINKS_HOST) TARGET_WEB_LINKS_HOST=${TARGET_WEB_LINKS_HOST:-$value} ;;
          TARGET_WEB_MONITOR_ROUND)
            if [[ "$service" == frontend ]]; then TARGET_WEB_MONITOR_ROUND=${TARGET_WEB_MONITOR_ROUND:-$value}; fi ;;
        esac
      done <<< "$settings"
    done
  done
  export TARGET_WEB_HOST TARGET_WEB_MAIN_HOST TARGET_WEB_LINKS_HOST TARGET_WEB_MONITOR_ROUND
}
