#!/bin/bash
"""
Script to enable Earliest TxTime First (ETF) queuing within the Linux kernel and with hardware offloading to Intel network cards. (Tested with Intel I210)
The script expects the network interface name as CLI parameter.

SPDX-FileCopyrightText: Copyright 2025 Siemens AG
SPDX-License-Identifier: Apache-2.0
"""


# check root rights
if [[ $EUID -ne 0 ]]; then
    echo "you must be root to run this script"
    exit 1
fi

echo "config Mode: ETF"
configmode="ETF"

# Socket priority that should be used from the application to map the traffic to the ETF queue.
prioQueue=9
echo "no priority queue specified. Using default: $prioQueue"

### Global Parameters, set the network interface that is changed.
global_IFACE=$1

### Linux Clock that should be used. We had problems with using CLOCK_REALTIME and the REALTIME - TAI offset. To resolve, we set the offset to 0 and used the clocks interchangeable.
global_clockid="clockid CLOCK_TAI"

#************************************************************************************************
#--------------------------------------TALKER CONFIGURATION-------------------------------------- 
#************************************************************************************************

# Delete the existing root qdisc
echo ">> Deleting existing root qdisc..."
tc qdisc del dev $global_IFACE root > /dev/null 2>&1

sleep 1

case $prioQueue in
  0 )  tcMap="0 1 1 2 2 3 3 3 3 3 3 3 3 3 3 3";;
  1 )  tcMap="1 0 1 2 2 3 3 3 3 3 3 3 3 3 3 3";;
  2 )  tcMap="1 1 0 2 2 3 3 3 3 3 3 3 3 3 3 3";;
  3 )  tcMap="1 1 2 0 2 3 3 3 3 3 3 3 3 3 3 3";;
  4 )  tcMap="1 1 2 2 0 3 3 3 3 3 3 3 3 3 3 3";;
  5 )  tcMap="1 1 2 2 3 0 3 3 3 3 3 3 3 3 3 3";;
  6 )  tcMap="1 1 2 2 3 3 0 3 3 3 3 3 3 3 3 3";;
  7 )  tcMap="1 1 2 2 3 3 3 0 3 3 3 3 3 3 3 3";;
  8 )  tcMap="1 1 2 2 3 3 3 3 0 3 3 3 3 3 3 3";;
  9 )  tcMap="1 1 2 2 3 3 3 3 3 0 3 3 3 3 3 3";;
  10 ) tcMap="1 1 2 2 3 3 3 3 3 3 0 3 3 3 3 3";;
  11 ) tcMap="1 1 2 2 3 3 3 3 3 3 3 0 3 3 3 3";;
  12 ) tcMap="1 1 2 2 3 3 3 3 3 3 3 3 0 3 3 3";;
  13 ) tcMap="1 1 2 2 3 3 3 3 3 3 3 3 3 0 3 3";;
  14 ) tcMap="1 1 2 2 3 3 3 3 3 3 3 3 3 3 0 3";;
  15 ) tcMap="1 1 2 2 3 3 3 3 3 3 3 3 3 3 3 0";;
  * ) echo "no traffic class mapping defined for queue $prioQueue"; exit 1;;
esac       

 
# Setup MQPRIO qdisc
echo ">> Setting up MQPRIO as root qdisc..."

tc -d qdisc replace dev $global_IFACE parent root handle 100 mqprio \
    num_tc 4 map $tcMap \
	queues 1@0 1@1 1@2 1@3 hw 0
  
sleep 1

# Setup ETF qdisc on clock $global_clockid
echo ">> Setting up ETF qdiscs + deadline_mode off ..."
tc qdisc replace dev $global_IFACE parent 100:1 etf \
  $global_clockid delta 500000 offload

sleep 1


echo ">> qdiscs configuration competed:"
tc qdisc show dev $global_IFACE
sleep 1

# Setup static min BQL value for TX0
echo 20000 > /sys/class/net/$global_IFACE/queues/tx-0/byte_queue_limits/limit_min
echo 20000 > /sys/class/net/$global_IFACE/queues/tx-0/byte_queue_limits/limit
echo ""
date
