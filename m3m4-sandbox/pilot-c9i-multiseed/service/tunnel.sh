#!/bin/bash
set -u
while :; do
 ssh -NT -o BatchMode=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o ConnectTimeout=10 -R 127.0.0.1:17604:127.0.0.1:17604 root@121.41.219.195
 sleep 4
done
