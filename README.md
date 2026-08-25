# PerformanceMeasurements

Contains scripts to run automated performance tests, with the tsn-test-app.
Performance tests can be performed in native, container, and kubernetes mode.

# Code Documentation:
https://ct-industrial-networks.code.siemens.io/campusos/performancemeasurements/




```mermaid
graph TD;

    config.ini --> |input for| main.py
    main.py --> |calls| PerformanceMeasurements.start_test;
    PerformanceMeasurements.start_test <--> prepare_test;
    PerformanceMeasurements.start_test --> |mode| start_native_test:::red;
    PerformanceMeasurements.start_test --> |mode| start_container_test:::blue;
    PerformanceMeasurements.start_test --> |mode| start_kubernetes_test:::green;
    PerformanceMeasurements.start_test <--> preprocess_results;

classDef red fill:red
classDef blue fill:blue
classDef green fill:green  

```

```mermaid
graph TD;
start_native_test:::red --> |1.1| start_taps;
start_taps --> |1.2| start_native_test:::red;
start_native_test:::red --> |1.3| start_native_listener;
start_native_listener--> |2| test_base;
test_base -->  |3| start_native_listener;
test_base --> |If listener| authenticate_monc --> test_base; 
test_base --> |If listener| configure_stream_on_monc --> test_base;
start_native_listener --> |4| start_native_test;
start_native_test --> |5| start_native_talker;
start_native_talker --> |6| test_base;
test_base --> |7| start_native_talker;
start_native_talker <--> |7.1| log_START_Test;
start_native_talker --> |7.2 If interference| start_interference;
start_interference --> start_native_talker;
start_native_talker <--> |7.1| log_END_Test;
start_native_talker --> |7.2 If interference| stop_interference;
stop_interference --> start_native_talker;
start_native_talker --> |8| start_native_test;
start_native_test --> |9| cleanup_native;
cleanup_native <-->  |10.1 If taps| cleanup_taps; 
cleanup_native <-->  |10.2 If interference| cleanup_interference; 
cleanup_native <-->  |10.3| collect_results; 
cleanup_native -->  |10.4| cleanup_base; 
cleanup_base --> |11| start_native_test;
start_native_test --> |12| reset;
reset --> |0| start_native_test;

classDef red fill:red

```

```mermaid
graph TD;

start_container_test:::blue --> |1| start_container_listener;
start_container_listener--> |2| test_base;
test_base -->  |3| start_container_listener;
test_base --> |If listener| authenticate_monc --> test_base; 
test_base --> |If listener| configure_stream_on_monc --> test_base;
start_container_listener --> |4| start_container_test;
start_container_test --> |5| start_container_talker;
start_container_talker --> |6| test_base;
test_base --> |7| start_container_talker;
start_container_talker --> |8| start_container_test;
start_container_test --> |9| cleanup_container;
cleanup_container -->  |10| cleanup_base; 
cleanup_base --> |11| start_container_test;
start_container_test --> |12| reset;
reset --> |0| start_container_test;

classDef blue fill:blue
```

```mermaid
graph TD;
    start_kubernetes_test:::green --> |1| start_kubernetes_listener_talker --> |2| start_kubernetes_test --> |3| cleanup_kubernetes -->  |4| start_kubernetes_test --> |5| reset --> |0|start_kubernetes_test; 

classDef green fill:green  
```


# Usage of Scripts

To delete a measurement folder just run: `python3 app/delete_files.py --log-level DEBUG --config-folder configuration_files --measurement-folder test_2024-02-13`


# Copyright and License

Copyright 2025 Siemens AG

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.