#!/bin/ksh

STATE=""
SERVICE=""
FLAGDIR=/mnt/HBpersistence
for OPTION in $*
do
   if [[ $OPTION == "on" || $OPTION == "off" ]]; then
      STATE=$OPTION
   else
      SERVICE=$OPTION
   fi
done

VALID=0
if [[ -z $STATE || -z $SERVICE || ( $STATE != on && $STATE != off ) || $SERVICE == help ]]; then
   SERVICE=help
   echo "usage: $0 <service> <on|off>"
   echo "SERVICE : DESCRIPTION"
   echo "---------------------"
   VALID=1
fi

exec << EOF
bmwee       NOSTART_BMWEE     neg  start/don't start BMW-EE (default: on)
hmiwatchdog NO_HMI_WATCHDOG   neg  enable/disable BMW-EE watchdog (default: on)
qconn       START_QCONN       pos  start/don't start qconn (default: off)
taco        START_TACO        pos  start/don't start taco (default: off)
csa         START_CSA         pos  start/don't start ChannelSocketAdapter (default: off)
mallocstats MALLOC_STATS      pos  use/don't use libmalloc_stats.so (only valid in measure variants; default: off)
arenacache  NO_ARENA_CACHE    neg  enable/disable RAM arena caching (only valid in measure variants; default: on)
dealer      DEALER            pos  enable USB navdb update at dealer (default off)
devhmi      DEVHMI            pos  enable development HMI in /mnt/hbdata/Hmi (only valid in measure variants; default: off)
devalpine   DEVALPINE         pos  enable development Alpine binaries in /mnt/hbdata/Alpine (only valid in measure variants; default: off)
loggps      LOG_GPS           pos  log/don't log GPS low-level signal data (only valid in measure variants; default: off)
EOF
while read PROP FLAG LOGIC HELP
do
   if [[ $SERVICE == help ]]; then
      echo "$PROP : $HELP"
   else
      if [[ $SERVICE == $PROP ]]; then
         if [[ $LOGIC == pos && $STATE == on || $LOGIC == neg && $STATE == off ]]; then
            echo -n "" > $FLAGDIR/$FLAG
         else
            rm -f $FLAGDIR/$FLAG
         fi
         echo "set $PROP to $STATE"
         VALID=1
      fi
   fi
done

if [[ $VALID -eq 0 ]]; then
   echo "invalid service ($SERVICE) or state ($STATE)"
   echo "invoke \"$0 help\" for more information"
fi
