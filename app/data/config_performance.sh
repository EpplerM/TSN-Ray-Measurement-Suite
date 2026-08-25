#!/bin/bash
"""
SPDX-FileCopyrightText: Copyright 2025 Siemens AG
SPDX-License-Identifier: Apache-2.0
"""

#Configure CPU to High Performance
num_cores=$(cat /proc/cpuinfo | grep -m 1 "cpu cores" | awk '{print $ 4;}')
echo ">> Configure CPU to High Performance..."
for ((core=0;core<$num_cores;core++)); do
  echo performance > /sys/devices/system/cpu/cpu$core/cpufreq/scaling_governor
  echo CPU$core: $(cat /sys/devices/system/cpu/cpu$core/cpufreq/scaling_governor)
  sleep 1
done

echo ">> Validate..."
cat /proc/cpuinfo | grep MHz
echo ""

# switch off interrupt throttling for network card (igb driver used by Intel I210)
echo ">> switch off interrupt throttling" 
modprobe igb InterruptThrottleRate=0
