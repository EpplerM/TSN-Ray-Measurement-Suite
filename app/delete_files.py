#! /usr/bin/python3
"""
Script to remove the automatically generated files created by an experiment, based on the experiment descriptions.
This will also delete the experiment results, without asking! Use this script carefully.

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
    parser.add_argument("--config-file", default=f"{os.getcwd()}/config.ini", type=str, help="File location of config file. The config file contains TSNApp parameters (default: %(default)s).")
    parser.add_argument("--config-folder", required=False, help="Provide folder with config files and run experiments for each configuration file.")
    parser.add_argument("--ipc-password", default=None, required=False, help="Password of IPCs. Not secure to pass plaintext...!")
    parser.add_argument("--monc-password", required=False, help="Password of MoNC. Not secure to pass plaintext...!")
    parser.add_argument("--monc-username", default="qos", required=False, help="Username of MoNC.")
    parser.add_argument("--measurement-folder", default=None, required=False, help="Measurement folder to remove.")

    return parser


if __name__ == "__main__":
    """
    Create information to delete a specific experiment on all nodes.
    """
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
        monc_password = getpass(prompt=f"Password for MoNC user {args.monc_username}: ")
    try:
        if args.config_folder:
            for config in os.listdir(args.config_folder):
                if os.path.isfile(args.config_folder + "/" + config):
                    test = PerformanceMeasurements(
                        ipc_password = args.ipc_password,
                        monc_password = monc_password,
                        config_file = args.config_folder + "/" + config)
                    test.delete_experiment(args.measurement_folder)
        else:             
            test = PerformanceMeasurements(
                    ipc_password = args.ipc_password,
                    monc_password = monc_password,
                    config_file = args.config_file)
            test.delete_experiment(args.measurement_folder)

    except Exception as e:
        logger.error(f"{e}\n{traceback.format_exc()}")

