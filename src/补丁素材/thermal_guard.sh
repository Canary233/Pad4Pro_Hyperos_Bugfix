#!/vendor/bin/sh
# thermal_guard 固化版 —— 板温分档 + 一加策略表 + 三档电源模式
# 由 /vendor/etc/init/thermal_guard.rc 以 init service 拉起（域 u:r:thermal_guard:s0）
export PATH=/system/bin:/vendor/bin:/odm/bin

TZ=/sys/class/thermal
find_tz() {
  for z in "$TZ"/thermal_zone*; do
    if read -r type 2>/dev/null < "$z/type" && [ "$type" = "$1" ]; then
      echo "$z"
      return
    fi
  done
}
ZB=$(find_tz sys-therm-2)
ZC=$(find_tz cpu-0-0-0)
[ -z "$ZB" ] && exit 1
[ -z "$ZC" ] && ZC=$ZB

POL=/vendor/etc/thermal_guard/policy.conf
GBDB=/data/data/com.miui.powerkeeper/databases/user_configure.db
MSM=/sys/kernel/msm_performance/parameters/cpu_max_freq
BNC=/sys/module/cpufreq_bouncing/parameters/enable
FULL0=3532800; FULL6=4320000

say() {
  echo "thermal_guard: $*" > /dev/kmsg 2>/dev/null
  log -t thermal_guard "$*" 2>/dev/null
}

# 板温兜底分档（回差 2C）
B1=55; B2=59; B3=65; B4=68; B5=72
# 省电档：板温阈值下移 + 封顶官方 L6
PS_SH=5; PS_CAP0=1996800; PS_CAP6=1958400
GBAT=20
MODE=bal
HY=2
C_HOT=105; C_REL=98; C_CNT=3

get_fg() {
  _nm=$(dumpsys activity activities 2>/dev/null | sed -n 's/.*topResumedActivity=ActivityRecord{[^}]* \([^ ]*\)\/.*/\1/p' | head -1)
  echo "$_nm"
}

say "guard start board=$ZB cpu=$ZC policy=$POL db=$GBDB"

# 自建温度同步文件并放开读权限（init 建 device:file 被 SELinux 拒，由 guard 代劳）
: > /dev/thermal_board 2>/dev/null
: > /dev/thermal_ambient 2>/dev/null
chmod 644 /dev/thermal_board /dev/thermal_ambient 2>/dev/null

# powerkeeper db 重标签：system_app_data_file:open 被 neverallow 死锁，挪到自建类型
chcon u:object_r:thermal_guard_db:s0 $GBDB 2>/dev/null
fix_db_label() { [ "$(ls -Z $GBDB 2>/dev/null | grep -c thermal_guard_db)" = "0" ] && chcon u:object_r:thermal_guard_db:s0 $GBDB 2>/dev/null; }

POLICY_KEY=
LASTB=-1; HOTN=0; FORCE=0; LASTFG=""; LASTN=""; TICK=0; CAP=100
while true; do
  # bouncing 自愈
  if [ -e "$BNC" ] && read -r bouncing 2>/dev/null < "$BNC" && [ "$bouncing" = 1 ]; then
    echo 0 > "$BNC" 2>/dev/null; say "selfheal: bouncing re-disable"
  fi

  # 同步真实温度到固定路径（jar 读 /dev/thermal_board|ambient，免疫 tz 编号漂移）
  read -r board 2>/dev/null < "$ZB/temp" || board=30000
  read -r cpu 2>/dev/null < "$ZC/temp" || cpu=30000
  printf '%s\n' "$board" > /dev/thermal_board 2>/dev/null
  printf '%s\n' "$cpu" > /dev/thermal_ambient 2>/dev/null
  # db 标签自愈（powerkeeper 重建 db 会恢复旧标签）
  [ $((TICK % 15)) -eq 3 ] && fix_db_label

  B=$((board / 1000))
  C=$((cpu / 1000))
  TICK=$((TICK+1))
  if [ $((TICK % 5)) -eq 1 ]; then
    FG=$(get_fg)
    read -r CAP 2>/dev/null < /sys/class/power_supply/battery/capacity || CAP=100
    _ps=$(settings get system POWER_SAVE_MODE_OPEN 2>/dev/null)
    _pf=""; _why=""
    if [ "$(settings get system PERF_MODE_OPEN 2>/dev/null)" = "1" ]; then
      _pf=1; _why=manual
    elif grep -aq 'key_is_enable_optimize_gametrue' $GBDB 2>/dev/null \
         && [ -n "$FG" ] && grep -aq "key_optimize_game_names${FG}" $GBDB 2>/dev/null; then
      _pf=1; _why=game
    fi
    _new=bal
    [ -n "$_pf" ] && _new=perf
    if [ "$_ps" = "1" ]; then
      if [ "$CAP" -le $GBAT ] || [ "$_new" != "perf" ]; then _new=ps; fi
    fi
    if [ "$_new" != "$MODE" ]; then
      MODE=$_new
      case $MODE in
        ps)   say "mode=ps (board -$PS_SH C, cap $((PS_CAP0/1000))/$((PS_CAP6/1000))MHz, bat=${CAP}%)";;
        perf) say "mode=perf why=$_why (bat=${CAP}%, full $((FULL0/1000))/$((FULL6/1000))MHz)";;
        bal)  say "mode=bal (cap 3072/3513MHz + board levels)";;
      esac
      LASTN=""; LASTFG=""
    fi
  fi
  if [ "$MODE" = "ps" ]; then BD=$((B + PS_SH)); else BD=$B; fi

  LVB=0
  [ $BD -ge $B1 ] && LVB=1
  [ $BD -ge $B2 ] && LVB=2
  [ $BD -ge $B3 ] && LVB=3
  [ $BD -ge $B4 ] && LVB=4
  [ $BD -ge $B5 ] && LVB=5
  if [ $LVB -lt $LASTB ] && [ $LASTB -gt 0 ]; then
    case $LASTB in
      1) TH=$B1;; 2) TH=$B2;; 3) TH=$B3;; 4) TH=$B4;; 5) TH=$B5;;
    esac
    [ $BD -gt $((TH - HY)) ] && LVB=$LASTB
  fi
  LASTB=$LVB
  case $LVB in
    0) G0=$FULL0; G6=$FULL6;;
    1) G0=3072000; G6=3513600;;
    2) G0=2918400; G6=3072000;;
    3) G0=2745600; G6=3072000;;
    4) G0=2400000; G6=2438400;;
    5) G0=1996800; G6=1958400;;
  esac

  if [ $C -ge $C_HOT ]; then HOTN=$((HOTN+1)); else HOTN=0; fi
  [ $HOTN -ge $C_CNT ] && FORCE=1
  [ $C -lt $C_REL ] && { FORCE=0; HOTN=0; }

  GEAR=$(( (B - 40) * 20 / 45 ))
  [ $GEAR -lt 0 ] && GEAR=0
  [ $GEAR -gt 19 ] && GEAR=19

  # The policy is read-only. Cache the table lookup, never the safety limits.
  if [ "$POLICY_KEY" != "$FG|$GEAR" ]; then
    POLICY_KEY=
    OLV=""; L=""; SRC=DEF
    if [ -n "$FG" ]; then
      OLV=$(awk -v p="$FG" -v g="$GEAR" '$1=="PKG" && $2==p && $3==g {print $4; exit}' "$POL" 2>/dev/null)
      [ -z "$OLV" ] || SRC=PKG
    fi
    if [ -z "$OLV" ]; then
      OLV=$(awk -v g="$GEAR" '$1=="DEF" && $2==g {print $3; exit}' "$POL" 2>/dev/null)
    fi
    if [ "$OLV" = -1 ]; then
      POLICY_KEY="$FG|$GEAR"
    elif [ -n "$OLV" ]; then
      L=$(awk -v i="$OLV" '$1=="LV" && $2==i {print $3" "$4; exit}' "$POL" 2>/dev/null)
      [ -z "$L" ] || POLICY_KEY="$FG|$GEAR"
    fi
  fi

  T0=$G0; T6=$G6; N="B$LVB"
  if [ -n "$L" ]; then
    set -- $L
    if [ "$1" -lt "$T0" ]; then T0=$1; T6=$2; N="L$OLV"; fi
  fi
  if [ $FORCE -eq 1 ] && [ "$T0" -gt 2400000 ]; then
    T0=2400000; T6=1689600; N="$N/hot"
  fi
  if [ $B -ge 72 ] && [ "$T0" -gt 1996800 ]; then
    T0=1996800; T6=1958400; N="$N/b72"
  fi
  if [ "$MODE" = "ps" ]; then
    if [ "$T0" -gt $PS_CAP0 ]; then T0=$PS_CAP0; T6=$PS_CAP6; N="PS"; fi
    [ "$T6" -gt $PS_CAP6 ] && T6=$PS_CAP6
  elif [ "$MODE" = "perf" ]; then
    if [ $FORCE -eq 1 ]; then T0=2400000; T6=1689600; N="PERF/hot"
    elif [ $B -ge 72 ]; then T0=1996800; T6=1958400; N="PERF/b72"
    else T0=$FULL0; T6=$FULL6; N="PERF"; fi
  else
    [ "$T0" -gt 3072000 ] && { T0=3072000; N="$N/bal"; }
    [ "$T6" -gt 3513600 ] && T6=3513600
  fi

  read -r CUR0 2>/dev/null < /sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq || CUR0=0
  NEED=0
  [ "$N|$FG" != "$LASTN|$LASTFG" ] && NEED=1
  [ "$CUR0" -gt "$T0" ] && NEED=1
  [ "$CUR0" -lt "$((T0 * 95 / 100))" ] && NEED=1

  if [ "$NEED" = "1" ]; then
    _S=""
    for _c in 0 1 2 3 4 5; do _S="$_S $_c:$T0"; done
    for _c in 6 7; do _S="$_S $_c:$T6"; done
    echo ${_S# } > $MSM 2>/dev/null
    if [ "$N|$FG" != "$LASTN|$LASTFG" ]; then
      say "$N board=${B}C cpu=${C}C gear=$GEAR fg=${FG:-none} src=$SRC olv=${OLV:-na} mode=$MODE bat=$CAP -> $((T0/1000))/$((T6/1000))"
      LASTN=$N; LASTFG=$FG
    fi
  fi
  sleep 2
done
