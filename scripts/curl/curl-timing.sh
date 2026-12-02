#!/usr/bin/env bash
#
# curl-timing.sh - 执行 curl,并输出请求从发起到响应结束各阶段的耗时
#
#   · curl 参数全部由使用者输入,原样透传(URL、-H、-d、-X、-L、-k ...)
#   · 默认不使用代理;需要代理时自己传 -x / --socks5 等参数,或加 --env-proxy
#   · 单个耗时超过 1 秒用"秒"显示,否则用"毫秒"显示
#   · 默认连接超时 10 秒、总超时 30 秒,可用 curl 参数覆盖
#
set -uo pipefail

MARK='@@CURL_TIMING@@'
SHOW_BODY=0
USE_ENV_PROXY=0
LABEL_W=24
DEFAULT_CONNECT_TIMEOUT=10   # 默认连接超时(秒)
DEFAULT_MAX_TIME=30          # 默认总超时(秒)

die() { echo "错误: $*" >&2; exit 1; }

usage() {
  cat <<EOF
用法: $(basename "$0") [脚本选项] [curl 参数...] <URL>

执行 curl 并输出请求各阶段耗时(DNS、TCP、TLS、等待响应、内容传输)。
curl 参数原样透传,例如 -H、-d、-X、-L、-k、--resolve、--http2 等。

脚本选项(必须放在最前面):
  --body          在耗时报告前输出响应体(默认丢弃响应体)
  --env-proxy     遵循环境变量中的代理设置(http_proxy/https_proxy/all_proxy)
  -h, --help      显示帮助

说明:
  · 默认不使用代理:忽略代理环境变量,并附加 --noproxy '*'。
    需要代理时直接用 curl 参数指定即可,脚本检测到后不再禁用代理,例如:
      -x http://127.0.0.1:7890
      --socks5-hostname 127.0.0.1:1080
  · 默认超时:连接超时 ${DEFAULT_CONNECT_TIMEOUT} 秒、总超时 ${DEFAULT_MAX_TIME} 秒。
    需要修改时直接传 curl 参数即可(以使用者传入的为准),例如:
      --connect-timeout 3 -m 60
  · 耗时超过 1 秒用"秒"显示,否则用"毫秒"显示。
  · 脚本内部固定使用 -sS、-o、-w,请不要再传 -o/-O/-w;一次只测一个 URL。
  · 使用 -L 跟随重定向时,会单独列出重定向阶段的耗时。

示例:
  $(basename "$0") https://example.com
  $(basename "$0") -L http://example.com
  $(basename "$0") -k -H 'Host: a.com' https://10.0.0.1/
  $(basename "$0") -X POST -d '{"a":1}' -H 'Content-Type: application/json' https://api.example.com/
  $(basename "$0") --resolve example.com:443:1.2.3.4 https://example.com
  $(basename "$0") -x http://127.0.0.1:7890 https://example.com      # 使用代理
  $(basename "$0") --connect-timeout 3 -m 60 https://example.com      # 自定义超时
  $(basename "$0") --body https://example.com/api/ping                # 同时查看响应体
EOF
}

# ============================== 工具函数 ==============================

# curl 输出的秒(如 0.012345)转为整数微秒,避免浮点运算
to_us() {
  local v=${1:-0} i f
  [[ "$v" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo 0; return; }
  i=${v%%.*}
  if [[ "$v" == *.* ]]; then f=${v#*.}; else f=0; fi
  f="${f}000000"; f=${f:0:6}
  echo $(( 10#$i * 1000000 + 10#$f ))
}

# 微秒 -> 可读时间:超过 1 秒用秒(3 位小数),否则用毫秒(2 位小数)
fmt_time() {
  local u=$1 ms v
  if (( u > 1000000 )); then
    ms=$(( (u + 500) / 1000 ))
    printf '%d.%03d s' $(( ms / 1000 )) $(( ms % 1000 ))
  else
    v=$(( (u + 5) / 10 ))
    printf '%d.%02d ms' $(( v / 100 )) $(( v % 100 ))
  fi
}

fmt_pct() {  # $1=部分 $2=总量
  local p
  (( $2 > 0 )) || { printf '%s' '-'; return; }
  p=$(( ($1 * 1000 + $2 / 2) / $2 ))
  printf '%d.%d%%' $(( p / 10 )) $(( p % 10 ))
}

# 终端显示宽度:ASCII 占 1 列,中文占 2 列(标签只使用 ASCII 与中文)
disp_width() {
  local LC_ALL=C s=$1 bytes ascii
  bytes=${#s}
  ascii=${s//[^ -~]/}
  echo $(( ${#ascii} + (bytes - ${#ascii}) / 3 * 2 ))
}

# pad 文本 宽度 [right]:按显示宽度补空格
pad() {
  local s=$1 w=$2 n sp fill
  n=$(disp_width "$s"); sp=$(( w - n )); (( sp < 0 )) && sp=0
  printf -v fill '%*s' "$sp" ''
  if [[ "${3:-}" == right ]]; then printf '%s%s' "$fill" "$s"; else printf '%s%s' "$s" "$fill"; fi
}

row() {  # 标签 耗时 累计 占比
  printf '%s  %s  %s  %s\n' \
    "$(pad "$1" "$LABEL_W")" "$(pad "$2" 12 right)" "$(pad "$3" 12 right)" "$(pad "$4" 7 right)"
}

# ============================== 报告输出 ==============================
report() {
  local t_dns t_conn t_tls t_pre t_start t_total t_redir nredir nconn code ver rip rport size url
  IFS='|' read -r t_dns t_conn t_tls t_pre t_start t_total t_redir nredir nconn code ver rip rport size url <<< "$1"

  local dns conn tls pre start total redir
  dns=$(to_us "$t_dns");   conn=$(to_us "$t_conn");   tls=$(to_us "$t_tls")
  pre=$(to_us "$t_pre");   start=$(to_us "$t_start"); total=$(to_us "$t_total")
  redir=$(to_us "$t_redir")
  nredir=${nredir:-0}; nconn=${nconn:-0}

  # ---- 基本信息 ----
  local status
  if [[ "$code" == "000" || -z "$code" ]]; then status="无响应"
  else status="${ver:+HTTP/$ver }$code"; fi
  printf '%s %s\n' "$(pad '请求地址:' 10)" "$url"
  printf '%s %s\n' "$(pad '响应状态:' 10)" "$status"
  [[ -n "$rip" ]] && printf '%s %s\n' "$(pad '远端地址:' 10)" "$rip:$rport"
  printf '%s %s 字节\n' "$(pad '下载大小:' 10)" "${size:-0}"
  (( nredir > 0 )) && printf '%s %s 次\n' "$(pad '重定向:' 10)" "$nredir"
  echo

  # ---- 阶段划分 ----
  # cums 为各阶段结束时刻(自请求开始起的累计微秒),0 表示该阶段未到达/不存在。
  # curl 的 DNS/TCP/TLS/准备 时间是"最后一次新建连接"相对其起点的值;
  # starttransfer/total 则已包含重定向耗时,因此需要加上 redirect 偏移。
  local labels=() cums=() split_conn=1 reused_note=0
  local wait_label="发送请求并等待响应" xfer_label="接收响应内容"

  if (( nredir > 0 )); then
    labels+=("重定向(前 $nredir 次请求)"); cums+=("$redir")
    # 每一跳都新建了连接时,最终请求的连接阶段才能精确拆分
    if (( nconn != nredir + 1 )); then
      split_conn=0; reused_note=1
      wait_label="最终请求(连接+等待响应)"
    fi
  fi

  if (( split_conn )); then
    labels+=("DNS 解析" "TCP 连接" "TLS 握手" "请求准备")
    cums+=( $(( dns  > 0 ? redir + dns  : 0 )) \
            $(( conn > 0 ? redir + conn : 0 )) \
            $(( tls  > 0 ? redir + tls  : 0 )) \
            $(( pre  > 0 ? redir + pre  : 0 )) )
  fi

  labels+=("$wait_label"); cums+=("$start")
  (( start == 0 )) && xfer_label="未完成阶段(失败/超时)"
  labels+=("$xfer_label"); cums+=("$total")

  # ---- 输出表格 ----
  local sep; printf -v sep '%*s' $(( LABEL_W + 2 + 12 + 2 + 12 + 2 + 7 )) ''; sep=${sep// /-}
  row "阶段" "耗时" "累计" "占比"
  echo "$sep"
  local prev=0 i cum dur
  for i in "${!labels[@]}"; do
    cum=${cums[$i]}
    (( cum > 0 )) || continue
    dur=$(( cum - prev )); (( dur < 0 )) && dur=0
    (( cum > prev )) && prev=$cum
    row "${labels[$i]}" "$(fmt_time "$dur")" "$(fmt_time "$cum")" "$(fmt_pct "$dur" "$total")"
  done
  echo "$sep"
  row "总耗时" "$(fmt_time "$total")" "" ""

  (( reused_note )) && echo && echo "注: 最终请求复用了已有连接,DNS/TCP/TLS 的耗时已包含在重定向阶段中。"
  return 0
}

# ============================== 参数解析 ==============================
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)    usage; exit 0 ;;
    --body)       SHOW_BODY=1; shift ;;
    --env-proxy)  USE_ENV_PROXY=1; shift ;;
    --)           shift; break ;;
    *)            break ;;
  esac
done

[[ $# -gt 0 ]] || { usage >&2; exit 1; }
command -v curl >/dev/null 2>&1 || die "未找到 curl,请先安装"

BODY_FILE=$(mktemp "${TMPDIR:-/tmp}/curl-timing.XXXXXX") || die "无法创建临时文件"
trap 'rm -f "$BODY_FILE"' EXIT

# 使用者自己传了代理参数 -> 不再强制禁用代理
HAS_PROXY_ARG=0
for a in "$@"; do
  if [[ "$a" =~ ^(-[A-Za-z0-9]*x|--proxy|--preproxy|--socks[45]) ]]; then
    HAS_PROXY_ARG=1; break
  fi
done

# -o 必须放在使用者参数之前(先占用第一个 URL 的输出),响应体默认丢弃到临时文件
# 默认超时同样放在使用者参数之前:使用者再传 --connect-timeout / -m 时,以后者为准
CURL_ARGS=(-o "$BODY_FILE" -sS
           --connect-timeout "$DEFAULT_CONNECT_TIMEOUT" --max-time "$DEFAULT_MAX_TIME")
if (( ! USE_ENV_PROXY && ! HAS_PROXY_ARG )); then
  CURL_ARGS+=(--noproxy '*')
fi
CURL_ARGS+=("$@")
CURL_ARGS+=(-w '\n'"$MARK"'|%{time_namelookup}|%{time_connect}|%{time_appconnect}|%{time_pretransfer}|%{time_starttransfer}|%{time_total}|%{time_redirect}|%{num_redirects}|%{num_connects}|%{http_code}|%{http_version}|%{remote_ip}|%{remote_port}|%{size_download}|%{url_effective}\n')

# ============================== 执行 curl ==============================
if (( USE_ENV_PROXY )); then
  out=$(curl "${CURL_ARGS[@]}")
else
  # 默认不使用代理:清除代理环境变量(仅影响本次 curl 子进程)
  out=$(unset http_proxy https_proxy all_proxy ftp_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY FTP_PROXY
        curl "${CURL_ARGS[@]}")
fi
rc=$?

# ============================== 输出结果 ==============================
printed=0

# curl 自身输出到 stdout 的内容(如 -D - 的响应头),位于计时标记之前
pass=${out%%"$MARK"*}
pass=${pass%$'\n'}
if [[ -n "$pass" ]]; then printf '%s\n' "$pass"; printed=1; fi

if (( SHOW_BODY )) && [[ -s "$BODY_FILE" ]]; then
  cat "$BODY_FILE"; printf '\n'; printed=1
fi

reports=0
while IFS= read -r line; do
  [[ "$line" == "$MARK|"* ]] || continue
  (( printed || reports )) && echo
  report "${line#"$MARK|"}"
  reports=$(( reports + 1 ))
done <<< "$out"

if (( reports == 0 )); then
  echo "curl 执行失败,退出码 $rc(未获得计时数据,请检查参数)" >&2
elif (( rc != 0 )); then
  echo
  echo "curl 退出码: $rc(请求未成功完成,上表为失败前各阶段耗时)"
fi

exit "$rc"
