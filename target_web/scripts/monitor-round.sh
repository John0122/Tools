#!/bin/sh
# 宿主机不带参数时读取已校验的轮次。容器在启动 Nginx 前，从第一轮镜像内容选出本轮文件。
set -eu
round=${TARGET_WEB_MONITOR_ROUND:-1}
case "$round" in
  1|2) ;;
  *) echo '外链监测轮次 TARGET_WEB_MONITOR_ROUND 只能为 1 或 2' >&2; exit 1 ;;
esac

case $# in
  0) printf '%s\n' "$round" ;;
  2)
    # 容器从第一轮文件开始。第二轮恢复预约指南，并让开放时间的原地址返回 404。
    if [ "$round" = 2 ]; then
      site_dir=${2:?缺少静态站点目录}
      cp -R "${1:?缺少第二轮快照目录}/." "$site_dir/"
      rm -f "$site_dir/fixtures/monitoring/visit-hours.html"
    fi
    ;;
  *) echo '用法：monitor-round.sh [第二轮快照目录 静态站点目录]' >&2; exit 1 ;;
esac
