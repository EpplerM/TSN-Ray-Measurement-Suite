#! /usr/bin/python3
"""
SPDX-FileCopyrightText: Copyright 2025 Siemens AG
SPDX-License-Identifier: Apache-2.0
"""
import argparse
import logging
import BaseLogger
import traceback

import signal
from types import FrameType
import os
from getpass import getpass
from PerformanceMeasurements import PerformanceMeasurements

def handler(signum: int, frame: FrameType) -> None:
    """
    Properly close the programm when ctrl-c.
    """
    logger.warning("Received ctrl-c! The program will exit soon. BE PATIENT!")
    test.cleanup()

    os._exit(1)

def return_parser() -> argparse.ArgumentParser:

    parser = argparse.ArgumentParser()
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], help="Log level (default: %(default)s).")
    parser.add_argument("--config", default=f"{os.getcwd()}/config.ini", type=str, help="File location of config file. The config file contains TSNApp parameters (default: %(default)s). If a folder is provided, run experiments for each configuration file.")
    parser.add_argument("--ipc-password", default=None, required=False, help="Password of IPCs. Not secure to pass plaintext...!")
    parser.add_argument("--monc-password", required=False, help="Password of MoNC. Not secure to pass plaintext...!")
    parser.add_argument("--monc-username", default="qos", required=False, help="Username of MoNC.")

    return parser

def start_test() -> None:
    """
    """
if __name__ == "__main__":
    parser = return_parser()
    args, unknown = parser.parse_known_args()

    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("paramiko").setLevel(logging.WARNING)
    logger = logging.getLogger('main')
    logger.setLevel(f"{args.log_level}")

    signal.signal(signal.SIGINT, handler)
    if args.monc_password:
        monc_password = args.monc_password
    else:
        # comment to enable delayed start of test
        monc_password = ""# getpass(prompt=f"Password for MoNC user {args.monc_username}: ")
    try:
        if os.path.isfile(args.config):
            test = PerformanceMeasurements(
                ipc_password = args.ipc_password,
                monc_password = monc_password,
                config_file = args.config)
            test.start_test()
        else:
            for config in os.listdir(args.config):
                print(config)
                if os.path.isfile(args.config + "/" + config) and config[-4:] == '.ini':
                    test = PerformanceMeasurements(
                        ipc_password = args.ipc_password,
                        monc_password = monc_password,
                        config_file = args.config + "/" + config)
                    test.start_test()          
            
    except Exception as e:
        logger.error(f"{e}\n{traceback.format_exc()}")

