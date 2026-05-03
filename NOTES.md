# HLKRadarTool reverse-engineering notes

Source APK/XAPK: `/home/shyndman/Downloads/HLKRadarTool_1.6.91_APKPure`

App package: `com.hlk.hlkradartool`

Version: `1.6.91` / `101291`

Purpose of this file: enumerate app functionality before implementing the `pydar` CLI. No Python implementation exists yet; this is the TDD inventory.

## Source files inspected

Primary decompiled app files:

- `activity/BLEListActivity.java`
- `activity/DemoApplication.java`
- `data/BluetoothLeClass.java`
- `data/SendDataHelper.java`
- `data/ClientManager.java`
- `util/BaseVolume.java`
- `data/CreateControlData.java`
- `data/DataAnalysisHelper.java`
- `data/DeviceState.java`
- control/parameter screens for LD2402, LD2410/2410AA, LD2411/2411S, LD2412, LD2416, LD2417, LD2450/2450A/2451, LD2460, LD6002/HMD02, SW01S, AS201
- `http/HttpVolume.java`
- `tool/OtaPresenter.java`

Some methods are incomplete in the Java decompilation; see “Known gaps”.

## High-level app functionality

### Device discovery and selection

- Scans nearby BLE devices.
- Filters by advertised device name.
- Stores discovered device name, MAC address, RSSI, firmware version, and advertising payload-derived metadata.
- Allows edited/friendly device names persisted in shared preferences.
- Supports QR/device sharing/import path for device names.
- Routes selected devices to model-specific control screens.
- Checks permissions for Bluetooth, location, storage, camera, notifications, and background location.
- Prompts for Bluetooth/location enablement when required.

Name patterns observed in `BLEListActivity`:

- `HLK-LD*`
- `HLK-LD2410*`
- `HLK-LD2411`
- `HLK-LD2411-S`
- `LD2410AA`
- `LD2412`
- `HLK-LD2416`
- `LD2417`
- `HLK-LD2450`
- `HLK-LD2450A`
- `LD2451` / `HLK-LD2451`
- `LD2460`
- `HLK-6002B`
- `LD6004`
- `HE2012`
- `WST-*`
- `HMD02`
- `AS201`
- `SW01S`
- `SW01F`
- `2410D-B`
- `Radar-AIP`
- `LD2401F` appears in parser/control code, but one scan filter explicitly excludes it.

### BLE transport

Standard BLE functionality to reproduce in CLI:

- Scan by advertised name.
- Connect by MAC/address.
- Discover GATT services and characteristics.
- Subscribe to notification characteristic.
- Write hex-framed commands to write characteristic.
- Request MTU before high-volume interactions.
- Maintain multiple connected devices keyed by MAC.
- Reconnect once after unexpected disconnect.
- Retry writes that expect a response.

Observed GATT UUID sets:

| Device family | Service UUID | Notify/read UUID | Write UUID |
|---|---|---|---|
| Standard HLK / 3432 style | `0000fff0-0000-1000-8000-00805f9b34fb` | `0000fff1-0000-1000-8000-00805f9b34fb` | `0000fff2-0000-1000-8000-00805f9b34fb` |
| LD2450 | `0000ae00-0000-1000-8000-00805f9b34fb` | `0000ae02-0000-1000-8000-00805f9b34fb` | `0000ae01-0000-1000-8000-00805f9b34fb` |
| LD2451 | `0000ae30-0000-1000-8000-00805f9b34fb` | `0000ae03-0000-1000-8000-00805f9b34fb` | `0000ae05-0000-1000-8000-00805f9b34fb` |
| HMD02/WST | `00010203-0405-0607-0809-0a0b0c0d1910` | `00010203-0405-0607-0809-0a0b0c0d2b10` | `00010203-0405-0607-0809-0a0b0c0d2b11` |

Transport details:

- Commands are mostly represented as uppercase hex strings.
- The app converts hex strings to bytes before BLE write.
- Normal write path uses no-response writes in `BluetoothLeClass`.
- `SendDataHelper` retries a command up to 3 attempts with a 5000 ms interval when timeout tracking is enabled.
- MTU request paths use 247/512-style sizes depending on screen and operation.

## Protocol primitives

### Main HLK frame shape

Configuration/response frame:

```text
FDFCFBFA <length: uint16 little-endian> <command: uint16 little-endian> <payload...> 04030201
```

Observed examples:

- `FDFCFBFA0200A00004030201` — firmware/version query in several families.
- `FDFCFBFA0200A20004030201` — factory/default reset.
- `FDFCFBFA0200A30004030201` — restart/reboot.
- `FDFCFBFA0400FF00010004030201` — enable config/engineering mode variant.
- `FDFCFBFA0200FE0004030201` — disable/end config/engineering mode variant.

Active reporting frame:

```text
F4F3F2F1 <length: uint16 little-endian> <payload...> F8F7F6F5
```

Other observed packet shapes:

- LD2411S/LD2417 short active reports use `AAAA ... 5555` in some paths.
- LD2450A uses `AA ... 55` with BCC checksum.
- AS201/Tuoluoyi uses `FAFB ... FCFD` command/report framing.
- LD6002/HMD02 uses `01...` frames with XOR validation.
- LD2402 normal reports include ASCII-derived headers like `4F46460D` and `64697374` in addition to HLK frames.

### Common protocol operations

These recur across model families:

- Read firmware/version.
- Read serial number.
- Read MAC address.
- Enter/exit configuration mode.
- Enter/exit engineering/project mode.
- Enable/disable reporting.
- Read current parameters.
- Write current parameters.
- Factory restore/default reset.
- Restart/reboot module.
- Enable/disable OTA mode.
- Read/set baud rate.
- Read/set detection gate resolution.
- Read/set max/min detection range.
- Read/set moving/static sensitivity by gate.
- Read/set moving/static energy thresholds.
- Read/set keep time / unattended duration.
- Read/set trigger delay.
- Read/set photosensitive/light threshold and linkage mode.
- Read/set target tracking mode: single vs multiple target.
- Read/set area filtering/monitoring/interference zones.
- Read/clear/enable/disable logs where supported.

### Utility behavior

Reusable helpers found in app code:

- `reversalHex` / endian byte swapping.
- Hex string to bytes and bytes to hex string.
- BCC checksum for LD2450A-style frames.
- XOR checksum for LD6002-style frames.
- Coordinate/speed/distance conversions from hex fields.
- Firmware/version comparison helpers.

## Device-state fields the CLI should model

`DeviceState.java` stores these concepts across models:

- MAC address and firmware metadata.
- Target state: no body, moving target, static target, both.
- Moving target distance and energy.
- Static target distance and energy.
- Moving/static distance gates.
- Moving/static gate sensitivity lists.
- Moving/static gate energy/power lists.
- Keep time.
- Trigger delay.
- Detection range and max distance.
- Gate resolution / distance-door DPI.
- Engineering/project mode enabled flags.
- Firmware version/type.
- Serial number.
- Baud/band number.
- Photosensitive state/value/threshold/list.
- LD2411S min/max motion/tiny-motion ranges.
- LD2416 install mode, sport modulus, band, delay, max distance.
- LD2402 sensor parameters, normal/engineering output mode, templates/log state.
- LD2450/LD2451 target coordinate list, target count, multi-target mode, filtration mode, monitoring/interference areas.
- LD2450A wave distance, wave speed, angular range, baud, firmware version.
- LD2460 installation, body location, z-axis range.
- LD6002 monitoring/interference area lists, sleep time, trigger speed.
- 2410AA threshold/energy/distance arrays and data mode.

## Family-by-family functionality

### Generic HLK-LD2410 / LD2401 / LD2401C-style control

Source: `ControlBLEActivity.java`, `SetParameterActivity.java`, `SetParameter2Activity.java`, `BaseVolume.java`, `DataAnalysisHelper.java`.

Functionality:

- Live human presence state.
- Moving/static target detection.
- Moving/static target distance and energy.
- Gate-specific moving/static sensitivity charts.
- Engineering/project mode for detailed energy reporting.
- Read parameters.
- Write parameters.
- Set moving/static gate sensitivity.
- Set moving/static detection range.
- Set keep time.
- Set trigger delay on supported variants.
- Set photosensitive linkage and threshold on supported variants.
- Set baud rate.
- Factory reset.
- Restart.
- Firmware/version list and OTA handoff.
- Save logs from live data.
- Background/ground-noise detection flow.
- Save/apply parameter templates.

### LD2410AA

Source: `Control2410AAActivity.java`, `SetParameter2410AAActivity.java`, `BaseVolume.java`, `DataAnalysisHelper.java`.

Functionality observed through routing/constants/parsers:

- Version read.
- Parameter read.
- Baud read/set.
- Restart.
- Factory reset.
- Engineering mode open/close.
- Moving/static/cumulative threshold read flows.
- Distance/energy display arrays.
- Data mode handling in `DeviceState`.

### LD2410D-B / SW01F / LD2401F / LD2402 family

Source: `LD2402/Control2402Activity.java`, `LD2402/SetParameter2402Activity.java`, `LD2402/Template2402Activity.java`, `BaseVolume.java`, `DemoApplication.parseByData2402`.

Functionality:

- Live presence state.
- Target distance reporting.
- Normal data output mode.
- Engineering data output mode.
- Moving/static gate energy curves.
- Max distance setting, commonly 1-10 m.
- Target delay time setting, commonly 1-300 s.
- Baud setting/read.
- Firmware version read.
- Serial number read.
- Sensor parameter read/write.
- 16-gate moving/static threshold settings.
- Auto-threshold generation.
- Auto-generate-door progress query.
- Threshold-time setting.
- Offline save.
- Log recording for body/fan triggers.
- Template save/load/apply for gate configurations.
- Fan/warm-breeze/sensitivity functions for `2410D-B` constants.

### SW01S

Source: `SW01S/SW01SActivity.java`, `LD2402Presenter`, `BaseVolume.java`.

Functionality:

- LD2402-derived live presence/distance handling.
- Photosensitive sensor reporting.
- Photosensitive threshold setting, 0-255.
- Photosensitive linkage modes: close/off, low, high.
- Sensitivity profiles: low, medium, high.
- Profiles apply hardcoded 16-gate moving/static threshold lists.
- Version/config read flows.

### LD2411

Source: `LD2411Activity.java`, `CreateControlData.setThreshold`, `BaseVolume.java`.

Functionality:

- Read initiative threshold values.
- Set lower/upper threshold values.
- Display near/far human movement log messages.
- Firmware/version list handoff.
- Uses command `C500/C501` style threshold read and `C400/C401` style threshold set/result.

### LD2411-S

Source: `Control2411sActivity.java`, `SetParameter2411sActivity.java`, `CreateControlData.java`, `BaseVolume.java`.

Functionality:

- Presence and distance monitoring.
- Moving/static target state display.
- Detection range charting.
- Read all parameters.
- Set min/max motion range.
- Set min/max tiny-motion/static range.
- Set keep time.
- Set detection scope/time packet via `CreateControlData.setScopeTime2411s`.
- Set moving/static gate and sensitivity data.
- Restart.
- Factory reset.
- Firmware/version handoff.

### LD2412

Source: `Control2412Activity.java`, `SetParameter2412Activity.java`, `CreateControlData.java`, `BaseVolume.java`.

Functionality:

- Human presence detection.
- Normal active reporting.
- Engineering/project mode reporting.
- Moving/static gate SPL charts.
- Moving/static target capacity telemetry.
- Read base data.
- Set base data: min range, max range, keep time, output config.
- Set detection distance resolution: 0.2 m, 0.5 m, 0.75 m.
- Read/set moving sensitivity by gate.
- Read/set static sensitivity by gate.
- Read/set photosensitive state/threshold.
- Photosensitive linkage options above/below threshold.
- Ground-noise detection flow.
- Trigger delay support.
- Restart.
- Factory reset.
- Template save/apply.

### LD2416

Source: `ld2416/Control2416Activity.java`, `ld2416/SetParameter2416Activity.java`, `presenter/ld2416/LD2416CommandManager.java`, `BaseVolume.java`.

Functionality:

- Live target/presence display.
- Moving/static energy curves.
- Firmware version query.
- Serial number query.
- Query band/baud.
- Set band/baud.
- Query sensor parameters.
- Set sensor parameters with command `A500`.
- Installation mode: ceiling vs wall.
- Sport modulus/sensitivity values such as 100, 80, 70, 60.
- Max distance, roughly 0.7 m to 10.5 m.
- Target delay time, 0 to 65535 s.
- Restart.
- Factory reset.

### LD2417

Source: `Control2417Activity.java`, `BaseVolume.java`.

Functionality:

- Multi-target style display for angle/distance information.
- Detection angle/range filtering.
- Coefficient/configuration settings.
- Parameter read command via `CANSHUDUQU` / `7100` path.
- Enable/disable configuration/reporting flow.
- Restart.
- Baud-rate setting.
- Active report handling for `AAAA...5555` and HLK frames.

### LD2450

Source: `Control2450Activity.java`, `SetParameter2450Activity.java`, `BaseVolume.java`, `DeviceState.java`.

Functionality:

- Multi-target tracking.
- Target X/Y coordinate reporting.
- Target count.
- Target distance/angle/speed derivation.
- Single-target vs multiple-target tracking mode.
- Monitoring area definitions.
- Interference area definitions.
- Coordinate-based filtration modes:
  - no filtration
  - only-zone filtration
  - except-zone filtration
- Get/set MAC address support in constants.
- Get/set Bluetooth open/close support in constants.
- Firmware version read.
- Baud-rate setting/read.
- Factory reset.
- Restart.
- Firmware/version handoff.

### LD2450A

Source: `Control2450AActivity.java`, `BaseVolume.java`, `DeviceState.java`.

Functionality:

- Uses `AA...55` frames with BCC checksum.
- Live distance value.
- Waving distance threshold.
- Waving speed threshold.
- Angular range setting.
- Detection sensitivity.
- Detection range.
- Baud selection.
- Version read.
- Restart/config commands.

### LD2451

Source: `Control2451Activity.java`, `SetParameter2451Activity.java`, `BLEListActivity.java`, `DeviceState.java`.

Functionality:

- Multi-target coordinate tracking.
- Firmware read paths.
- Sensitivity/read parameter paths.
- Enable/disable value-setting mode through `FDFCFBFA0200FE00...` / `FDFCFBFA0400FF00...` style commands.
- Alert/alarm broadcast handling for `F4F3F2F1` and `FFFFFFFF` branches.

### LD2460

Source: `LD2460Activity.java`, `BaseVolume.java`, `DataAnalysisHelper.java`.

Functionality:

- Body/location tracking.
- Mounting mode: top-mounted/ceiling vs side-mounted.
- Detection sensitivity.
- Detection range.
- Distance/angle filtering.
- Baud-rate setting.
- Z-axis range fields in device state.
- OTA/XMODEM upgrade path.
- Upgrade commands differ for ceiling vs side mount.

### LD6002 / HLK-6002B / LD6004 / HE2012

Source: `LD6002Activity.java`, `presenter/LD6002Presenter.java`, `BaseVolume.java`, `DataAnalysisHelper.java`.

Functionality:

- LD6002-style command families `0201`, `0202`, `0203`, `0204`, `0205`.
- Version query.
- Firmware upgrade command.
- Monitoring area definitions.
- Interference area definitions.
- Sleep time / delay time.
- Trigger speed.
- Sensitivity levels.
- Area query and area setting.
- Target coordinate parsing through LD6002 parser path.
- XOR validation in parser.

### HMD02 / WST

Source: `HMD02Activity.java`, `BaseVolume.java`, `BLEListActivity.java`.

Functionality:

- Uses custom HMD02 UUID set.
- Open command: `01000000040201F91B000000E4`.
- Close command: `01000000040201F91C000000E5`.
- Mode command: `01000000040201F917000000E8`.
- Shares LD6002-style parser path.

### AS201 / Tuoluoyi inertial sensor

Source: `TuoluoyiActivity.java`, `TuoluoyiSetActivity.java`, `BLEListActivity.java`.

Functionality:

- Parses `FAFB...FCFD` reports.
- Displays acceleration X/Y/Z and vector magnitude.
- Displays angular velocity X/Y/Z and vector magnitude.
- Displays Euler angles X/Y/Z.
- Displays magnetic field X/Y/Z and vector magnitude.
- Displays magnetism calibration/interference status.
- Displays quaternion values and drives a 3D orientation view.
- Displays temperature.
- Displays pressure and altitude for 10-axis mode.
- Supports 6-axis / 9-axis / 10-axis algorithm modes.
- Supports installation orientation setting.
- Supports report frequency setting.
- Supports baud-rate setting.
- Supports data reporting enable/disable.
- Supports single-read/get-once flow.
- Supports acceleration calibration.
- Supports magnetic-field calibration start/finish.
- Supports axis-angle zeroing / angle reference.
- Supports restart and factory reset.
- Supports firmware version read.

## OTA and firmware functionality

Source: `OTAInfoActivity.java`, `NewOTAInfoActivity.java`, `OTAXMODEMUpgradeActivity.java`, `LD2460OTAXMODEMUpgradeActivity.java`, `OtaPresenter.java`, `tool/ota/*`, `util/ymodem/*`, `HttpVolume.java`.

Functionality:

- Firmware info retrieval from HLK servers.
- Firmware list retrieval by device name/model.
- Firmware-code lookup/upgrade path.
- Firmware download with local cache by size check.
- App version checking.
- Device OTA-mode enable/disable commands.
- BLE OTA transfer through app OTA manager paths.
- SPP/RFCOMM OTA transfer through `SppManager`.
- XMODEM/YMODEM upgrade support for some devices, notably LD2460.
- Jieli/JL SDK constants for SPP and A2DP UUIDs.
- Reconnect/MAC increment handling during OTA path.

Observed cloud endpoints:

- `http://xk.hlktech.com:9191/photoServer/apiv2/getFirmware?typeId=45` — app info.
- `http://xk.hlktech.com:9191/photoServer/apiv2/getFirmware?typeId=47` / `48` / `49` / `50` / `55` — firmware info by module/test mode.
- `https://h.hlktech.com/api/v1/http2/GetAppVersion`.
- `https://h.hlktech.com/api/v1/http2/GetFirmwareList`.
- `https://h.hlktech.com/api/v1/http2/GetFirmwareCode`.
- `https://kf.hlktech.com/api/v1/http2/sendquestion`.

Authenticated API calls use headers:

- `Nonce`
- `Signature`
- `TimeStamp`
- `Lng`

Secret strings observed in app code:

- `HlkTech20200429`
- `HlkTech20230823KF`

## App-only/support functionality

These are exposed by the Android app but are not core radar protocol features:

- App update prompt/open Play Store.
- Open HLK website/shop links.
- Help/manual info fetched from server.
- Feedback/question submission.
- Privacy/service policy screens.
- Push notification integrations.
- Crash/monitoring SDK integrations.
- QR code scanning for device info import/share.
- PDF/help display screens.
- Local SharedPreferences persistence for names, templates, and flags.
- SQLite/DAO support for logs/templates/device info.

## Known decompilation gaps

These affect confidence in exact packet-level parity:

- `DataAnalysisHelper.startDataAnalysis2402(...)` is not decompiled by JADX.
- `SetParameterActivity.onClick(...)` is not decompiled.
- `SetParameter2Activity.onClick(...)` is not decompiled.
- `SetParameter2412Activity.onClick(...)` is not decompiled.
- `Control2451Activity` receiver logic is partially not decompiled.
- `TuoluoyiSetActivity` receiver logic is not decompiled.
- `HttpVolume` firmware download thread is not decompiled.
- SPP send/receive thread loops have decompilation gaps.
- Some UI strings and resource arrays hold ranges/options not fully mapped here.

Workarounds:

- Recover missing bytecode with a different decompiler or smali inspection if that model is needed.
- Prefer live BLE captures for command/response behavior once hardware is nearby.
- Start with a single model family and treat app parity as a set of model-specific test suites.

## Suggested TDD surface for `pydar`

These are not implementation steps; they are testable capability groups derived from the inventory.

### Protocol unit tests

- Encode/decode little-endian HLK length fields.
- Build `FDFCFBFA...04030201` config frames.
- Parse `FDFCFBFA...04030201` response frames from chunked BLE notifications.
- Parse `F4F3F2F1...F8F7F6F5` report frames from chunked BLE notifications.
- Reject frames with bad footer/header/length.
- Convert hex strings to bytes and bytes to uppercase hex.
- Reverse endian hex strings.
- Compute BCC for LD2450A frames.
- Compute XOR for LD6002 frames.

### BLE integration contract tests

- Discover devices by supported advertised name patterns.
- Select UUID set by model family.
- Subscribe to notify characteristic.
- Write command bytes to write characteristic.
- Request MTU.
- Handle disconnect and one reconnect attempt.
- Route incoming notifications to the correct parser by model.

### Common command tests

- Version query.
- Serial-number query.
- MAC query where supported.
- Enter config mode.
- Exit config mode.
- Enter engineering/project mode.
- Exit engineering/project mode.
- Factory reset command.
- Restart command.
- Baud-rate command generation.
- OTA enable/disable command generation.

### Model parser/command suites

Create one suite per model family:

- LD2410/LD2401 generic.
- LD2402/LD2401F/SW01F/2410D-B.
- SW01S.
- LD2410AA.
- LD2411.
- LD2411-S.
- LD2412.
- LD2416.
- LD2417.
- LD2450.
- LD2450A.
- LD2451.
- LD2460.
- LD6002/LD6004/HE2012.
- HMD02/WST.
- AS201/Tuoluoyi.

Each suite should cover:

- Supported advertised names.
- UUID selection.
- Read-parameter command(s).
- Write-parameter command(s).
- Active report parser.
- Response parser.
- Device-state fields updated by parser.
- Error/bad-frame handling.

## Initial implementation priority notes

For fastest useful CLI:

1. Implement shared BLE transport and frame assembly.
2. Implement common HLK frame builders/parsers.
3. Pick the nearby hardware’s exact advertised model name.
4. Implement only that model family’s command/parser suite first.
5. Add other families by copying tests from this inventory, not by trying to generalize too early.
