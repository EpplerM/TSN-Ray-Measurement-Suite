for framesize, burst in [(64, 1),(128, 1),(640, 1),(1280, 1),(64, 2),(64, 10),(64, 20)]:
   f = open(f'CoNEXT_PSFP_{framesize}_{burst}.ini','w')
   f.write(f"""[TEST]
NAME = CoNEXT_PSFP_Kontron_{framesize}_{burst}
# How many runs per test
TEST_RUNS = 2
# Test modes are native-l2, native-l3, container, kubernetes-qos, kubernetes-be
TEST_MODE = native-l2
# Root directory of the tests
TEST_ROOT_DIRECTORY = /home/fabos/performance_measurements_tests
TEST_LISTENER_IP = 192.168.178.43
TEST_LISTENER_USERNAME = epthree
TEST_TALKER_IP = 192.168.178.44
TEST_TALKER_USERNAME = epfour
TEST_DUT_TYPE = None
TEST_DUT_IP = 192.168.180.94
TEST_DUT_USERNAME = admin
TEST_DUT_CONFIG = CoNEXT_PSFP_open_50
# How long to sleep, in minutes, between test run. Minimum 1 minute
TEST_SLEEP = 1
TEST_ID_PREFIX = performance-measurements-${{TEST_MODE}}-run
# How many packets per test
TEST_PACKETS = {500000 * burst}
TEST_BURST = {burst}
# If any error occurs during a run, should we abort the entire test to avoid error propagation? Options: y/n
ABORT_ON_ERROR = y

# Directory name with the kubernetes yml files. Must be inside the directory of main.py
# This directory name will also be used on the remote host to store the yml files!
KUBERNETES_DIR = kubernetes_yml

[CONTROL]
DIRECTORY = /root/measurements

[MONC]
MONC_ACTIVE = False
MONC_URL = http://monc.controllers-system.127.0.0.1.nip.io:8080
# Unauthorized access. Access token is missing, has incorrect format, or it is invalid.
MONC_UNAUTHORIZED_ACCESS = 401
MONC_STREAM_REQUEST_CREATED = 201
MONC_SUCCESSFUL_RESPONSE = 200

[STREAM]
# Only relevant for native and container mode
# Stream parameters used to configure a stream on MoNC
STREAM_ID = ${{TEST:TEST_ID_PREFIX}}
# The MoNC needs the node name, not the ip address.
STREAM_SRC_NODE = epfour
STREAM_DST_NODES = epthree
STREAM_MAX_FRAME_SIZE = {framesize - 4}
# In nanoseconds (must be larger than provision time)
STREAM_INTERVAL = 1000001
# In nanoseconds
STREAM_MAX_LATENCY = 100000
# STREAM_VLAN_ID += 1 for every run! (Due to a bug in MoNC)
STREAM_VLAN_ID = 42

[LISTENER]
LISTENER_ROOT_DIRECTORY = /home/epthree/performance_measurements_tests
# The listener interface which you will use as a parent interface when creating the vlan subinterfaces!
LISTENER_INTERFACE = enp1s0
LISTENER_TIMESTAMPING = HW
# IP to use for the vlan subinterface
# Should not be in the same range as the parent interface
LISTENER_VLAN_SUBINTERFACE_IP = 192.168.181.33
# Port on which the app is listening
LISTENER_TSN_APP_PORT = 7511
# Mac address of listener
LISTENER_MAC = 40:a6:b7:97:ba:dc

[TALKER]
TALKER_ROOT_DIRECTORY = /home/epfour/performance_measurements_tests
# The talker interface which you will use as a parent interface when creating the vlan subinterfaces!
TALKER_INTERFACE = enp1s0
TALKER_PACKETS = ${{TEST:TEST_PACKETS}}
TALKER_BURST = ${{TEST:TEST_BURST}}
# Timestamping: AL or ETF
TALKER_TIMESTAMPING = ETF
TALKER_OFFSET = 0
TALKER_VLAN_ID = ${{STREAM:STREAM_VLAN_ID}}
TALKER_DESTINATION = ${{LISTENER:LISTENER_VLAN_SUBINTERFACE_IP}}:${{LISTENER:LISTENER_TSN_APP_PORT}}
TALKER_DST_MAC = ${{LISTENER:LISTENER_MAC}}
# IP to use for the vlan subinterface
# Should not be in the same range as the parent interface
TALKER_VLAN_SUBINTERFACE_IP = 192.168.181.34
# In nanoseconds: 0 for AL, 400000 for ETF
TALKER_PROVISION_TIME = 500000
TALKER_PARAMS = -G 192

[TAP]
# direct or live
TAP_MODE = direct
# gps or pps
TAP_SYNC = pps
TAP_ROOT_DIRECTORY = /home/manuele/performance_measurements_tests
PROFISHARK_CMD = /usr/bin/profishark/profishark-1g-cmd
TAP_NODE_IP = 192.168.178.1
TAP_NODE_USERNAME = manuele
TAP_FILTERS = vlan
TAP_1 = tap_68_27_19_80_64_60
# TAP_1 = tap_68_27_19_80_ac_b6
TAP_COUNT = 2
TAP_0_INTERFACE = enx682719806460
TAP_1_INTERFACE = enx68271980acb6


[CONTAINER]
# The docker network will use the vlan-subinterface as a parent interface
# What subnet to use for the docker network
DOCKER_LISTENER_SUBNET = 192.168.181.0/24
# What gateway to use for the docker network
# NOT USED FOR NOW
DOCKER_LISTENER_GATEWAY = 192.168.180.126
DOCKER_LISTENER_IP = 192.168.181.112

# What subnet to use for the docker network
DOCKER_TALKER_SUBNET = 192.168.181.0/24
# What gateway to use for the docker network
# NOT USED FOR NOW
DOCKER_TALKER_GATEWAY = 192.168.181.176
DOCKER_TALKER_IP = 192.168.181.111

# What driver to use for the docker network
DOCKER_DRIVER = macvlan

[INTERFERENCE]
# Mode of Interferencetraffic, might be OFF, BE or TSN Prioritized.
MODE = OFF
# Number of Threads to use for Iperf 2 Threads might be used for full capacity.
THREADS = 2
# First Port for Iperf Threads
PORT = 5202
TIME = 200
VLAN_ID = 595
# Nodes of Interference traffic
TALKER_IP = 192.168.153.13
TALKER_USERNAME = fabos
TALKER_INTERFACE = eno2
TALKER_VLAN_SUBINTERFACE_IP = 192.168.159.13
LISTENER_INTERFACE = eno2
LISTENER_IP = 192.168.153.14
LISTENER_USERNAME = fabos
LISTENER_VLAN_SUBINTERFACE_IP = 192.168.159.14""")
   f.close()