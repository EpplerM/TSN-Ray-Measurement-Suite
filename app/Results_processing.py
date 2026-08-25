"""
This script will parse the experiment results and create a csv file with the direct measurements and calculated "virtual" timestamps of the packets.
SPDX-FileCopyrightText: Copyright 2025 Siemens AG
SPDX-License-Identifier: Apache-2.0
"""
import pandas as pd
import os, subprocess, sys, logging
from decimal import Decimal
from statistics import mean

def convert_pcap_to_csv(path_to_pcap: str, path_to_output: str) -> None:
    """
    Convert pcap file to csv file using tshark.
    :param path_to_pcap: Path to input file.
    :type path_to_pcap: str
    :param path_to_output: Path to output csv file.
    :type path_to_output: str
    :return: None
    """
    cmd = [
        b'tshark',
        b'-C', b'profishark',
        b'-r', str(path_to_pcap).encode(),
        b'-T', b'fields',
        b'-E', b'header=y',
        b'-E', b'separator=,',
        # b'-e', b'ip.src_host',
        # b'-e', b'eth.src',
        # b'-e', b'ip.dst_host',
        # b'-e', b'eth.dst',
        b'-e', b'frame.len',
        b'-e', b'frame.time_epoch',
        b'-e', b'data',
        b'vlan.etype==0xdada'
    ]
    print(cmd)
    with open(path_to_output, 'wb') as output_file:
        subprocess.run(cmd, stdout=output_file)
    
def strip_data(data:str):
    """
    Remove the Padding for the application data of the TSN Test App. Only the first few bytes represent the scheduled sending time and frame id.
    """
    return data[:34]

def strip_csv_data(path_to_csv: str):
    df_tap_tmp = pd.read_csv(path_to_csv, sep=',', header=0, thousands=".", decimal=";")
    df_tap_tmp['data'] = df_tap_tmp['data'].apply(strip_data)
    df_tap_tmp.to_csv(f"{path_to_csv}")

def data_to_framenumber(data:str) -> int:
    """
    Convert TSN Test App data to frame number
    :param data: Data of the TSN Test app as Hex string.
    :type data: str
    :return: Frame number
    :rtype: int
    """
    if data[8:16] == "ffffffff":
        return 0
    return int.from_bytes(bytes.fromhex(data[8:16]), 'little')

def data_to_sendtime(data:str) -> int:
    """
    Convert TSN Test App Data to Frame number
    :param data: Data of the TSN Test app as Hex string.
    :type data: str
    :return: Frame number
    :rtype: int
    """
    if data[16:32] == "ffffffffffffffff":
        return 0
    return int((int.from_bytes(bytes.fromhex(data[16:24]), 'little')*(10**9))) + int.from_bytes(bytes.fromhex(data[24:32]), 'little')
    
def tap_timestamp_to_epoch_ns( data: str) -> int:
    """
    Convert Tap timestamp to nanoseconds since epoch
    :param data: epoch time as string.
    :type data: str
    :return: nanoseconds since epoch
    :rtype: int
    """
    return int(data.replace(".", ""))

def preprocess_results(control_root_directory, measurement_folder, logger, taps=[], only_new=True) -> None:
    """
    Load experiment from test folder and preprocess the results. 
    """
    lengths = []
    # Create directory for today's test results.
    logger.info("Creating directory for dataframes at Control Node!")
    os.makedirs(f"{control_root_directory}/{measurement_folder}/dataframes", exist_ok=True)
    logger.info(f"Process Listener logs")
    df_app = []
    path = f"{control_root_directory}/{measurement_folder}/listener/logs"
    for id, file in enumerate(sorted(os.listdir(path))):
        if not os.path.isdir(path + "/" + file):
            if file[-4:] == ".csv":
                logger.debug(f"Current listener csv file processing: {path}/{file}")
                if only_new and os.path.isfile(f"{control_root_directory}/{measurement_folder}/dataframes/run_{id}.csv"):
                    df_app.append(list()) # Add empty list as it should be removed
                else:
                    try:
                        df_app.append(pd.read_csv(f'{path + "/" + file}', sep='[;\t]', header=0, skiprows = 2, skipfooter=4, thousands=",").rename(columns={'TimeOfFlight': 'App_diff'}))
                    except Exception as e:
                        df_app.append(list())
    logger.info(f"Process Tap logs")
    if len(taps)>0:
        tap_dfs = []
        for tap_id, tap_name in enumerate(taps):
            logger.info(f"Current tap logs to process: {tap_name}")
            df_tap = []
            path = f"{control_root_directory}/{measurement_folder}/taps/{tap_name}"
            for file in sorted(os.listdir(path)):
                if not os.path.isdir(path + "/" + file):
                    if file[-7:] == ".pcapng":
                        if f"{file}.csv" not in os.listdir(path):
                            logger.info(f"Current tap log file processing: {path}/{file}")
                            convert_pcap_to_csv(path + "/" + file, f'{path}/{file}.csv')
                            strip_csv_data(f'{path}/{file}.csv')
            for file in sorted(os.listdir(path)):
                if not os.path.isdir(path + "/" + file):
                    if file[-11:] == ".pcapng.csv":
                        df_tap_tmp = pd.read_csv(f'{path + "/" + file}', sep=',', header=0, converters={"frame.time_epoch": tap_timestamp_to_epoch_ns})
                        df_tap_tmp['PacketNr'] = df_tap_tmp['data'].apply(data_to_framenumber)
                        if len(df_tap_tmp['PacketNr']) > 1:
                            if tap_id == 0:
                                logger.info(f"Read app sending time from frame data")
                                df_tap_tmp['App_tx_time_full'] = df_tap_tmp['data'].apply(data_to_sendtime)
                                df_tap_tmp['App_tx_time'] = df_tap_tmp['App_tx_time_full'] - int(df_tap_tmp['App_tx_time_full'][1]/10**9)*10**9
                                df_tap_tmp = df_tap_tmp.drop(columns=['App_tx_time_full'])
                            df_tap_tmp['time'] = df_tap_tmp['frame.time_epoch'] - int(df_tap_tmp['frame.time_epoch'][1]/10**9)*10**9
                            df_tap_tmp = df_tap_tmp.drop(columns=['frame.time_epoch', 'data'])
                        df_tap.append(df_tap_tmp.rename(columns={'data': "PacketNr"}))
                        del df_tap_tmp
            tap_dfs.append(df_tap)
        lengths = [len(tap_dfs[tap_id]) for tap_id, tap_name in enumerate(taps)]
    lengths.append(len(df_app))
    logger.debug(f"Lengths: {lengths}")

    if max(lengths) == min(lengths): # Check if number of tap captues is same as App captures to ensure valid mapping
        logger.info(f"Combine dataframes")
        for id in range(lengths[0]):
            if only_new and os.path.isfile(f"{control_root_directory}/{measurement_folder}/dataframes/run_{id}.csv"):
                continue # File already exists!
            if len(df_app[id]) == 0:
                # App has no information
                logger.warning(f"DataFrame for Run ID {id} is empty. Continue processing with next Run.")
                continue
            df = df_app[id]
            if len(taps)>0:
                for tap_id, tap_name in enumerate(taps):
                    df = pd.merge_ordered(df, tap_dfs[tap_id][id], on="PacketNr", suffixes = (None, f"_{tap_name}"))
                df = df.rename(columns={'time': f"time_{taps[0]}"})
                logger.debug(f"Dataframe = {df}")
                # Calculations
                try:
                    df["App_rx_time"] = df["App_tx_time"] + df["App_diff"]
                    # df["time_talker"] = df["App_tx_time"] - int(df["App_tx_time"][0]/10**9)*10**9
                    # df["time_listener"] = df["time_talker"] + df["App_diff"]
                except:
                    logger.warning("Calculating Time at listener was not possible.")
                if "tap_68_27_19_80_64_60" in taps and "tap_68_27_19_80_ac_b6" in taps:
                    try:
                        logger.info(f"Compute Tap diff")
                        df["time_tap_1"] = df["time_tap_68_27_19_80_ac_b6"]
                        # Remove difference between Taps that is larger than one second. This is necessary due to the PPS synchronization of the Taps.
                        df["time_tap_2"] = df["time_tap_68_27_19_80_64_60"] - (df["time_tap_68_27_19_80_64_60"] - df["time_tap_68_27_19_80_ac_b6"]).round(-9)
                        df["Tap_diff"] = df["time_tap_2"] - df["time_tap_1"]
                        df["diff_tap_2_listener"] = df["App_rx_time"] - df["time_tap_2"]
                        df["time_dut"] = df["time_tap_1"] + df["diff_tap_2_listener"]
                        df["diff_tap_2_listener_interpol"] = df["diff_tap_2_listener"].interpolate(limit_area="inside")
                        df["time_dut_interpol"] = df["time_tap_1"] + df["diff_tap_2_listener_interpol"]
                        df["diff_tx_time"] = df["time_dut"] - df["App_tx_time"]
                        df["diff_tap_app"] =  df["App_diff"] - df["Tap_diff"]
                        df["time_dut_mod"] = df["time_dut"] % 100_000
                        df["time_dut_interpol_mod"] = df["time_dut_interpol"] % 100_000
                        df["App_rx_time_mod"] = df["App_rx_time"] % 100_000
                    except:
                        logger.warning("Calculating Tap diff not possible.")

            df.to_csv(f"{control_root_directory}/{measurement_folder}/dataframes/run_{id}.csv")
            if False and len(taps)>1:
                df2 = pd.DataFrame(df[1:]).apply(pd.to_numeric).describe()
                df2.to_csv(f"{control_root_directory}/{measurement_folder}/dataframes/statistics_run_{id}.csv")
                if not os.path.isfile(f"{control_root_directory}/{measurement_folder}/dataframes/clock_factors.csv"):
                    csv_str = f"run ID, Tx_clock_factor, Tx_sw_clock_factor, Rx_clock_factor\n"
                    with open(f"{control_root_directory}/{measurement_folder}/dataframes/clock_factors.csv", "w") as csv:
                        csv.write(csv_str)
                csv_str = f"run_{id},{Tx_clock_factor}, {Tx_sw_clock_factor},{Rx_clock_factor}\n"
                with open(f"{control_root_directory}/{measurement_folder}/dataframes/clock_factors.csv", "a") as csv:
                    csv.write(csv_str)

if __name__ == "__main__":
    if len(sys.argv) == 4:
        preprocess_results(sys.argv[1], sys.argv[2], logging.Logger("Result_Processing"), sys.argv[3])
    if len(sys.argv) == 3:
        preprocess_results(sys.argv[1], sys.argv[2], logging.Logger("Result_Processing"), ["tap_68_27_19_80_64_60", "tap_68_27_19_80_ac_b6"])
    if len(sys.argv) == 2:
        for dir in os.listdir(sys.argv[1]):
            if os.path.isdir(sys.argv[1] + "/" + dir):
                preprocess_results(sys.argv[1], dir, logging.Logger("Result_Processing"), ["tap_68_27_19_80_64_60", "tap_68_27_19_80_ac_b6"], False)