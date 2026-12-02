#!/usr/bin/env bash
#
# curl-loop.sh - 循环执行 curl,逐次输出:请求时间(HH:MM:SS)、响应码、响应内容长度、总请求时间
#
#   · 可指定循环次数(上限 10000)和每次执行之间的间隔(秒,支持小数)
#   · curl 参数全部由使用者输入,原样透传(URL、-H、-d、-X、-L、-k ...)
#   · 默认不使用代理;默认连接超时 10 秒、总超时 30 秒,均可用 curl 参数覆盖
#   · 响应长度最小单位为 k(1024 字节),较大响应自动使用 M/G,保留两位小数
#   · 耗时超过 1 秒用"秒"显示,否则用"毫秒"显示
#   · 结束(或 Ctrl+C 中断)后输出统计:完成/失败次数、响应码分布、最小/平均/最大耗时
#
# 输出列由 main 与 print_row 维护;长度和耗时分别由 fmt_size、fmt_time 格式化。
#
set -uo pipefail

MAX_COUNT=10000
COUNT=10                       # 默认循环次数
INTERVAL=1                     # 默认间隔(秒)
DEFAULT_CONNECT_TIMEOUT=10     # 默认连接超时(秒)
DEFAULT_MAX_TIME=30            # 默认总超时(秒)
USE_ENV_PROXY=0

die() { echo "错误: $*" >&2; exit 1; }

usage() {
  cat <<EOF
用法: $(basename "$0") [脚本选项] [curl 参数...] <URL>

循环执行 curl,每次输出:请求时间(HH:MM:SS)、响应码、响应内容长度、总请求时间。
curl 参数原样透传,例如 -H、-d、-X、-L、-k、--resolve、--http2 等。

脚本选项(必须放在最前面):
  -c, --count N       循环次数,1 ~ ${MAX_COUNT}              (默认: ${COUNT})
  -i, --interval SEC  每次执行之间的间隔秒数,支持小数    (默认: ${INTERVAL})
                      间隔 = 上一次请求结束到下一次请求开始,最后一次之后不等待
      --env-proxy     遵循环境变量中的代理设置(http_proxy/https_proxy/all_proxy)
  -h, --help          显示帮助

说明:
  · 默认不使用代理:忽略代理环境变量,并附加 --noproxy '*'。
    需要代理时直接用 curl 参数指定即可,如 -x http://127.0.0.1:7890
  · 默认超时:连接超时 ${DEFAULT_CONNECT_TIMEOUT} 秒、总超时 ${DEFAULT_MAX_TIME} 秒,
    需要修改时直接传 curl 参数,如 --connect-timeout 3 -m 60
  · 响应长度最小单位为 K(1K = 1024 字节),较大响应自动使用 M/G,保留两位小数。
  · 耗时超过 1 秒用"秒"显示,否则用"毫秒"显示。
  · 脚本内部固定使用 -sS、-o、-w,请不要再传 -o/-O/-w;一次只测一个 URL。
  · 按 Ctrl+C 可提前结束,仍会输出已执行部分的统计。
  · 退出码:全部请求完成为 0;有请求失败(超时/连接失败等)为 1;Ctrl+C 中断为 130;
    curl 参数有误等致命错误时为 curl 的退出码。
    (响应码为 4xx/5xx 但请求本身完成,不算失败)

示例:
  $(basename "$0") https://example.com                          # 默认 10 次,间隔 1 秒
  $(basename "$0") -c 100 -i 0.5 https://example.com/ping       # 100 次,间隔 0.5 秒
  $(basename "$0") -c 20 -i 2 -H 'Authorization: Bearer xxx' https://api.example.com/health
  $(basename "$0") -c 50 -i 0.2 -m 5 -X POST -d '{"a":1}' -H 'Content-Type: application/json' https://api.example.com/
  $(basename "$0") -c 10 -x http://127.0.0.1:7890 https://example.com    # 使用代理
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

# 字节 -> 可读长度:最小显示 K,按 1024 进位;分开计算整数和小数以避免先乘总字节数。
fmt_size() {
  local bytes=$(( 10#${1:-0} )) divisor=1024 unit=K whole fraction
  if (( bytes >= 1073741824 )); then
    divisor=1073741824; unit=G
  elif (( bytes >= 1048576 )); then
    divisor=1048576; unit=M
  fi
  whole=$(( bytes / divisor ))
  fraction=$(( (bytes % divisor * 100 + divisor / 2) / divisor ))
  printf '%d.%02d %s' $(( whole + fraction / 100 )) $(( fraction % 100 )) "$unit"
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

# 终端显示宽度:ASCII 占 1 列,中文占 2 列(文本只使用 ASCII 与中文)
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

# ======================= 输出列定义(暂定,按需调整) =======================
# 列:序号 | 请求时间 | 响应码 | 响应内容长度(K/M/G) | 总请求时间 | 备注(仅失败时)
print_row() {  # 序号 请求时间 响应码 长度 总时间 [备注]
  printf '%s  %s  %s  %s  %s' \
    "$(pad "$1" 6 right)" "$(pad "$2" "$TS_W")" "$(pad "$3" 6 right)" \
    "$(pad "$4" 16 right)" "$(pad "$5" 12 right)"
  [[ -n "${6:-}" ]] && printf '  %s' "$6"
  printf '\n'
}

# ============================== 参数解析 ==============================
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)     usage; exit 0 ;;
    -c|--count)    [[ $# -ge 2 ]] || die "选项 $1 需要一个值"; COUNT=$2; shift 2 ;;
    -i|--interval) [[ $# -ge 2 ]] || die "选项 $1 需要一个值"; INTERVAL=$2; shift 2 ;;
    --env-proxy)   USE_ENV_PROXY=1; shift ;;
    --)            shift; break ;;
    *)             break ;;
  esac
done

command -v curl >/dev/null 2>&1 || die "未找到 curl,请先安装"

[[ "$COUNT" =~ ^[0-9]+$ ]] || die "循环次数必须是正整数: $COUNT"
COUNT=$(( 10#$COUNT ))
(( COUNT >= 1 ))          || die "循环次数必须大于 0"
(( COUNT <= MAX_COUNT ))  || die "循环次数上限为 ${MAX_COUNT},当前: ${COUNT}"

[[ "$INTERVAL" =~ ^([0-9]+(\.[0-9]*)?|\.[0-9]+)$ ]] || die "间隔必须是非负数(秒,可带小数): $INTERVAL"
if [[ "$INTERVAL" == *.* ]]; then
  sleep 0.001 2>/dev/null || die "当前系统的 sleep 不支持小数秒,请使用整数间隔"
fi

[[ $# -gt 0 ]] || { usage >&2; exit 1; }

# 请求时间固定显示时分秒；8 列同时容纳时间值和中文表头“请求时间”。
TS_FMT='%H:%M:%S'
TS_W=8

ERR_FILE=$(mktemp "${TMPDIR:-/tmp}/curl-loop.XXXXXX") || die "无法创建临时文件"
trap 'rm -f "$ERR_FILE"' EXIT

# 使用者自己传了代理参数 -> 不再强制禁用代理
HAS_PROXY_ARG=0
for a in "$@"; do
  if [[ "$a" =~ ^(-[A-Za-z0-9]*x|--proxy|--preproxy|--socks[45]) ]]; then
    HAS_PROXY_ARG=1; break
  fi
done

# -o 必须放在使用者参数之前(先占用第一个 URL 的输出),响应体直接丢弃
# 默认超时同样放在使用者参数之前:使用者再传 --connect-timeout / -m 时,以后者为准
CURL_ARGS=(-o /dev/null -sS
           --connect-timeout "$DEFAULT_CONNECT_TIMEOUT" --max-time "$DEFAULT_MAX_TIME")
if (( ! USE_ENV_PROXY && ! HAS_PROXY_ARG )); then
  CURL_ARGS+=(--noproxy '*')
fi
CURL_ARGS+=("$@")
# -w:响应码 | 响应内容长度(字节) | 总请求时间(秒)
CURL_ARGS+=(-w '\n%{http_code}|%{size_download}|%{time_total}\n')

# ============================== 统计变量 ==============================
STOP=0
trap 'STOP=1' INT

done_n=0; fail_n=0                     # 完成 / 失败 次数
sum_us=0; min_us=-1; max_us=0          # 已完成请求的耗时统计
CODES=(); CODE_N=(); ncodes=0          # 响应码分布(兼容 bash 3.2,不用关联数组)

add_code() {
  local c=$1 k
  for (( k = 0; k < ncodes; k++ )); do
    if [[ "${CODES[$k]}" == "$c" ]]; then CODE_N[$k]=$(( CODE_N[k] + 1 )); return; fi
  done
  CODES[$ncodes]=$c; CODE_N[$ncodes]=1; ncodes=$(( ncodes + 1 ))
}

summary() {
  local executed=$(( done_n + fail_n )) k line=""
  echo
  echo "------------------------------ 统计 ------------------------------"
  if (( STOP )); then
    echo "已中断(Ctrl+C):计划 ${COUNT} 次,已执行 ${executed} 次"
  else
    echo "已执行: ${executed} 次"
  fi
  echo "请求完成: ${done_n} 次,失败(超时/连接失败等): ${fail_n} 次"
  if (( ncodes > 0 )); then
    for (( k = 0; k < ncodes; k++ )); do line+="${CODES[$k]} x ${CODE_N[$k]}, "; done
    echo "响应码分布: ${line%, }"
  fi
  if (( done_n > 0 )); then
    echo "总请求时间: 最小 $(fmt_time "$min_us") / 平均 $(fmt_time $(( sum_us / done_n ))) / 最大 $(fmt_time "$max_us")(仅统计完成的请求)"
  fi
}

# ============================== 主循环 ==============================
echo "循环 ${COUNT} 次,间隔 ${INTERVAL} 秒;默认超时: 连接 ${DEFAULT_CONNECT_TIMEOUT} 秒 / 总 ${DEFAULT_MAX_TIME} 秒(可用 curl 参数覆盖)"
echo
print_row "序号" "请求时间" "响应码" "响应长度" "总请求时间" ""
sep=$(printf '%*s' $(( 6 + 2 + TS_W + 2 + 6 + 2 + 16 + 2 + 12 )) ''); echo "${sep// /-}"

for (( i = 1; i <= COUNT; i++ )); do
  ts=$(date "+$TS_FMT")                 # 请求发起时刻

  if (( USE_ENV_PROXY )); then
    out=$(curl "${CURL_ARGS[@]}" 2>"$ERR_FILE")
  else
    # 默认不使用代理:清除代理环境变量(仅影响本次 curl 子进程)
    out=$(unset http_proxy https_proxy all_proxy ftp_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY FTP_PROXY
          curl "${CURL_ARGS[@]}" 2>"$ERR_FILE")
  fi
  rc=$?

  # Ctrl+C 打断了本次 curl:丢弃这次不完整的请求
  if (( STOP && rc != 0 )); then break; fi

  line=${out##*$'\n'}
  if ! [[ "$line" =~ ^[0-9]{3}\|[0-9]+\|[0-9.]+$ ]]; then
    # 没有 -w 输出说明 curl 根本没有发出请求(如参数错误),继续循环没有意义
    cat "$ERR_FILE" >&2
    echo "curl 执行失败,退出码 $rc(未发出请求,请检查参数)" >&2
    exit "$rc"
  fi

  IFS='|' read -r code size ttotal <<< "$line"
  us=$(to_us "$ttotal")
  note=""

  if (( rc == 0 )); then
    done_n=$(( done_n + 1 ))
    sum_us=$(( sum_us + us ))
    (( min_us < 0 || us < min_us )) && min_us=$us
    (( us > max_us )) && max_us=$us
    add_code "$code"
  else
    fail_n=$(( fail_n + 1 ))
    # 备注:取 curl 报错的最后一行;没有则只显示退出码
    note=$(grep -v '^[[:space:]]*$' "$ERR_FILE" | tail -n 1)
    [[ -n "$note" ]] || note="curl 退出码 $rc"
  fi

  print_row "$i" "$ts" "$code" "$(fmt_size "$size")" "$(fmt_time "$us")" "$note"

  (( STOP )) && break
  if (( i < COUNT )); then
    sleep "$INTERVAL"
    (( STOP )) && break
  fi
done

summary

if (( STOP )); then exit 130; fi
(( fail_n > 0 )) && exit 1
exit 0
