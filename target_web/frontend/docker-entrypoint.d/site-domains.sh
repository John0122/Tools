#!/bin/sh
# 宿主机脚本与前端容器共用域名配置。整行校验使输出可直接用于证书、Nginx 和静态 URL。
normalize_site_domain() {
  printf '%s\n' "$1" | LC_ALL=C awk '
    NR == 1 { host = $0 }
    END {
      gsub(/^[ \t]+|[ \t]+$/, "", host)
      if (NR != 1 || length(host) > 253 || host !~ /\./ || host ~ /^[0-9.]+$/) exit 1
      count = split(host, labels, /\./)
      for (i = 1; i <= count; i++) {
        if (length(labels[i]) > 63 || labels[i] !~ /^[a-z0-9]([a-z0-9-]*[a-z0-9])?$/) exit 1
      }
      print host
    }'
}

configure_site_domains() {
  TARGET_WEB_MAIN_HOST=$(normalize_site_domain "${TARGET_WEB_MAIN_HOST:-www.tools-tw-main.com}") || {
    echo '主域名 TARGET_WEB_MAIN_HOST 须为单个小写 DNS 名称' >&2
    return 1
  }
  TARGET_WEB_LINKS_HOST=$(normalize_site_domain "${TARGET_WEB_LINKS_HOST:-www.tools-tw-links.com}") || {
    echo '外链测试域名 TARGET_WEB_LINKS_HOST 须为单个小写 DNS 名称' >&2
    return 1
  }
  # 同域会让站外资源变成同源请求，校验通过后再把两项配置交给子进程。
  if [ "$TARGET_WEB_MAIN_HOST" = "$TARGET_WEB_LINKS_HOST" ]; then
    echo '主域名和外链测试域名须不同' >&2
    return 1
  fi
  export TARGET_WEB_MAIN_HOST TARGET_WEB_LINKS_HOST
}
