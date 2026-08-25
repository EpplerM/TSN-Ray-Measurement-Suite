"""
SPDX-FileCopyrightText: Copyright 2025 Siemens AG
SPDX-License-Identifier: Apache-2.0
"""
from paramiko import SSHClient, AutoAddPolicy
from paramiko.ssh_exception import NoValidConnectionsError, SSHException
from datetime import date
import requests
from configparser import ConfigParser, ExtendedInterpolation
import pandas as pd
from decimal import Decimal
from statistics import mean
from time import sleep, time
from Results_processing import preprocess_results
import os, stat

import threading, subprocess

import ipaddress

import BaseLogger
import logging
import traceback
class AuthenticationError(Exception):
    pass

class EmptyLogFile(Exception):
    pass

class PerformanceMeasurements():

    def __init__(self, ipc_password: str, monc_password: str, config_file: str, monc_username: str="qos", ipc_username: str="fabos", port: int=22) -> None:
        """
        :param ipc_password: Password of the fabos user on the IPCs.
        :type ipc_password: str
        :param monc_password: Password for the MoNC.
        :type monc_password: str
        :param config_file: Location of the configuration file for the test
        :type config_file: str
        :param monc_username: Username for the MoNC.
        :type monc_username: str
        :param ipc_username: Username of the IPCs.
        :type ipc_username: str
        :param port: Ssh port of the IPCs.
        :type port: int
        :return: None
        """
        self.logger = logging.getLogger(f"main.{__class__.__name__}")
        self.ipc_username = ipc_username
        self.ipc_password = ipc_password
        self.test_listener_password = ipc_password
        self.test_talker_password = ipc_password
        self.port = port
        self.monc_session = None
        # self.interference = interference
        # Is also used later in the code!
        self.config_file = config_file

        config = ConfigParser(interpolation=ExtendedInterpolation())
        config.read(self.config_file)

        # Jumphost
        self.jumphost_username = "manuele"
        self.jumphost_ip = "192.168.0.22"
        self.jumphost_private_ip = "192.168.178.1"

        # MoNC configurations
        try:
            self.monc = config['MONC'].getboolean(['MONC_ACTIVE'])
            self.logger.debug(f"MoNC Active is {self.monc}")
        except:
            self.monc = False
        if self.monc:
            self.monc_url = config['MONC']['MONC_URL']
            self.monc_unauthorized_access = int(config['MONC']['MONC_UNAUTHORIZED_ACCESS'])
            self.monc_stream_request_created = int(config['MONC']['MONC_STREAM_REQUEST_CREATED'])
            self.monc_successful_response = int(config['MONC']['MONC_SUCCESSFUL_RESPONSE'])
            self.monc_other_successful_response = int(config['MONC']['MONC_OTHER_SUCCESSFUL_RESPONSE'])
            self.monc_username = monc_username
            self.monc_password = monc_password
        
        # Control configuration
        self.control_root_directory = config['CONTROL']['DIRECTORY']
        
        # Test configurations
        if 'TEST' in config and 'NAME' in config['TEST']:
            self.test_name = config['TEST']['NAME']
        self.test_runs = int(config['TEST']['TEST_RUNS'])
        self.test_mode = config['TEST']['TEST_MODE']
        if 'TEST_PTP_MASTER' in config['TEST']:
            self.ptp_master = config['TEST']['TEST_PTP_MASTER'].lower()
        else:
            self.ptp_master = "listener"
        self.test_root_directory = config['TEST']['TEST_ROOT_DIRECTORY']
        self.test_listener_ip = config['TEST']['TEST_LISTENER_IP']
        self.test_listener_username = config['TEST']['TEST_LISTENER_USERNAME']
        self.test_talker_ip = config['TEST']['TEST_TALKER_IP']
        self.test_talker_username = config['TEST']['TEST_TALKER_USERNAME']
        self.test_dut_type = config['TEST']['TEST_DUT_TYPE']
        if self.test_dut_type != "None":
            self.test_dut_ip = config['TEST']['TEST_DUT_IP']
            self.test_dut_username = config['TEST']['TEST_DUT_USERNAME']
            self.test_dut_password = ""
            if 'TEST_DUT_PASSWORD' in config['TEST']:
                self.test_dut_password = config['TEST']['TEST_DUT_PASSWORD']
            if self.test_dut_type == "Kontron":
                self.dut_config = config['TEST']['TEST_DUT_CONFIG']
        self.test_id = config['TEST']['TEST_ID_PREFIX']
        self.test_packets = int(config['TEST']['TEST_PACKETS'])
        self.abort_on_error = config['TEST']['ABORT_ON_ERROR']
        self.kubernetes_dir = config['TEST']['KUBERNETES_DIR']
        self.test_sleep = int(config['TEST']['TEST_SLEEP'])
        if self.test_sleep < 1:
            self.logger.error("Sleep time between test runs has to be greater than 1 minute!")
            os._exit(1)

        # Stream configurations
        self.stream_id = config['STREAM']['STREAM_ID']
        self.stream_src_node = config['STREAM']['STREAM_SRC_NODE']
        self.stream_dst_nodes = config['STREAM']['STREAM_DST_NODES']
        self.stream_max_frame_size = config['STREAM']['STREAM_MAX_FRAME_SIZE']
        self.stream_interval = config['STREAM']['STREAM_INTERVAL']
        self.stream_max_latency = config['STREAM']['STREAM_MAX_LATENCY']
        self.stream_vlan_id = int(config['STREAM']['STREAM_VLAN_ID'])

        # TSNApp listener configurations
        self.listener_root_directory = config['LISTENER']['LISTENER_ROOT_DIRECTORY']
        self.listener_interface = config['LISTENER']['LISTENER_INTERFACE']
        self.listener_timestamping = config['LISTENER']['LISTENER_TIMESTAMPING']
        self.listener_vlan_subinterface_ip = config['LISTENER']['LISTENER_VLAN_SUBINTERFACE_IP']
        self.listener_tsn_app_port = config['LISTENER']['LISTENER_TSN_APP_PORT']

        # TSNApp talker configurations
        self.talker_root_directory = config['TALKER']['TALKER_ROOT_DIRECTORY']
        self.talker_interface = config['TALKER']['TALKER_INTERFACE']
        self.talker_packets = config['TALKER']['TALKER_PACKETS']
        if 'TALKER_BURST' in config['TALKER']:
            self.talker_burst = int(config['TALKER']['TALKER_BURST'])
        else:
            self.talker_burst = 1
        self.talker_timestamping = config['TALKER']['TALKER_TIMESTAMPING']
        self.talker_vlan_id = int(config['TALKER']['TALKER_VLAN_ID'])
        self.talker_destination = config['TALKER']['TALKER_DESTINATION']
        self.talker_dst_mac = config['TALKER']['TALKER_DST_MAC']
        self.talker_vlan_subinterface_ip = config['TALKER']['TALKER_VLAN_SUBINTERFACE_IP']
        self.talker_provision_time = config['TALKER']['TALKER_PROVISION_TIME']
        self.talker_packet_lenght = self.stream_max_frame_size
        if 'TALKER_OFFSET' in config['TALKER']:
            self.talker_offset = config['TALKER']['TALKER_OFFSET']
        else:
            self.talker_offset = 10000
        self.talker_cycle_time = self.stream_interval
        if 'TALKER_PARAMS' in config['TALKER']:
            self.talker_params = config['TALKER']['TALKER_PARAMS']
        else:
            self.talker_params = ""
        
        # Taps Configuration
        self.tap = 'TAP' in config.sections() and config['TAP']['TAP_MODE'].lower() in ['direct', 'live']
        if self.tap:
            self.tap_mode = config['TAP']['TAP_MODE'].lower()
            self.tap_sync = config['TAP']['TAP_SYNC'].lower()
            self.tap_node_ip = config['TAP']['TAP_NODE_IP']
            self.tap_node_username = config['TAP']['TAP_NODE_USERNAME']
            self.tap_root_directory = config['TAP']['TAP_ROOT_DIRECTORY']
            self.profishark_cmd = config['TAP']['PROFISHARK_CMD']
            self.tap_filters = config['TAP']['TAP_FILTERS']
            if 'TAP_1' in config['TAP']:
                self.tap_sync_master = config['TAP']['TAP_1']
            elif 'TAP_SYNC_MASTER' in config['TAP']:
                self.tap_sync_master = config['TAP']['TAP_SYNC_MASTER']
            self.tap_interfaces = []
            self.tap_count = int(config['TAP']['TAP_count'])
            for i in range(self.tap_count):
                self.tap_interfaces.append(config['TAP'][f'TAP_{i}_INTERFACE'])
        else:
            self.tap_mode = 'off'

        # Docker configurations
        self.docker_listener_network_subnet = config['CONTAINER']['DOCKER_LISTENER_SUBNET']
        self.docker_listener_network_gateway = config['CONTAINER']['DOCKER_LISTENER_GATEWAY']
        self.docker_listener_ip = config['CONTAINER']['DOCKER_LISTENER_IP']
        self.docker_talker_network_subnet = config['CONTAINER']['DOCKER_TALKER_SUBNET']
        self.docker_talker_network_gateway = config['CONTAINER']['DOCKER_TALKER_GATEWAY']
        self.docker_talker_ip = config['CONTAINER']['DOCKER_TALKER_IP']
        self.docker_network_driver = config['CONTAINER']['DOCKER_DRIVER']

        # Interference configuration
        if 'INTERFERENCE' in config:
            self.interference_mode = config['INTERFERENCE']['MODE']
            self.interference = self.interference_mode != "OFF"
        else:
            self.interference = False
            self.interference_mode = "OFF"
        if self.interference:
            self.interference_threads = config['INTERFERENCE']['THREADS']
            self.interference_port = config['INTERFERENCE']['PORT']
            self.interference_time = config['INTERFERENCE']['TIME']
            self.interference_vlan_id = config['INTERFERENCE']['VLAN_ID']

            self.interference_talker_ip = config['INTERFERENCE']['TALKER_IP']
            self.interference_talker_username = config['INTERFERENCE']['TALKER_USERNAME']
            self.interference_talker_interface = config['INTERFERENCE']['TALKER_INTERFACE']
            self.interference_talker_vlan_subinterface_ip = config['INTERFERENCE']['TALKER_VLAN_SUBINTERFACE_IP']

            self.interference_listener_ip = config['INTERFERENCE']['LISTENER_IP']
            self.interference_listener_username = config['INTERFERENCE']['LISTENER_USERNAME']
            self.interference_listener_interface = config['INTERFERENCE']['LISTENER_INTERFACE']
            self.interference_listener_vlan_subinterface_ip = config['INTERFERENCE']['LISTENER_VLAN_SUBINTERFACE_IP']

            if self.interference_mode == "BE":
                self.interference_destination_ip = self.interference_listener_ip
            else:
                self.interference_destination_ip = config['INTERFERENCE']['LISTENER_VLAN_SUBINTERFACE_IP']

        # Variable to store number of errors occured in a test run.
        self.error = 0

        # Stream configuration variables for native and container mode
        self.jumphost = SSHClient()
        self.listener = SSHClient()
        self.talker = SSHClient()
        self.dut = SSHClient()

        if self.tap:
            self.tap_node = SSHClient()
        if self.interference:
            self.interference_listener = SSHClient()
            self.interference_talker = SSHClient()

        # Where our current working directory should be on remote host.
        # Where to find the tsn_test_app and the log dir, should be the same on listener and talker!
        self.cwd = None
        self.sync_log = f"sync_logs/sync_{time()}.log"
        self.run_log = f"run_{time()}.log"
        if not self.test_name:
            self.test_name = f"{self.test_mode}_{self.stream_max_frame_size}_{self.stream_interval}_inerference_{self.interference_mode}_taps_{self.tap_mode}"
        self.measurement_folder = f"test_{date.today()}/{self.test_name}"
        self.open_connections()

    def __del__(self):
        self.listener.close()
        self.talker.close()
        self.dut.close()
        if self.interference:
            self.interference_listener.close()
            self.interference_talker.close()
        self.jumphost.close()

    def __authenticate_monc(self) -> None:
        """
        Authenticate to MoNC to manually configure streams.
        """
        try:
            self.monc_session = requests.Session()
            self.monc_session.proxies.update({'http':'10.198.153.120:8080'})
            self.monc_session.auth = (self.monc_username, self.monc_password)
            auth = self.monc_session.get(f'{self.monc_url}/user', proxies={'http': '10.198.153.120:8080'})

            if auth.status_code == self.monc_unauthorized_access:
                raise AuthenticationError

            self.logger.debug(f"Authentication to MoNC successful! {auth.status_code}")
        except Exception as e:
            self.logger.critical(f"{e}\n{traceback.format_exc()}")
            self.cleanup()
            os._exit(1)

    def __reset(self) -> None:
        """
        Resets certain objects between test runs!
        """
        self.logger.info("Reseting listener and talker Paramiko objects!")
        self.listener = SSHClient()
        self.talker = SSHClient()
        if self.interference:
            self.interference_listener = SSHClient()
            self.interference_talker = SSHClient()
        if self.tap:
            self.tap_node = SSHClient()
        self.open_connections()

    def open_connections(self) -> None:
        """
        Opens ssh connections to the listener and talker.
        """
        self.jumphost.set_missing_host_key_policy(AutoAddPolicy())
        self.listener.set_missing_host_key_policy(AutoAddPolicy())
        self.talker.set_missing_host_key_policy(AutoAddPolicy())
        self.dut = SSHClient()
        self.dut.set_missing_host_key_policy(AutoAddPolicy())
        try:
            self.jumphost.connect(self.jumphost_ip, port=self.port, username=self.jumphost_username, timeout=self.test_sleep*60)
            self.jumphost_transport = self.jumphost.get_transport()
            jumphost_address = (self.jumphost_private_ip, self.port)
            listener_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.test_listener_ip, self.port), jumphost_address)
            talker_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.test_talker_ip, self.port), jumphost_address)
            self.logger.debug(f"Try to connect to Listener with IP {self.test_listener_ip}, Port {self.port}, User {self.test_listener_username}")
            self.listener.connect(self.test_listener_ip, port=self.port, username=self.test_listener_username, timeout=self.test_sleep*60, sock=listener_channel)
            self.logger.debug(f"Connection to {self.test_listener_ip} open!")
            self.logger.debug(f"Try to connect to Talker with IP {self.test_talker_ip}, Port {self.port}, User {self.test_talker_username}")
            self.talker.connect(self.test_talker_ip, self.port, self.test_talker_username, timeout=self.test_sleep*60, sock=talker_channel)
            self.logger.debug(f"Connection to {self.test_talker_ip} open!")
            if self.test_dut_type != "None":
                dut_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.test_dut_ip, self.port), jumphost_address)
                self.logger.debug(f"Try to connect to DuT with IP {self.test_dut_ip}, Port {self.port}, User {self.test_dut_username}")
                self.dut.connect(self.test_dut_ip, self.port, self.test_dut_username, password=self.test_dut_password,  timeout=self.test_sleep*60, sock=dut_channel)
                self.logger.debug(f"Connection to {self.test_dut_ip} open!")
        except NoValidConnectionsError as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        except SSHException as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        if self.tap:
            self.tap_node.set_missing_host_key_policy(AutoAddPolicy()) 
            try:
                tap_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.tap_node_ip, self.port), jumphost_address)
                self.logger.debug(f"Try to connect to Tap node with IP {self.tap_node_ip}, Port {self.port}, User {self.tap_node_username}")
                self.tap_node.connect(self.tap_node_ip, self.port, self.tap_node_username, timeout=self.test_sleep*60, sock=tap_channel)
                self.logger.debug(f"Connection to {self.tap_node_ip} open!")
            except NoValidConnectionsError as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1
            except SSHException as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1
            except Exception as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1

        if self.interference:
            self.interference_listener.set_missing_host_key_policy(AutoAddPolicy())
            self.interference_talker.set_missing_host_key_policy(AutoAddPolicy())
            interference_listener_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.interference_listener_ip, self.port), jumphost_address)
            interference_talker_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.interference_talker_ip, self.port), jumphost_address)
            try:
                self.interference_listener.connect(self.interference_listener_ip, self.port, self.interference_listener_username, self.interference_listener_password, timeout=self.test_sleep*60, sock=interference_listener_channel)
                self.logger.debug(f"Connection to {self.interference_listener_ip} open!")
                self.interference_talker.connect(self.interference_talker_ip, self.port, self.interference_talker_username, self.interference_talker_password, timeout=self.test_sleep*60, sock=interference_talker_channel)
                self.logger.debug(f"Connection to {self.interference_talker_ip} open!")
            except NoValidConnectionsError as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1
            except SSHException as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1
            except Exception as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1

    def exec(self, client: SSHClient, command: str) -> list:
        """
        Executes command on remote host.

        :param client: A paramiko ssh client, on which the command will be executed.
        :type client: SSHClient
        :param command: What bash command to execute on the remote host.
        :type command: str
        :return: Returns the output as a list.
        :rtype: list[str]
        """
        try:
            stdin, stdout, stderr = client.exec_command(command.rstrip())

            self.logger.debug(f"Command {command.rstrip()}")

            exit_status = int(stdout.channel.recv_exit_status())

            if exit_status == 0:
                # No bash error occured
                output = stdout.readlines()
                self.logger.debug(f"Output: {output}")
                return output

            elif exit_status == 1:
                # Bash error occured
                self.logger.error(stderr.readlines())
                self.error += 1
                # Abort at the place where self.exec was called! To avoid error loops!

        except Exception as e:
            # To try and catch timeout errors
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
            # Abort at the place where self.exec was called! To avoid error loops!

    def copy_to_remote(self, client: SSHClient, src: str, dst: str) -> None:
        """
        Copy a file to a remote host.
        E.g. TSNApp or a Dockerfile.

        :param client: A paramiko ssh client, on which the file will be copied.
        :type client: SSHClient
        :param src: Source location of the file on the localhost.
        :type src: str
        :param dst: Destination file location on the remote host.
        :type dst: str
        :return: None
        """
        try:
            self.logger.debug(f"Send source {src} to destination {dst}")
            ftp_client = client.open_sftp()
            self.logger.debug(f"SFTP opened!")
            ftp_client.put(src, dst)
            ftp_client.close()
        except OSError as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def copy_to_control(self, client: SSHClient, src: str, dst: str) -> None:
        """
        Copy a whole folder to from remote host to control host.
        E.g. Result data.

        :param client: A paramiko ssh client, from which the file will be copied.
        :type client: SSHClient
        :param src: Source location of the file on the remote host.
        :type src: str
        :param dst: Destination file location on the control host.
        :type dst: str
        :return: None
        """
        try:
            self.logger.debug(f"Send source {src} to destination {dst}")
            ftp_client = client.open_sftp()
            self.logger.debug(f"SFTP opened!")
            os.makedirs(dst, exist_ok=True)
            item_list = ftp_client.listdir_attr(src)
            for item in item_list:
                if stat.S_ISDIR(item.st_mode):
                    self.logger.debug(f"Source {src}/{item.filename} is directory")
                    self.copy_to_control(client, f"{src}/{item.filename}", f"{dst}/{item.filename}")
                elif stat.S_ISREG(item.st_mode):
                    self.logger.debug(f"Source {src}/{item.filename} is File")
                    if os.path.isfile(f"{dst}/{item.filename.replace(':','_')}"):
                        self.logger.info(f"Destination file already exists: pass")
                    else:
                        ftp_client.get(f"{src}/{item.filename}", f"{dst}/{item.filename.replace(':','_')}")
            ftp_client.close()
        except OSError as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def delete_on_remote(self, client: SSHClient, path: str) -> None:
        """
        Delete a whole folder to from remote host.
        E.g. Result data of failed experiment.

        :param client: A paramiko ssh client, from which the file will be copied.
        :type client: SSHClient
        :param path: Path of the folder/file on the remote host.
        :type path: str
        :return: None
        """
        try:
            self.logger.debug(f"Remove {path} from remote")
            ftp_client = client.open_sftp()
            self.logger.debug(f"SFTP opened!")
            item_list = ftp_client.listdir_attr(path)
            for item in item_list:
                if stat.S_ISDIR(item.st_mode):
                    self.logger.debug(f"Path {path}/{item.filename} is directory")
                    self.delete_on_remote(client, f"{path}/{item.filename}")
                    ftp_client.rmdir(f"{path}/{item.filename}")
                elif stat.S_ISREG(item.st_mode):
                    self.logger.debug(f"Path {path}/{item.filename} is File")
                    ftp_client.remove(f"{path}/{item.filename}")
            ftp_client.close()
        except OSError as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def delete_experiment(self, measurement_folder: str = None) -> None:
        """
        Delete a whole experiment from all hosts.
        E.g. Result data of failed experiment.

        :param client: A paramiko ssh client, from which the file will be copied.
        :type client: SSHClient
        :param path: Path of the folder/file on the remote host.
        :type path: str
        :return: None
        """
        if measurement_folder is None:
            measurement_folder = self.measurement_folder
        try:
            self.delete_on_remote(self.talker, f"{self.talker_root_directory}/{measurement_folder}")
            self.delete_on_remote(self.listener, f"{self.listener_root_directory}/{measurement_folder}")
            if self.tap:
                self.delete_on_remote(self.tap_node, f"{self.tap_root_directory}/{measurement_folder}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def copy_log(self) -> None:
        """
        Copy the logfile to measurements folder.
        :return: None
        """
        src = f"logging.log"
        dst = f"{self.control_root_directory}/{self.measurement_folder}"
        os.makedirs(dst, exist_ok=True)
        os.system(f"mv {src} {dst}/{self.run_log}")

    def configure_stream_on_monc(self) -> None:
        """
        Configures a new stream on MoNC.
        Triggers the re-computation on MoNC.
        Triggers the re-embedding of the new information on the nxp switches.
        """
        json = {"requests": [{"id":self.stream_id,
                    "src_node": self.stream_src_node,
                    "dst_nodes": self.stream_dst_nodes,
                    "max_frame_size": self.stream_max_frame_size,
                    "interval": self.stream_interval,
                    "max_latency": self.stream_max_latency,
                    "vlan_id": self.stream_vlan_id}]}

        headers = {'Content-type': 'application/json'}
        r = self.monc_session.post(f"{self.monc_url}/stream", json = json, headers=headers)

        if r.status_code == self.monc_stream_request_created:
            self.logger.debug(f"Stream with id: {self.stream_id} was queued successfully!")
        else:
            self.logger.error(f"{r.text}")
            self.error += 1

        # Compute configuration for requested stream
        r = self.monc_session.post(f"{self.monc_url}/action/compute")
        if r.status_code == self.monc_successful_response:
            self.logger.debug(f"Configuration computation was successful!")
        elif r.status_code == self.monc_other_successful_response:
            self.logger.debug(f"Configuration computation kind of successful!")
        else:
            self.logger.error(f"Status code {r.status_code} with message {r.text}")
            self.error += 1

        # Embed stream on hardware
        r = self.monc_session.post(f"{self.monc_url}/action/embed")
        if r.status_code == self.monc_successful_response:
            self.logger.debug(f"Stream with id: {self.stream_id} was embedded successfully!")
        elif r.status_code == self.monc_other_successful_response:
            self.logger.debug(f"Stream with id: {self.stream_id} was kind of embedded successfully!")
        else:
            self.logger.error(f"Status code {r.status_code} with message {r.text}")
            self.error += 1

        if self.abort_on_error == 'y' and self.error > 0:
            self.logger.warning(f"Error occured during run (Abort on Error: {self.abort_on_error}). Aborting test!")
            self.cleanup()
            os._exit(1)

        # Check if other streams are configured on MoNC
        r = self.monc_session.get(f"{self.monc_url}/stream")
        if len(r.json()['queued']) != 0:
            for stream in r.json()['queued']:
                self.logger.warning(f"Found queued stream: {stream['id']}")

        if len(r.json()['computed']) !=0:
            for stream in r.json()['computed']:
                self.logger.warning(f"Found computed stream: {stream['id']}")

        if len(r.json()['unembedded']) !=0:
            for stream in r.json()['unembedded']:
                self.logger.warning(f"Found unembedded stream: {stream['id']}")

        if len(r.json()['unscheduled']) !=0:
            for stream in r.json()['unscheduled']:
                self.logger.warning(f"Found unscheduled stream: {stream['id']}")

        if len(r.json()['embedded']) != 1:
            for stream in r.json()['embedded']:
                if stream['id'] != self.stream_id:
                    self.logger.warning(f"Found embedded stream: {stream['id']}")

    def cleanup_base(self) -> None:
        """
        Cleanup functions that need to be performed between test runs, regardless of the test mode.
        """

        # Delete vlan interface on talker
        try:
            if self.talker is not None and self.test_mode != "native-l2":
                self.logger.info("Deleting vlan subinterface on talker!")
                output = self.exec(self.talker, f"sudo ip link delete vlan{self.stream_vlan_id}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        # Delete vlan interface on listener
        try:
            if self.listener is not None and self.test_mode != "native-l2":
                self.logger.info("Deleting vlan subinterface on listener!")
                output = self.exec(self.listener, f"sudo ip link delete vlan{self.stream_vlan_id}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        # Close ssh connections
        try:
            if self.listener is not None:
                self.logger.info("Closing ssh connection to listener!")
                self.listener.close()
                self.listener = None

            if self.talker is not None:
                self.logger.info("Closing ssh connection to talker!")
                self.talker.close()
                self.talker = None

            if self.dut is not None:
                self.logger.info("Closing ssh connection to dut!")
                self.dut.close()
                self.dut = None
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

            # Close ssh connections
            try:
                if self.interference_listener is not None:
                    self.logger.info("Closing ssh connection to interference listener!")
                    self.interference_listener.close()
                    self.interference_listener = None
            except Exception as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1
            try:
                if self.interference_talker is not None:
                    self.logger.info("Closing ssh connection to interference talker!")
                    self.interference_talker.close()
                    self.interference_talker = None
            except Exception as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1

            # Close ssh connections
            try:
                if self.tap_node is not None:
                    self.logger.info("Closing ssh connection to tap_node!")
                    self.tap_node.close()
                    self.tap_node = None
            except Exception as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1


        # Delete stream configured in MoNC
        try:
            if self.monc:
                # Delete stream!
                r = self.monc_session.delete(f"{self.monc_url}/stream/{self.stream_id}")
                if r.status_code == self.monc_successful_response:
                    self.logger.debug(f"Deleted stream: {self.stream_id} successfully!")
                else:
                    self.logger.error(f"{r.text}")
                    self.error += 1
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        self.logger.warning("The nxp switches were NOT restarted between the test runs!")

    def create_test_dir(self, dev) -> None:
        if dev == "Listener":
            self.cwd = f"{self.listener_root_directory}/{self.measurement_folder}"
            # Create directory for today's test.
            self.logger.info("Creating directory at Listener!")
            output = self.exec(self.listener, f"mkdir -p {self.cwd}/{'/'.join(self.sync_log.split('/')[:-1])}")
        elif dev == "Talker":
            self.cwd = f"{self.talker_root_directory}/{self.measurement_folder}"
            self.logger.info("Creating directory at Talker!")
            output = self.exec(self.talker, f"mkdir -p {self.cwd}/{'/'.join(self.sync_log.split('/')[:-1])}")

    def prepare_PTP(self, dev) -> None:
        if dev == "Listener":
            self.exec(self.listener, "sudo timedatectl set-ntp 1")
            self.logger.info("Copy sync_gPTP to Listener")
            self.cwd = f"{self.listener_root_directory}/{self.measurement_folder}"
            self.copy_to_remote(self.listener, "data/sync_gPTP.sh", f"{self.cwd}/sync_gPTP.sh")
            self.copy_to_remote(self.listener, "data/sync_gPTP.cfg", f"{self.cwd}/sync_gPTP.cfg")
            self.copy_to_remote(self.listener, "data/sync_gPTP_master.cfg", f"{self.cwd}/sync_gPTP_master.cfg")
            # Change permissions on sync_gPTP.sh
            self.logger.info("Changing permissions on sync_gPTP")
            output = self.exec(self.listener, f"chmod +x {self.cwd}/sync_gPTP.sh")
            self.logger.info("Stop NTP and start PTP sync at Listener")
            self.exec(self.listener, "sudo timedatectl set-ntp 0")

        elif dev == "Talker":
            self.cwd = f"{self.talker_root_directory}/{self.measurement_folder}"
            self.exec(self.talker, "sudo timedatectl set-ntp 1")
            self.logger.info("Copy sync_gPTP to Talker")
            self.copy_to_remote(self.talker, "data/sync_gPTP.sh", f"{self.cwd}/sync_gPTP.sh")
            self.copy_to_remote(self.talker, "data/sync_gPTP.cfg", f"{self.cwd}/sync_gPTP.cfg")
            self.copy_to_remote(self.talker, "data/sync_gPTP_master.cfg", f"{self.cwd}/sync_gPTP_master.cfg")
            self.logger.info("Changing permissions on sync_gPTP")
            output = self.exec(self.talker, f"chmod +x {self.cwd}/sync_gPTP.sh")
            self.logger.info("Stop NTP at Talker ")
            self.exec(self.talker, "sudo timedatectl set-ntp 0")

    def config_performance(self, dev) -> None:
        if dev == "Listener":
            self.logger.info("Copy config_performace to Listener")
            self.cwd = f"{self.listener_root_directory}/{self.measurement_folder}"
            self.copy_to_remote(self.listener, "data/config_performance.sh", f"{self.cwd}/config_performance.sh")
            # Change permissions on config_performance
            self.logger.info("Changing permissions on config_performance.sh")
            output = self.exec(self.listener, f"chmod +x {self.cwd}/config_performance.sh")
            self.logger.info("Start performace mode at Listener")
            output = self.exec(self.listener, f"sudo {self.cwd}/config_performance.sh  {self.listener_interface}")
        elif dev == "Talker":
            self.logger.info("Copy config_performace to Talker")
            self.cwd = f"{self.talker_root_directory}/{self.measurement_folder}"
            self.copy_to_remote(self.talker, "data/config_performance.sh", f"{self.cwd}/config_performance.sh")
            # Change permissions on config_performance
            self.logger.info("Changing permissions on config_performance.sh")
            output = self.exec(self.talker, f"chmod +x {self.cwd}/config_performance.sh")
            self.logger.info("Start performace mode at Talker")
            output = self.exec(self.talker, f"sudo {self.cwd}/config_performance.sh  {self.talker_interface}")

    def start_PTP_DUT(self) -> None:
        # This should be done manually due to inconsistencies that appeared using the code below.
        if self.test_dut_type == "Kontron":
            pass
            # self.logger.info("Start PHY2SYS sync at DuT")
            # dut_thread = threading.Thread(target=self.exec, name="DuT-Sync-Thread", args=(self.dut, f"ptp 0 local-clock update"))
            # dut_thread.daemon = True
            # dut_thread.start()
            # dut_thread.join(timeout=5)
        if self.test_dut_type == "Relyum":
            pass
            # talker_sync_thread = threading.Thread(target=self.exec, name="Talker-Sync-Thread", args=(self.talker, f"sudo {self.cwd}/sync_gPTP.sh {self.talker_interface} {self.cwd}/sync_gPTP_master.cfg >> {self.cwd}/{self.sync_log}"))
            # talker_sync_thread.daemon = True
            # talker_sync_thread.start()
            # dut_sync_thread = threading.Thread(target=self.exec, name="DuT-Sync-Thread", args=(self.dut, f"sudo phc2sys -s eth0 -m -c CLOCK_REALTIME --step_threshold=1 -O 0"))
            # dut_sync_thread.daemon = True
            # dut_sync_thread.start()
            # self.logger.info("Wait 60s until Switch is syncronized...")
            # talker_sync_thread.join(timeout=10) # Used to initialize Relyum Switch time min 30s to successfully kill phc2sys
            # dut_sync_thread.join(timeout=60)
            # sleep(30)

    
    def reboot_all(self) -> None:
        "Reboot all end stations and the DUT, not tested and NOT WORKING"
        self.exec(self.talker, "sudo reboot")
        self.exec(self.listener, "sudo reboot")
        self.exec(self.dut, "sudo reboot")
        sleep(60)
        self.open_connections()

    def config_interfaces(self) -> None:
        self.exec(self.talker, "sudo ip l set enp1s0 up")
        self.exec(self.talker, "sudo ip a a 192.168.180.34/24 dev enp1s0")
        self.exec(self.listener, "sudo ip l set enp1s0 up")
        self.exec(self.listener, "sudo ip a a 192.168.180.33/24 dev enp1s0")

    def configure_DUT(self) -> None:
        # Load configuration within the DUT. This resulted in inconsistent behavior.
        if self.test_dut_type == "Kontron":
            # self.logger.info("Factory reset Kontron")
            # dut_thread = threading.Thread(target=self.exec, name="DuT-Sync-Thread", args=(self.dut, f"reload defaults force"))
            # dut_thread.daemon = True
            # dut_thread.start()
            # dut_thread.join(timeout=5)
            # sleep(30)
            self.logger.info("Load DUT config")
            with self.dut.invoke_shell() as cli:
                cli.settimeout(0.5)
                cli.send(f"copy flash:{self.dut_config} running-config syntax-check\n")
                sleep(20)
            # dut_thread.daemon = True
            # dut_thread.start()
            # dut_thread.join(timeout=15)

            # try:
            #     self.dut.close()
            # except:
            #     self.logger.warning("Could not close dut connection!")
            # self.dut = SSHClient()
            # self.dut.set_missing_host_key_policy(AutoAddPolicy())
            # dut_channel = self.jumphost_transport.open_channel("direct-tcpip", (self.test_dut_ip, self.port), jumphost_address)
            # self.logger.debug(f"Try to connect to DuT with IP {self.test_dut_ip}, Port {self.port}, User {self.test_dut_username}")
            # self.dut.connect(self.test_dut_ip, self.port, self.test_dut_username, password="",  timeout=self.test_sleep*60, sock=dut_channel)
            # self.logger.debug(f"Connection to {self.test_dut_ip} open!")

            # self.logger.info("Start PHY2SYS sync at DuT")
            # dut_thread = threading.Thread(target=self.exec, name="DuT-Sync-Thread", args=(self.dut, f"ptp 0 local-clock update"))
            # dut_thread.daemon = True
            # dut_thread.start()
            # dut_thread.join(timeout=5)
        if self.test_dut_type == "Relyum":
            pass

    def prepare_test(self) -> None:
        """
        Certain actions have to be performed on both the listener and talker, regardless of the mode.
        Those are performance measures and time synchronisation.
        :return: None
        """
        try:
            # self.reboot_all()
            # self.configure_DUT()
            self.create_test_dir("Listener")
            self.config_performance("Listener")
            self.create_test_dir("Talker")
            self.config_performance("Talker")
            self.config_interfaces()
            self.prepare_PTP("Listener")
            self.prepare_PTP("Talker")
            # self.start_PTP_DUT()
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def test_base(self, client: SSHClient, app_mode: str) -> None:
        """
        Certain actions have to be performed on both the listener and talker, regardless of the mode.

        :param client: A paramiko ssh client, on which the test setup commands will be executed.
        :type client: SSHClient
        :param app_mode: Is the test_base function called for a listener or a talker.
        :type app_mode: str
        :return: None
        """
        if app_mode == "listener":
            self.logger.debug(f"Setting CWD to {self.listener_root_directory}/{self.measurement_folder}")
            self.cwd = f"{self.listener_root_directory}/{self.measurement_folder}"
        elif app_mode == "talker":
            self.logger.debug(f"Setting CWD to {self.listener_root_directory}/{self.measurement_folder}")
            self.cwd = f"{self.talker_root_directory}/{self.measurement_folder}"

        # Create directory for today's test.
        self.logger.info("Creating directories to save test output!")
        output = self.exec(client, f"mkdir -p {self.cwd}/logs")

        # Copy tsn_test_app to remote for today's test.
        self.logger.info("Copying tsn_test_app!")
        output = self.exec(client, f"ls {self.cwd}")
        if not "tsn_test_app\n" in output:
            self.copy_to_remote(client, "data/tsn_test_app", f"{self.cwd}/tsn_test_app")

        # Change permissions on tsn_test_app
        self.logger.info("Changing permissions on tsn_test_app")
        output = self.exec(client, f"chmod +x {self.cwd}/tsn_test_app")

        # Copy enableETF.sh to remote
        self.logger.info("Copying enableETF.sh")
        output = self.exec(client, f"ls {self.cwd}")
        if not "enableETF.sh" in output:
            self.copy_to_remote(client, "data/enableETF.sh", f"{self.cwd}/enableETF.sh")

        # Change permissions on enableETF.sh
        self.logger.info("Changing permissions on enableETF.sh")
        output = self.exec(client, f"chmod +x {self.cwd}/enableETF.sh")

        # Copy test's configuration for today's test in directory (to know afterwards the test parameters).
        self.logger.info("Copying test config to remote (for backup)!")
        output = self.exec(client, f"ls {self.cwd}")
        if not "config.ini" in output:
            self.copy_to_remote(client, self.config_file, f"{self.cwd}/config.ini")

        if app_mode == "listener":
            self.logger.info("Restart PTP sync at Listener")
            if self.ptp_master == "listener":
                listener_sync_thread = threading.Thread(target=self.exec, name="Listener-Sync-Thread", args=(self.listener, f"sudo {self.cwd}/sync_gPTP.sh {self.listener_interface} {self.cwd}/sync_gPTP_master.cfg  >> {self.cwd}/{self.sync_log}"))
            else:
                listener_sync_thread = threading.Thread(target=self.exec, name="Listener-Sync-Thread", args=(self.listener, f"sudo {self.cwd}/sync_gPTP.sh {self.listener_interface} {self.cwd}/sync_gPTP.cfg  >> {self.cwd}/{self.sync_log}"))
            listener_sync_thread.daemon = True
            listener_sync_thread.start()

            if self.monc: # If Monc is activated
                self.logger.info("Monc connection is activated!")
                # Authenticate to MoNC
                self.logger.info("Authenticating to MoNC!")
                self.__authenticate_monc()

                # Configure stream on MoNC
                self.logger.info("Configuring stream on MoNC")
                self.configure_stream_on_monc()
            else:
                self.logger.warning("Monc connection is deactivated!")
            if self.test_mode != "native-l2":
                # Create vlan subinterface
                self.logger.info("Creating vlan subinterface on remote!")
                output = self.exec(client, f"sudo ip link add link {self.listener_interface} name vlan{self.stream_vlan_id} type vlan id {self.stream_vlan_id}")
                # Assign IP Address  and broadcast address to vlan subinterface
                self.logger.info("Assigning ip address to vlan subinterface on listener!")
                output = self.exec(client, f"sudo ip addr add {self.listener_vlan_subinterface_ip}/24 brd + dev vlan{self.stream_vlan_id}")

        elif app_mode == "talker":
            self.logger.info("Restart PTP sync at Talker")
            if self.ptp_master == "talker":
                talker_sync_thread = threading.Thread(target=self.exec, name="Talker-Sync-Thread", args=(self.talker, f"sudo {self.cwd}/sync_gPTP.sh {self.talker_interface} {self.cwd}/sync_gPTP_master.cfg >> {self.cwd}/{self.sync_log}"))
            else:
                talker_sync_thread = threading.Thread(target=self.exec, name="Talker-Sync-Thread", args=(self.talker, f"sudo {self.cwd}/sync_gPTP.sh {self.talker_interface} {self.cwd}/sync_gPTP.cfg >> {self.cwd}/{self.sync_log}"))
            talker_sync_thread.daemon = True
            talker_sync_thread.start()
            if self.test_mode != "native-l2":
                # Create vlan subinterface
                self.logger.info("Creating vlan subinterface on talker!")
                output = self.exec(self.talker, f"sudo ip link add link {self.talker_interface} name vlan{self.stream_vlan_id} type vlan id {self.stream_vlan_id}")
                # Assign IP Address and broadcast address to vlan subinterface
                self.logger.info("Assigning ip addres to vlan subinterface on talker!")
                output = self.exec(self.talker, f"sudo ip addr add {self.talker_vlan_subinterface_ip}/24 brd + dev vlan{self.stream_vlan_id}")
        if self.test_mode != "native-l2":
            # Change subinterface status from down to up
            self.logger.info("Changing vlan subinterface from down to up on remote!")
            output = self.exec(client, f"sudo ip link set dev vlan{self.stream_vlan_id} up")
# interference
    def start_interference(self) -> None:
        self.start_interference_talker()
        self.start_interference_listener()
    
    def start_interference_talker(self) -> None:
        # Create vlan subinterface
        self.logger.info("Creating vlan subinterface on interference talker!")
        output = self.exec(self.interference_talker, f"sudo ip link add link {self.interference_talker_interface} name vlan{self.interference_vlan_id} type vlan id {self.interference_vlan_id} egress-qos-map 0:5")

        # Assign IP Address and broadcast address to vlan subinterface
        self.logger.info("Assigning ip addres to vlan subinterface on talker!")
        output = self.exec(self.interference_talker, f"sudo ip addr add {self.interference_talker_vlan_subinterface_ip}/24 brd + dev vlan{self.interference_vlan_id}")

        # Change subinterface status from down to up
        self.logger.info("Changing vlan subinterface from down to up on talker!")
        output = self.exec(self.interference_talker, f"sudo ip link set dev vlan{self.interference_vlan_id} up")
    
        interference_talker_thread = []
        for i in range(self.interference_threads):
            interference_talker_thread[i] = threading.Thread(target=self.exec, name="Interference-Talker-Thread", args=(self.interference_talker, f"echo KILLME_INTERFERENCE_TALKER && iperf3 -c {self.interference_destination_ip} -u -b 0 -Z --length 1448B -p {self.interference_port + i} -t {self.interference_time}"))
            interference_talker_thread[i].daemon = True
            interference_talker_thread[i].start()

    def start_interference_listener(self) -> None:
        # Create vlan subinterface
        self.logger.info("Creating vlan subinterface on interference listener!")
        output = self.exec(self.interference_listener, f"sudo ip link add link {self.interference_listener_interface} name vlan{self.interference_vlan_id} type vlan id {self.interference_vlan_id} egress-qos-map 0:5")

        # Assign IP Address and broadcast address to vlan subinterface
        self.logger.info("Assigning ip addres to vlan subinterface on listener!")
        output = self.exec(self.interference_listener, f"sudo ip addr add {self.interference_listener_vlan_subinterface_ip}/24 brd + dev vlan{self.interference_vlan_id}")

        # Change subinterface status from down to up
        self.logger.info("Changing vlan subinterface from down to up on listener!")
        output = self.exec(self.interference_listener, f"sudo ip link set dev vlan{self.interference_vlan_id} up")

        interference_listener_thread = []
        for i in range(self.interference_threads):
            interference_listener_thread[i] = threading.Thread(target=self.exec, name="Interference-Listener-Thread", args=(self.interference_listener, f"echo KILLME_INTERFERENCE_LISTENER && iperf3 -s -p {self.interference_port + i}"))
            interference_listener_thread[i].daemon = True
            interference_listener_thread[i].start()

    def stop_interference(self) -> None:
        # Kill Talkers
        try:
            # Make sure the tsn_test_app process is killed in case of a CTRL-C or infinite mode!
            # If the process is left running the next run will result in a Segmenation fault!
            self.logger.info("Killing tsn_test_app process on interference talker!")
            output = self.exec(self.interference_talker, f"pgrep -f KILLME_INTERFERENCE_TALKER")
            while output is not None:
                output = output.split("\n")[0]
                parent_pid = output[-1].rstrip()
                output = self.exec(self.interference_talker, f"sudo pkill -P {parent_pid}")
                output = self.exec(self.interference_talker, f"pgrep -f KILLME_INTERFERENCE_TALKER")
        except IndexError as e:
            self.logger.warning("tsn_test_app process on interference talker had already finished!")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        # Kill Listeners
        try:
            # Make sure the tsn_test_app process is killed in case of a CTRL-C or infinite mode!
            # If the process is left running the next run will result in a Segmenation fault!
            self.logger.info("Killing tsn_test_app process on interference listener!")
            output = self.exec(self.interference_listener, f"pgrep -f KILLME_INTERFERENCE_LISTENER")
            while output is not None:
                output = output.split("\n")[0]
                parent_pid = output[-1].rstrip()
                output = self.exec(self.interference_listener, f"sudo pkill -P {parent_pid}")
                output = self.exec(self.interference_listener, f"pgrep -f KILLME_INTERFERENCE_LISTENER")
            else:
                self.logger.warning("tsn_test_app process on interference listener had already finished!")
                # The exec function added an error, because the bash process exited with a 1, but
                # it is not really an error since the process had finished normally.
                # The tsn_test_app starts in non infinite mode.
                self.error -= 1
        except IndexError as e:
            self.logger.warning("tsn_test_app process on interference listener had already finished!")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def cleanup_interference(self) -> None:
        # Delete vlan interface on talker
        try:
            if self.interference_talker is not None:
                self.logger.info("Deleting vlan subinterface on interference talker!")
                output = self.exec(self.interference_talker, f"sudo ip link delete vlan{self.interference_vlan_id}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        # Delete vlan interface on listener
        try:
            if self.interference_listener is not None:
                self.logger.info("Deleting vlan subinterface on interference listener!")
                output = self.exec(self.interference_listener, f"sudo ip link delete vlan{self.interference_vlan_id}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
# native
    def start_native_listener(self) -> None:
        """
        Starts and configures everything needed for a tsn_test_app listener in native mode.
        For one run of one test!
        """

        self.test_base(self.listener, "listener")

        # Start listener in thread to make it non-blocking!
        self.logger.info(f"Starting tsn_test_app listener({self.test_mode})!")
        if self.test_mode == "native-l2":
            listener_thread = threading.Thread(target=self.exec, name="Listener-Thread", args=(self.listener, f"echo KILLME_LISTENER && cd {self.cwd} && sudo ./tsn_test_app \
                                                          -l \
                                                          -i {self.listener_interface} \
                                                          -F \
                                                          --timeout 500 \
                                                          -R 80 \
                                                          -r {self.listener_timestamping}"))
        else:    
            listener_thread = threading.Thread(target=self.exec, name="Listener-Thread", args=(self.listener, f"echo KILLME_LISTENER && cd {self.cwd} && sudo ./tsn_test_app \
                                                          -l \
                                                          -F \
                                                          -u \
                                                          -d {self.listener_vlan_subinterface_ip}:{self.listener_tsn_app_port} \
                                                          -r {self.listener_timestamping}"))
        listener_thread.daemon = True
        listener_thread.start()

    def start_native_talker(self) -> None:
        """
        Starts and configures everything needed for a tsn_test_app in native mode!
        For one run of one test!
        """

        self.test_base(self.talker, "talker")

        # Start talker
        self.logger.info("Starting tsn_test_app talker({self.test_mode})!")
        if self.talker_timestamping == "ETF":
            # Configure ETF on talker
            output = self.exec(self.talker, f"cd {self.cwd} && sudo ./enableETF.sh {self.talker_interface}")
            # wait a little for tc to do its work
            self.logger.info(f"Sleep for 1 minute to achieve synchronisation")
            sleep(60)
        
        self.logger.info(f"Start Test now ({time()})")
        output = self.exec(self.listener, f"echo START_Test >> {self.listener_root_directory}/{self.measurement_folder}/{self.sync_log}")
        output = self.exec(self.talker, f"echo START_Test >> {self.talker_root_directory}/{self.measurement_folder}/{self.sync_log}")
        if self.interference:
            self.start_interference()
        if self.test_mode == "native-l2":
            output = self.exec(self.talker, f"cd {self.cwd} && sudo ./tsn_test_app \
                                                                                    -t \
                                                                                    -i {self.talker_interface} \
                                                                                    -p {self.talker_provision_time} \
                                                                                    -c {self.talker_cycle_time} \
                                                                                    -L {self.talker_packet_lenght} \
                                                                                    -n {self.talker_packets} \
                                                                                    -o {self.talker_offset} \
                                                                                    -B {self.talker_burst} \
                                                                                    -V {self.talker_vlan_id} \
                                                                                    -s {self.talker_timestamping} \
                                                                                    -d {self.talker_dst_mac} \
                                                                                    -S 80 \
                                                                                    {self.talker_params}")
        else:
            output = self.exec(self.talker, f"cd {self.cwd} && sudo ./tsn_test_app \
                                                                                    -t \
                                                                                    -i vlan{self.stream_vlan_id} \
                                                                                    -p {self.talker_provision_time} \
                                                                                    -u \
                                                                                    -c {self.talker_cycle_time} \
                                                                                    -L {self.talker_packet_lenght} \
                                                                                    -n {self.talker_packets} \
                                                                                    -o {self.talker_offset} \
                                                                                    -V {self.talker_vlan_id} \
                                                                                    -s {self.talker_timestamping} \
                                                                                    -d {self.talker_destination} {self.talker_params}")            
        output = self.exec(self.listener, f"echo END_Test >> {self.listener_root_directory}/{self.measurement_folder}/{self.sync_log}")
        output = self.exec(self.talker, f"echo END_Test >> {self.talker_root_directory}/{self.measurement_folder}/{self.sync_log}")
        self.logger.info("tsn_test_app talker finished!")
        if self.interference:
            self.logger.info("Stop interference traffic.")
            self.stop_interference()

    def cleanup_native(self) -> None:
        """
        Cleanup the listener and talker after a native test run.
        """
        # remove configured queueing discipline in case of ETF
        if self.talker_timestamping == "ETF":
            output = self.exec(self.talker, f"sudo tc qdisc del dev {self.talker_interface} root")
            # wait a little for tc to do its work
            sleep(10)            

        try:
            # Make sure the tsn_test_app process is killed in case of a CTRL-C or infinite mode!
            # If the process is left running the next run will result in a Segmenation fault!
            self.logger.info("Killing tsn_test_app process on listener!")
            output = self.exec(self.listener, f"pgrep -f KILLME_LISTENER")
            if output is not None:
                parent_pid = output[-1].rstrip()
                output = self.exec(self.listener, f"sudo pkill -P {parent_pid}")
            else:
                self.logger.warning("tsn_test_app process on listener had already finished!")
                # The exec function added an error, because the bash process exited with a 1, but
                # it is not really an error since the process had finished normally.
                # The tsn_test_app starts in non infinite mode.
                self.error -= 1
        except IndexError as e:
            self.logger.warning("tsn_test_app process on listener had already finished!")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        if self.tap:
            self.cleanup_taps()
        if self.interference:
            self.cleanup_interference()

        self.collect_results()
        self.cleanup_base()
# container
    def start_container_listener(self) -> None:
        """
        Starts and configures everything needed for a tsn_test_app listener in native mode.
        For one run of one test!
        """

        self.test_base(self.listener, "listener")

        # Copy Dockerfile to remote host
        self.logger.info("Copying Dockerfile to listener!")
        output = self.exec(self.listener, f"ls {self.cwd}")
        if not "Dockerfile.listener" in output:
            self.copy_to_remote(self.listener, "./Dockerfile.listener", f"{self.cwd}/Dockerfile.listener")

        # Build container
        self.logger.info("Building container on listener!")
        output = self.exec(self.listener, f"cd {self.cwd} && sudo docker build -f Dockerfile.listener -t performance-test-listener-container .")

        # Create docker network
        self.logger.info("Creating docker network on listener!")
        output = self.exec(self.listener, f"sudo docker network create \
                  -d {self.docker_network_driver} \
                  --subnet={self.docker_listener_network_subnet} \
                  -o ipvlan_mode=l3 \
                  -o parent=vlan{self.stream_vlan_id} \
                  network-{self.test_id}")

        # Start docker listener in our docker network
        # The container needs to be privileged so that we can set the interface in promiscuous mode!
        self.logger.info("Starting docker container in docker network on listener!")
        listener_thread = threading.Thread(target=self.exec, name="Listener-Thread", args=(self.listener, f"sudo docker run -v {self.cwd}/logs:/logs \
                                --privileged \
                                --entrypoint sudo \
                                --network=network-{self.test_id} \
                                --ip {self.docker_listener_ip} \
                                performance-test-listener-container \
                                ./tsn_test_app -l \
                                -i eth0 \
                                -F \
                                -u \
                                -s {self.listener_timestamping} \
                                -d {self.docker_listener_ip}:{self.listener_tsn_app_port}"))
        listener_thread.daemon = True
        listener_thread.start()

    def start_container_talker(self) -> None:
        """
        Start a tsn-app in talker mode inside a container
        """

        self.test_base(self.talker, "talker")

        # Copy Dockerfile to remote host
        self.logger.info("Copying Dockerfile to talker!")
        output = self.exec(self.talker, f"ls {self.cwd}")
        if not "Dockerfile.talker" in output:
            self.copy_to_remote(self.talker, "./Dockerfile.talker", f"{self.cwd}/Dockerfile.talker")

        # Build container
        self.logger.info("Building container on talker!")
        output = self.exec(self.talker, f"cd {self.cwd} && sudo docker build -f Dockerfile.talker -t performance-test-talker-container .")

        # Create docker network
        self.logger.info("Creating docker network on talker!")
        output = self.exec(self.talker, f"sudo docker network create \
                  -d {self.docker_network_driver} \
                  --subnet={self.docker_talker_network_subnet} \
                  -o ipvlan_mode=l3 \
                  -o parent=vlan{self.stream_vlan_id} \
                  network-{self.test_id}")

        # Start Interference traffic
        if self.interference:
            self.start_interference()
        
        # Start docker talker
        # The container needs to be privileged so that we can set the interface in promiscuous mode!
        self.logger.info("Starting docker container in docker network on talker!")
        output = self.exec(self.talker, f"sudo docker run --privileged \
                                                    --entrypoint sudo \
                                                    --network=network-{self.test_id} \
                                                    --ip {self.docker_talker_ip} \
                                                    performance-test-talker-container \
                                                    ./tsn_test_app -t \
                                                    -i eth0 \
                                                    -p {self.talker_provision_time} \
                                                    -u \
                                                    -n {self.talker_packets} \
                                                    -V {self.talker_vlan_id} \
                                                    -s {self.talker_timestamping} \
                                                    -d {self.docker_listener_ip}")
        
        if self.interference:
            self.stop_interference()

    def cleanup_container(self) -> None:
        """
        Clean up function for container runs.
        """

        # Stop listener container
        try:
            if self.listener is not None:
                # Check if a container event exists, to avoid getting into an infinite error loop
                output = self.exec(self.listener, "docker ps | grep performance-test-listener-container | awk '{{print $1}}'")

                if output:
                    self.logger.info("Stopping container on listener!")
                    output = self.exec(self.listener, f"sudo docker stop {output[-1]}")

        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        # Stop talker container
        try:
            if self.talker is not None:
                # Check if a container event exists, to avoid getting into an infinite error loop
                output = self.exec(self.talker, "docker ps | grep performance-test-talker-container | awk '{{print $1}}'")

                if output:
                    self.logger.info("Stopping container on talker!")
                    output = self.exec(self.talker, f"sudo docker stop {output[-1]}")

        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        # Delete listener docker network
        try:
            if self.listener is not None:
                self.logger.info("Deleting docker network on listener!")
                output = self.exec(self.listener, f"sudo docker network rm network-{self.test_id}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        # Delete talker docker network
        try:
            if self.talker is not None:
                self.logger.info("Deleting docker network on talker!")
                output = self.exec(self.talker, f"sudo docker network rm network-{self.test_id}")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        
        if self.interference:
            self.cleanup_interference()
        
        self.cleanup_base()
# kubernetes
    def start_kubernetes_listener_talker(self) -> None:
        """
        Starts the kubernetes listener and talker applicationgroup,
        through the QoS Scheduler in Kubernetes.
        """
        self.cwd = f"{self.test_root_directory}/{self.measurement_folder}"

        # Create directory for today's test on listener.
        self.logger.info("Creating directories to save test output on talker!")
        output = self.exec(self.listener, f"mkdir -p {self.cwd}")

        # Create directory for today's test on talker.
        self.logger.info("Creating directories to save test output on listener!")
        output = self.exec(self.talker, f"mkdir -p {self.cwd}")

        # Copy configuration file on listener!
        self.logger.info("Copying test config to remote (for backup)!")
        output = self.exec(self.listener, f"ls {self.cwd}")
        if not "config.ini" in output:
            self.copy_to_remote(self.listener, self.config_file, f"{self.cwd}/config.ini")

        # Create logs directory for today's test.
        self.logger.info("Creating directories to save test output!")
        output = self.exec(self.listener, f"mkdir -p {self.cwd}/logs")

        # Copy tsn_test_app to talker, to be able to build the container.
        self.logger.info("Copying tsn_test_app!")
        output = self.exec(self.talker, f"ls {self.cwd}")
        if not "tsn_test_app" in output:
            self.copy_to_remote(self.talker, "./tsn_test_app", f"{self.cwd}/tsn_test_app")

        # Copy talker Dockerfile to remote host
        self.logger.info("Copying Dockerfile to talker!")
        output = self.exec(self.talker, f"ls {self.cwd}")
        if not "Dockerfile.talker" in output:
            self.copy_to_remote(self.talker, "./Dockerfile.talker", f"{self.cwd}/Dockerfile.talker")

        # Build talker container on talker
        self.logger.info("Building container on talker!")
        output = self.exec(self.talker, f"cd {self.cwd} && sudo docker build -f Dockerfile.talker -t performance-test-talker-container .")

        # Copy tsn_test_app to listener, to be able to build the container.
        self.logger.info("Copying tsn_test_app!")
        output = self.exec(self.listener, f"ls {self.cwd}")
        if not "tsn_test_app" in output:
            self.copy_to_remote(self.listener, "data/tsn_test_app", f"{self.cwd}/tsn_test_app")

        # Copy listener Dockerfile to remote host
        self.logger.info("Copying Dockerfile to listener!")
        output = self.exec(self.listener, f"ls {self.cwd}")
        if not "Dockerfile.listener" in output:
            self.copy_to_remote(self.listener, "./Dockerfile.listener", f"{self.cwd}/Dockerfile.listener")

        # Buid listener container on listener
        self.logger.info("Building container on listener!")
        output = self.exec(self.listener, f"cd {self.cwd} && sudo docker build -f Dockerfile.listener -t performance-test-listener-container .")

        # Create tar archive from kubernetes directory
        self.logger.info("Creating tar archive from kubernetes directory on localhost")
        os.system(f"tar -cvzf {self.kubernetes_dir}.tar.gz {self.kubernetes_dir}")

        # Copy kubernetes tar archive to remote host
        self.logger.info("Copying kubernetes archive to remote!")
        self.copy_to_remote(self.listener, f"./{self.kubernetes_dir}.tar.gz", f"{self.cwd}/{self.kubernetes_dir}.tar.gz")

        # Unarchive kubernetes.tar.gz on remote host
        self.logger.info("Unarchiving kubernetes on remote!")
        output = self.exec(self.listener, f"cd {self.cwd} && tar -xzf {self.kubernetes_dir}.tar.gz")

        # Create Namespace
        self.logger.info("Creating kubernetes namespace!")
        output = self.exec(self.listener, f"kubectl apply -f {self.cwd}/{self.kubernetes_dir}/namespace.yml")

        # Change the path in the peristent volume template
        self.logger.info("Chaning path of persistent volume on listener!")
        output = self.exec(self.listener, f"cd {self.cwd}/{self.kubernetes_dir} && sed -i --expression 's@DIRECTORY_PATH@{self.cwd}/logs@g' persistent_volume.yml")

        # Create PersistentVolume
        self.logger.info("Creating kubernetes persistent volume!")
        output = self.exec(self.listener, f"kubectl apply -f {self.cwd}/{self.kubernetes_dir}/persistent_volume.yml")

        # Create PeristentVolumeClaim
        self.logger.info("Creating kubernetes persistent volume claim!")
        output = self.exec(self.listener, f"kubectl apply -f {self.cwd}/{self.kubernetes_dir}/persistent_volume_claim.yml")

        # Deploy QoS ApplicationGroup
        self.logger.info("Creating kubernetes tsn app application group!")
        if self.test_mode == "kubernetes-qos":
            output = self.exec(self.listener, f"kubectl apply -f {self.cwd}/{self.kubernetes_dir}/tsnapp_application_group_tsn.yml")
        else:
            output = self.exec(self.listener, f"kubectl apply -f {self.cwd}/{self.kubernetes_dir}/tsnapp_application_group_be.yml")
        while True:
            # Check the status of the ApplicationGroup
            status = self.exec(self.listener, f"kubectl get applications -n k8s-performance-test-runs-ns | awk '{{ print $2 }}' | grep -v STATUS")
            if status[-1].strip() == "Failed":
                self.logger.error("Deployment via the Scheduler FAILED!")
                self.error += 1
                # No reason to continue if deployment failed
                return
            elif status[-1].strip() == "Pending":
                sleep(0.5)
            elif status[-1].strip() == "Waiting":
                sleep(0.5)
            elif status[-1].strip() == "Running":
                if self.interference:
                    self.stop_interference()
                break
            else:
                self.logger.warning(f"QoS application is in an unknown status: {status[-1].strip()}")

        # We need to wait a lit bit, before the pods are viewable in the namespace
        # This time varies and i am not sure how to check if there are pods in the namespace
        # without triggering an error in the script.
        sleep(10)
        self.logger.info("Waiting for ApplicationGroups to have a running status!")
        output = ["Not running"]
        try:
            while output[-1] != "Running Running ":
                output = self.exec(self.listener, f"kubectl get pods -n k8s-performance-test-runs-ns -o wide | awk '{{print $3}}' | grep -v STATUS | tr '\n' ' '")
                sleep(1)

        except TypeError as e:
            # If the output of the exec command is empty.
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

        if self.interference:
            self.stop_interference()

    def cleanup_kubernetes(self) -> None:
        """
        Cleanup kubernetes test components between the runs.
        """

        # Delete Kubernetes objects
        self.logger.info("Deleting all Kubernetes objects!")
        if self.test_mode == "kubernetes-qos":
            output = self.exec(self.listener, f"kubectl delete -f {self.cwd}/{self.kubernetes_dir}/tsnapp_application_group_tsn.yml")
        else:
            output = self.exec(self.listener, f"kubectl delete -f {self.cwd}/{self.kubernetes_dir}/tsnapp_application_group_be.yml")
        output = self.exec(self.listener, f"kubectl delete -f {self.cwd}/{self.kubernetes_dir}/persistent_volume_claim.yml")
        output = self.exec(self.listener, f"kubectl delete -f {self.cwd}/{self.kubernetes_dir}/persistent_volume.yml")
        output = self.exec(self.listener, f"kubectl delete -f {self.cwd}/{self.kubernetes_dir}/namespace.yml")

        self.logger.info(f"Deleting {self.kubernetes_dir}.tar.gz on localhost")
        os.system(f"rm {self.kubernetes_dir}.tar.gz")

        if self.interference:
            self.cleanup_interference()
        
        # Restart nxp's
        self.logger.warning("The nxp switches were NOT restarted between the test runs!")
# start
    def start_native_test(self) -> None:
        """
        Start a native test.
        The test consists of multiple runs!
        """

        self.logger.info(f"Total approximate test runtime: {self.test_runs*(self.test_sleep + self.test_packets/60000)} minutes")

        for i in range(0, self.test_runs):
            self.logger.info(f"Test run number: {i+1}")
            # Set the test and stream id
            self.test_id = self.test_id.split("_")[0] + "_" + str(i+1)
            self.stream_id = self.stream_id.split("_")[0] + "_" + str(i+1)

            # Using named thread to make logging output more readable
            if self.tap:
                start_taps_thread = threading.Thread(target=self.start_taps, name="Start-Taps")
                start_taps_thread.daemon = True
                start_taps_thread.start()
                start_taps_thread.join()

            # Using named thread to make logging output more readable
            start_listener_thread = threading.Thread(target=self.start_native_listener, name="Start-Native-Listener-Thread")
            start_listener_thread.daemon = True
            start_listener_thread.start()
            start_listener_thread.join()

            # Using named thread to make logging output more readable
            start_talker_thread = threading.Thread(target=self.start_native_talker, name="Start-Native-Talker-Thread")
            start_talker_thread.daemon = True
            start_talker_thread.start()
            start_talker_thread.join()

            if self.abort_on_error == 'y' and self.error > 0:
                self.logger.warning(f"{self.error} error(s) occured during test run. Aborting the remaining {self.test_runs - i - 1} runs!")
                self.cleanup()
                os._exit(1)
            else:
                self.logger.warning(f"{self.error} error(s) occured during test run. Continuing with the remaining {self.test_runs - i - 1} runs!")

            if self.test_runs - i - 1 > 0:
                self.logger.info("Sleeping...")
                sleep(10*self.test_sleep)

            # Clean up after sleeping so that:
            # If you ctrl-c while sleeping you don't get weird errors because you have already closed the connections
            # Prometheus has time to retrieve data from the tsn-test-app-exproter
            self.cleanup_native()
            self.__reset()

    def start_container_test(self) -> None:
        """
        Starts a container test.
        The test consists of multiple runs!
        """

        self.logger.info(f"Total approximate test runtime: {self.test_runs*(self.test_sleep + self.test_packets/60000)} minutes")

        for i in range(0, self.test_runs):
            self.logger.info(f"Test run number: {i+1}")
            # Set the test and stream id
            self.test_id = self.test_id.split("_")[0] + "_" + str(i+1)
            self.stream_id = self.stream_id.split("_")[0] + "_" + str(i+1)

            # Using named thread to make logging output more readable
            start_listener_thread = threading.Thread(target=self.start_container_listener, name="Start-Container-Listener-Thread")
            start_listener_thread.daemon = True
            start_listener_thread.start()
            start_listener_thread.join()

            # Using named thread to make logging output more readable
            start_talker_thread = threading.Thread(target=self.start_container_talker, name="Start-Container-Talker-Thread")
            start_talker_thread.daemon = True
            start_talker_thread.start()
            start_talker_thread.join()

            if self.abort_on_error == 'y' and self.error > 0:
                self.logger.warning(f"{self.error} error(s) occured during test run. Aborting the remaining {self.test_runs - i - 1} runs!")
                self.cleanup()
                os._exit(1)
            else:
                self.logger.warning(f"{self.error} error(s) occured during test run. Continuing with the remaining {self.test_runs - i - 1} runs!")

            # Clean up after sleeping so that:
            # If you ctrl-c while sleeping you don't get weird errors because you have already closed the connections
            self.cleanup_container()

            if self.test_runs - i - 1 > 0:
                self.logger.info("Sleeping...")
                sleep(60*self.test_sleep)
                
            self.__reset()

    def start_kubernetes_test(self) -> None:
        """
        Starts a kubernetes test.
        The test consists of multiple runs!
        """

        self.logger.info(f"Total approximate test runtime: {self.test_runs*(self.test_sleep + self.test_packets/60000)} minutes")

        for i in range(0, self.test_runs):
            self.logger.info(f"Test run number: {i+1}")
            # Set the test and stream id
            self.test_id = self.test_id.split("_")[0] + "_" + str(i+1)
            self.stream_id = self.stream_id.split("_")[0] + "_" + str(i+1)

            self.start_kubernetes_listener_talker()

            # We have to wait until the Talker as send all his packets before cleaning up and starting
            # a new test run!
            try:
                self.logger.info("Waiting for talker to finish sending his packets!")
                while True:
                    output = self.exec(self.listener, f"ls -tla {self.cwd}/logs/logfile* | awk '{{ print $9 }}'")
                    # Check if we have exactly one new log file!
                    if len(output) == 1:

                        # Check if the log file indicates that the talker finished sending his packets
                        # We need to open the file at the listener!
                        logfile_output = self.exec(self.listener, f"cat {output[-1].strip()} | grep Latency && echo Finished || echo Not Finished")

                        if logfile_output[-1].strip() == "Finished":
                            logfile = output[-1].strip().split("/")[-1]
                            output = self.exec(self.listener, f"cd {self.cwd}/logs && mv {logfile} FINISHED_{logfile}")
                            break

                    elif len(output) > 1:
                        self.logger.warning("Log directory contains more logiles than current runs!")

                    elif len(output) < 1:
                        self.logger.warning("Log directory contains less logiles than current runs!")

                    sleep(5)
            except TypeError as e:
                # If there were no log files becaue of some other error
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1
            except Exception as e:
                self.logger.error(f"{e}\n{traceback.format_exc()}")
                self.error += 1

            if self.abort_on_error == 'y' and self.error > 0:
                self.logger.warning(f"{self.error} error(s) occured during test run. Aborting the remaining {self.test_runs - i - 1} runs!")
                self.cleanup()
                os._exit(1)
            else:
                self.logger.warning(f"{self.error} error(s) occured during test run. Continuing with the remaining {self.test_runs - i - 1} runs!")

            # Clean up after sleeping so that:
            # If you ctrl-c while sleeping you don't get weird errors because you have already closed the connections
            self.cleanup_kubernetes()

            if self.test_runs - i - 1 > 0:
                self.logger.info("Sleeping...")
                sleep(60*self.test_sleep)
                
            self.__reset()

    def start_taps(self) -> None:
        """
        Configure the network taps and start captureing them.
        """
        # Create pcaps directory for today's test.
        self.logger.info("Creating directories to save test output!")
        self.cwd = f"{self.tap_root_directory}/{self.measurement_folder}"

        # Change profishark timestamping
        self.logger.info("Changing profishark timestamping mode")
        output = self.exec(self.tap_node, f"{self.profishark_cmd} list")
        self.taps = output[1:]
        self.tap_interfaces = list(map(lambda x: f"enx{x.split(' ')[-1].replace(':','').rstrip()}", self.taps))
        self.taps = list(map(lambda x: f"tap_{x.split(' ')[-1].replace(':','_').rstrip()}", self.taps))
        numberoftaps = len(self.taps)
        self.logger.debug(f"Found the following {numberoftaps} Taps: {self.taps}")
        if len(self.taps) == 0:
            self.logger.error(f"No taps found, but tap mode is {self.tap_mode}")
            self.error += 1
        for tap_id, tap_name in reversed(list(enumerate(enumerate(self.taps)))): # Reversed to ensure all Taps are reset
            output = self.exec(self.tap_node, f"{self.profishark_cmd} reset --device={tap_id}")
        sleep(10)
        for i in range(5):
            sleep(10)
            output = self.exec(self.tap_node, f"{self.profishark_cmd} list")
            self.taps = output[1:]
            self.taps = list(map(lambda x: f"tap_{x.split(' ')[-1].replace(':','_').rstrip()}", self.taps))
            numberoftaps_afterReboot = len(self.taps)
            if numberoftaps == numberoftaps_afterReboot:
                self.tap_interfaces = list(map(lambda x: f"enx{x.split(' ')[-1].replace(':','').rstrip()}", self.taps))
                self.logger.debug(f"All taps rebooted")
                break
            self.logger.info(f"Not all Taps rebooted yet, wait for 10 seconds and try again. ({4-i} tries left)")
        else:
            self.logger.error(f"Only {numberoftaps_afterReboot} of {numberoftaps} Taps rebooted.")
            self.error += 1
        for tap_id, tap_name in enumerate(self.taps):
            output = self.exec(self.tap_node, f"mkdir -p {self.cwd}/{tap_name}")
            output = self.exec(self.tap_node, f"{self.profishark_cmd} features set --timestamps=on --device={tap_id}")
            output = self.exec(self.tap_node, f"{self.profishark_cmd} features save --device={tap_id}")
            if self.tap_sync == "gps":
                if tap_name == self.tap_sync_master:
                    output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=gps --waitforsync=off --forcepps=on --ppsoutput=on --portAts=capture --portBts=capture --device={tap_id}")
                else:
                    output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=gps --waitforsync=off --portAts=capture --portBts=capture --device={tap_id}")    
            elif self.tap_sync == "pps":
                if tap_name == self.tap_sync_master:
                    output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=rtc --waitforsync=off --forcepps=on --ppsoutput=on --portAts=capture --portBts=capture --device={tap_id}")
                    # output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=rtc --waitforsync=off --forcepps=on --ppsoutput=on --portAts=egress --portBts=egress --device={tap_id}")
                else:
                    output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=rtc --waitforsync=off --forcepps=off --ppsoutput=off --portAts=capture --portBts=capture --device={tap_id}")
                    # output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=rtc --waitforsync=off --forcepps=off --ppsoutput=off --portAts=ingress --portBts=ingress --device={tap_id}")
            else:
                output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config --tssource=rtc --waitforsync=off --forcepps=off --ppsoutput=off --portAts=capture --portBts=capture --device={tap_id}")
            output = self.exec(self.tap_node, f"{self.profishark_cmd} timing save --device={tap_id}")    
            output = self.exec(self.tap_node, f"{self.profishark_cmd} timing setgps --device={tap_id}")
        
        # output = self.exec(self.tap_node, f"{self.profishark_cmd} timing config -d 0 --forcepps=on --ppsoutput=on")
        # output = self.exec(self.tap_node, f"{self.profishark_cmd} timing save")

        # Start PCAP recording
        if self.tap_mode == "direct":
            self.logger.info("Start profishark pcap recording (directcapture)")
            for tap_id, tap_name in enumerate(self.taps):
                output = self.exec(self.tap_node, f"{self.profishark_cmd} directcapture start --device={tap_id} --dir={self.cwd}/{tap_name} --fileduration=0 --fullframes")
        elif self.tap_mode == "live":
            self.logger.info("Start profishark pcap recording (tshark)")
            tap_threads = []
            for tap_id, tap_name in enumerate(self.taps):
                self.logger.debug(f"Run cmd 'echo KILLME_TAP && cd {self.cwd}/{tap_name} && sudo tshark -i {self.tap_interfaces[tap_id]} -C profishark -f {self.tap_filters} -w live_capture_{time()}.pcapng'")
                tap_threads.append(threading.Thread(target=self.exec, name="Tap-Thread", args=(self.tap_node, f"echo KILLME_TAP && cd {self.cwd}/{tap_name} && sudo chown -R root . && sudo tshark -i {self.tap_interfaces[tap_id]} -C profishark -f {self.tap_filters} -w live_capture_{time()}.pcapng")))
                tap_threads[tap_id].daemon = True
                tap_threads[tap_id].start()
# others
    def cleanup_taps(self) -> None:
        """
        Stop Tap capture.
        """
        try:
            # Make sure the tsn_test_app process is killed in case of a CTRL-C or infinite mode!
            # If the process is left running the next run will result in a Segmenation fault!
            self.logger.info("Stop tap recording!")
            for tap_id, tap_name in enumerate(self.taps):
                if self.tap_mode == "direct":
                    output = self.exec(self.tap_node, f"{self.profishark_cmd} directcapture stop --device={tap_id}")
                elif self.tap_mode == "live":
                    # Make sure the tsn_test_app process is killed in case of a CTRL-C or infinite mode!
                    # If the process is left running the next run will result in a Segmenation fault!
                    self.exec(self.tap_node, f"cd {self.tap_root_directory}/{self.measurement_folder} && sudo chown -R {self.tap_node_username}:{self.tap_node_username} .")
                    self.logger.info("Killing tap processes on tap node!")
                    output = self.exec(self.tap_node, f"pgrep -f KILLME_TAP")
                    for parent_pid in output:
                        parent_pid = parent_pid.rstrip()
                        output = self.exec(self.tap_node, f"sudo pkill -P {parent_pid}")
                    else:
                        self.logger.error(f"Tap process ({parent_pid}) could not be killed!")
        except Exception as e:
            self.logger.error(f"{e}\n{traceback.format_exc()}")
            self.error += 1

    def collect_results(self) -> None:
        """
        Copy all results from listener, talker and tap nodes.
        """
        # Copy results from listener
        src = f"{self.listener_root_directory}/{self.measurement_folder}"
        dst = f"{self.control_root_directory}/{self.measurement_folder}/listener"
        self.copy_to_control(self.listener, src, dst)
        # Copy results from talker
        src = f"{self.talker_root_directory}/{self.measurement_folder}"
        dst = f"{self.control_root_directory}/{self.measurement_folder}/talker"
        self.copy_to_control(self.talker, src, dst)
        # Copy results from taps node
        if self.tap:
            src = f"{self.tap_root_directory}/{self.measurement_folder}"
            dst = f"{self.control_root_directory}/{self.measurement_folder}/taps"
            self.copy_to_control(self.tap_node, src, dst)

    def start_test(self) -> None:
        """
        Depending on the test mode configured in the config file, it starts the appropriate test function.
        """
        self.prepare_test() # Configure performance mode and start synchronisation

        if self.test_mode == "native-l2" or self.test_mode == "native-l3":
            self.start_native_test()
        elif self.test_mode == "container":
            self.start_container_test()
        elif self.test_mode == "kubernetes-qos" or self.test_mode == "kubernetes-be":
            self.start_kubernetes_test()
        else:
            self.logger.warning("Invalid test mode: {self.test_mode}! Choices: native-l2, native-l3, container, kubernetes-qos, kubernetes-be")
            os._exit(1)
        
        if hasattr(self,"taps"):
            preprocess_results(self.control_root_directory, self.measurement_folder, self.logger, self.taps)
        else:
            preprocess_results(self.control_root_directory, self.measurement_folder, self.logger)
        self.copy_log()

    def cleanup(self) -> None:
        """
        Depending on the test mode configured in the config file, it starts the appropriate cleanup function.
        This function should only be called when:
            1. ctrl-c
            2. abort on error is yes and some error occured.
        Between test runs, the respective clean up function for the test mode should be called directly.
        """

        # Call cleanup function depending on the test mode
        self.collect_results()
        if self.test_mode == "native-l2" or self.test_mode == "native-l3":
            self.cleanup_native()
        elif self.test_mode == "container":
            self.cleanup_container()
        elif self.test_mode == "kubernetes-qos" or self.test_mode == "kubernetes-be":
            self.cleanup_kubernetes()
        self.copy_log()