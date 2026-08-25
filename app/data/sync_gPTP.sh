#!/bin/bash
# Script to start/restart gPTP time synchronization.
# Expects the network interface and PTP config file as CLI parameters.

# SPDX-FileCopyrightText: Copyright 2025 Siemens AG
# SPDX-License-Identifier: Apache-2.0

# Get CLI parameters
echo "Interface name set to $1"
iface=$1
config_file=$2

# Stop running PTP and PHC instances
pkill ptp4l
pkill phc2sys

# Cleanup root qdisc
tc qdisc del dev $iface root &> /dev/null 

# Cleanup the any existing VLAN filter in RX
ethtool -n $iface | grep Filter | awk -F': ' '{print $2}' | while IFS= read filter
do
  ethtool -N $iface delete $filter
done

do_cleanup() {
  pkill ptp4l
  pkill phc2sys
}
trap do_cleanup EXIT

phc_ctl /dev/ptp0 set && phc_ctl /dev/ptp0 freq 0
phc_ctl /dev/ptp1 set && phc_ctl /dev/ptp1 freq 0


ptp4l -i $iface -m -f $config_file --step_threshold=0.1 &
# Sleep necessary to ensure rough PTP synchronization before phy2sys is started
# Otherwise, phy2sys might fail due to large difference between clock timestamps.
sleep 20
# -O 0 to remove offset between CLOCK_REALTIME and CLOCK_TAI. With the normal offset
# we had problems in sending the frames with the correct timing.
phc2sys -s $iface -m -c CLOCK_REALTIME --step_threshold=0.1 -O 0
