#!/bin/sh
# Bac à sable de secours quand bwrap est absent (util-linux : unshare, setpriv).
# Appelé dans des espaces de noms neufs. $1 = racine vide, $2 = code (lecture seule), $3 = script.
set -e
R="$1"
mount -t tmpfs -o size=16m,mode=755 bac "$R"
mkdir -p "$R/usr" "$R/proc" "$R/dev" "$R/tmp" "$R/travail" "$R/code"
mount --bind /usr "$R/usr"
mount -o remount,bind,ro "$R/usr"
ln -s usr/bin "$R/bin"
ln -s usr/sbin "$R/sbin"
ln -s usr/lib "$R/lib"
ln -s usr/lib64 "$R/lib64"
mount --bind "$2" "$R/code"
mount -o remount,bind,ro "$R/code"
mount -t proc proc "$R/proc"
for d in null zero urandom; do
  : > "$R/dev/$d"
  mount --bind "/dev/$d" "$R/dev/$d"
done
mount -t tmpfs -o size=64m tmp "$R/tmp"
mount -t tmpfs -o size=64m travail "$R/travail"
mount -o remount,ro "$R"
PY=$(readlink -f /usr/bin/python3)
cd "$R"
exec chroot "$R" /usr/bin/setpriv --inh-caps=-all --bounding-set=-all --no-new-privs \
  /usr/bin/env -i PATH=/usr/bin LANG=C.UTF-8 "$PY" -I "/code/$3"
