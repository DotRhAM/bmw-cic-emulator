# usage: ksh /etc/gfa.sh  -- io-display + gfalpha (what libffb does with alpha/planemask context state)
export PATH=/proc/boot:/bin:/usr/bin
export LD_LIBRARY_PATH=/proc/boot
echo GFA-START
/proc/boot/slogger &
/usr/bin/waitfor /dev/slog 10
/proc/boot/io-display -c /etc/system/config/display.conf -dvid=0x126f,did=0x0501
/usr/bin/waitfor /dev/io-display 10
/usr/bin/gfalpha
echo GFA-END
