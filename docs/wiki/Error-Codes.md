Every message of the program carries a code `[RESOURCE-XXX]`. Find its prefix in the table below, then the code in its section. When you open an issue, copy the code: it is the fastest way to find the problem.

---

## Error Codes - Open Lab Automation

*Source in the repository: [`ERROR_CODES.md`](https://github.com/mede-erik/Open-Lab-Automation/blob/main/ERROR_CODES.md).*

### Resource prefixes

The first part of a code says which part of the software raised it. Click a prefix to go to its section.

| Prefix | Resource | Codes | Range |
|---|---|---|---|
| [`AST`](#ast---cables-devices-and-duts-registry-errors-ast-xxx) | Cables, Devices and DUTs Registry Errors | 4 | AST-001 … AST-004 |
| [`CALL`](#call---instrument-call-errors-call-xxx) | Instrument Call Errors | 7 | CALL-000 … CALL-006 |
| [`CFG`](#cfg---application-configuration-errors-cfg-xxx) | Application Configuration Errors | 7 | CFG-001 … CFG-007 |
| [`DATA`](#data---data-acquisition-errors-data-xxx) | Data Acquisition Errors | 8 | DATA-001 … DATA-008 |
| [`DL`](#dl---datalogger-configuration-errors-dl-xxx) | Datalogger Configuration Errors | 8 | DL-001 … DL-008 |
| [`FILE`](#file---file-system-errors-file-xxx) | File System Errors | 6 | FILE-001 … FILE-006 |
| [`GPIB`](#gpib---gpib-adapter-errors-gpib-xxx) | GPIB Adapter Errors | 9 | GPIB-001 … GPIB-009 |
| [`INST`](#inst---instrument-configuration-errors-inst-xxx) | Instrument Configuration Errors | 11 | INST-001 … INST-011 |
| [`LIB`](#lib---instrument-library-errors-lib-xxx) | Instrument Library Errors | 8 | LIB-001 … LIB-008 |
| [`MEAS`](#meas---measurement-errors-meas-xxx) | Measurement Errors | 11 | MEAS-001 … MEAS-011 |
| [`NET`](#net---network-errors-net-xxx) | Network Errors | 3 | NET-001 … NET-003 |
| [`PROJ`](#proj---project-errors-proj-xxx) | Project Errors | 10 | PROJ-001 … PROJ-010 |
| [`SCPI`](#scpi---scpi-command-errors-scpi-xxx) | SCPI Command Errors | 7 | SCPI-001 … SCPI-007 |
| [`SYS`](#sys---system-errors-sys-xxx) | System Errors | 7 | SYS-001 … SYS-007 |
| [`TOOL`](#tool---tool-errors-tool-xxx) | Tool Errors | 8 | TOOL-001 … TOOL-008 |
| [`TRN`](#trn---instrument-transport-errors-trn-xxx) | Instrument Transport Errors | 6 | TRN-001 … TRN-006 |
| [`UI`](#ui---user-interface-errors-ui-xxx) | User Interface Errors | 3 | UI-001 … UI-003 |
| [`VALID`](#valid---data-validation-errors-valid-xxx) | Data Validation Errors | 6 | VALID-001 … VALID-006 |
| [`VISA`](#visa---instrument-communication-errors-visa-xxx) | Instrument Communication Errors | 5 | VISA-001 … VISA-005 |

---

### Error Code Format

All error codes follow the standardized format:

```
[RESOURCE-XXX]
```

Where:
- **RESOURCE**: 3-4 letter abbreviation identifying the resource/component (e.g., VISA, FILE, NET, VALID)
- **XXX**: Three-digit progressive number uniquely identifying the error within that resource

### Format in Logs

In log files, codes appear without square brackets:

```
[Timestamp] LEVEL-CODE-Message
[11:20:08] ERROR-VISA-002-Cannot open device at TCPIP0::192.168.1.104::INSTR
```

---

### VISA - Instrument Communication Errors (VISA-XXX)

Errors related to VISA (Virtual Instrument Software Architecture) communication with measurement instruments.

#### VISA-001: VISA Connection Failed
**Description**: Unable to establish VISA connection with instrument  
**Common Cause**: 
- Instrument powered off
- Network cable disconnected
- Incorrect IP address
- Firewall blocking the port

**Solution**:
1. Verify that the instrument is powered on
2. Check network connection
3. Verify VISA address in settings
4. Check firewall settings

**Log Example**:
```
[10:30:45] ERROR-VISA-001-Connection failed to TCPIP0::192.168.1.100::INSTR
```

---

#### VISA-002: VISA Resource Not Found
**Description**: VISA resource not found or unavailable  
**Common Cause**:
- Instrument not present on network
- Invalid VISA address
- VISA drivers not installed

**Solution**:
1. Verify that the instrument is reachable (ping the IP)
2. Check VISA address syntax
3. Install/update NI-VISA or PyVISA-py drivers
4. Use VISA Resource Manager to scan devices

**Log Example**:
```
[10:31:12] ERROR-VISA-002-Resource not found at TCPIP0::192.168.1.104::INSTR
```

---

#### VISA-003: VISA Communication Error
**Description**: Generic VISA communication error  
**Common Cause**:
- Communication interference
- SCPI command not supported
- Communication timeout

**Solution**:
1. Check network connection quality
2. Verify that SCPI command is correct for the model
3. Increase VISA timeout
4. Restart the instrument

**Log Example**:
```
[10:32:00] ERROR-VISA-003-Communication error during SCPI command
```

---

#### VISA-004: VISA Timeout Error
**Description**: Timeout during VISA communication  
**Common Cause**:
- Instrument taking too long to respond
- Command requiring long processing
- Overloaded network

**Solution**:
1. Increase timeout value in settings
2. Verify that the instrument is not busy
3. Check network load
4. Split long operations into shorter commands

**Log Example**:
```
[10:33:15] ERROR-VISA-004-Timeout waiting for instrument response
```

---

#### VISA-005: PyVISA Not Available
**Description**: PyVISA is not available or not installed  
**Common Cause**:
- PyVISA not installed
- Incompatible Python version
- Missing VISA backend

**Solution**:
1. Install PyVISA: `pip install pyvisa pyvisa-py`
2. Verify Python version (>= 3.8)
3. Install backend: `pip install pyvisa-py` (software) or NI-VISA (hardware)

**Log Example**:
```
[10:34:00] ERROR-VISA-005-PyVISA library not available
```

---

### FILE - File System Errors (FILE-XXX)

Errors related to file access and manipulation.

#### FILE-001: File Not Found
**Description**: Requested file not found  
**Common Cause**:
- File moved or deleted
- Incorrect file path
- Missing project file

**Solution**:
1. Verify that the file exists in the specified path
2. Check folder access permissions
3. Recreate the file if necessary
4. Verify path in project file

**Log Example**:
```
[10:35:00] ERROR-FILE-001-Configuration file not found: /path/to/config.json
```

---

#### FILE-002: File Access Denied
**Description**: File access denied  
**Common Cause**:
- Insufficient permissions
- File in use by another process
- File in protected folder

**Solution**:
1. Run application with appropriate permissions
2. Close programs that might be locking the file
3. Verify file permissions: `chmod` (Linux) or Properties (Windows)
4. Move file to accessible folder

**Log Example**:
```
[10:36:00] ERROR-FILE-002-Access denied to file: /root/protected.json
```

---

#### FILE-003: File Corrupt
**Description**: File corrupted or damaged  
**Common Cause**:
- Interrupted write
- Damaged disk
- Incorrect manual modification

**Solution**:
1. Restore from backup if available
2. Try to repair the file (if JSON, verify syntax)
3. Recreate the file from scratch
4. Check disk integrity

**Log Example**:
```
[10:37:00] ERROR-FILE-003-Corrupted file detected: project.json
```

---

#### FILE-004: File Invalid Format
**Description**: Invalid file format  
**Common Cause**:
- Malformed JSON
- Missing required fields
- Incorrect data structure

**Solution**:
1. Validate JSON with online parser (jsonlint.com)
2. Verify required data structure
3. Check file encoding (UTF-8)
4. Regenerate file from interface

**Log Example**:
```
[10:38:00] ERROR-FILE-004-Invalid JSON format in instruments.inst
```

---

#### FILE-005: File Already Exists
**Description**: A file with this name is already in the project folder  
**Common Cause**:
- A measurement or settings file was added with the name of an existing one

**Solution**:
1. Choose another name
2. Or add the existing file with *Add existing file*

**Log Example**:
```
[10:39:00] WARNING-FILE-005-osc1.was already exists in the project
```

---

#### FILE-006: File Cannot Be Written
**Description**: A settings file (for example the oscilloscope settings, .was) could not be saved  
**Common Cause**:
- The folder is read-only or on a disconnected drive
- The file is open in another program
- The disk is full

**Solution**:
1. Check the permissions of the project folder
2. Close other programs using the file
3. Free disk space and save again

**Log Example**:
```
[10:40:00] ERROR-FILE-006-Permission denied: osc1.was
```

---

### VALID - Data Validation Errors (VALID-XXX)

User input validation errors.

#### VALID-001: Invalid Email
**Description**: Invalid email format  
**Common Cause**:
- Email without @
- Invalid domain
- Special characters not allowed

**Solution**:
1. Verify format: `user@domain.ext`
2. Check special characters
3. Use valid email

**Log Example**:
```
[10:39:00] ERROR-VALID-001-Invalid email format: user@invalid
```

---

#### VALID-002: Invalid IP Address
**Description**: Invalid IP address  
**Common Cause**:
- Incorrect IP format
- Octets out of range (0-255)
- Incomplete IP

**Solution**:
1. Verify format: `XXX.XXX.XXX.XXX`
2. Check that each octet is 0-255
3. Use only numbers and dots

**Log Example**:
```
[10:40:00] ERROR-VALID-002-Invalid IP address: 192.168.1.999
```

---

#### VALID-003: Invalid Port
**Description**: Invalid port number  
**Common Cause**:
- Port out of range (1-65535)
- Reserved port
- Port already in use

**Solution**:
1. Use port in range 1024-65535 (non-reserved)
2. Verify that the port is not in use
3. Check firewall

**Log Example**:
```
[10:41:00] ERROR-VALID-003-Invalid port number: 99999
```

---

#### VALID-004: Empty Field
**Description**: Required field empty  
**Common Cause**:
- User did not fill required field
- Field accidentally cleared

**Solution**:
1. Fill all required fields (marked with *)
2. Verify that values are not just spaces

**Log Example**:
```
[10:42:00] ERROR-VALID-004-Required field is empty: instrument_name
```

---

#### VALID-005: Out of Range
**Description**: Value out of allowed range  
**Common Cause**:
- Value too high or low
- Instrument range exceeded

**Solution**:
1. Verify min/max field limits
2. Consult instrument datasheet for limits
3. Use value within allowed range

**Log Example**:
```
[10:43:00] ERROR-VALID-005-Voltage out of range: 150V (max: 100V)
```

---

#### VALID-006: Invalid Format
**Description**: Generic invalid data format  
**Common Cause**:
- Incorrect date format
- Incorrect numeric format
- Characters not allowed

**Solution**:
1. Verify required field format
2. Use correct separators (. vs ,)
3. Check date/time format

**Log Example**:
```
[10:44:00] ERROR-VALID-006-Invalid date format: 32/13/2025 (expected: DD/MM/YYYY)
```

---

### NET - Network Errors (NET-XXX)

Generic network errors.

#### NET-001: Connection Timeout
**Description**: Network connection timeout  
**Common Cause**:
- Server not responding
- Overloaded network
- Firewall blocking connection

**Solution**:
1. Verify internet connection
2. Ping remote host
3. Check firewall settings
4. Increase timeout

**Log Example**:
```
[10:48:00] ERROR-NET-001-Connection timeout to api.server.com
```

---

#### NET-002: Host Unreachable
**Description**: Host unreachable  
**Common Cause**:
- Incorrect IP
- Host offline
- Incorrect routing

**Solution**:
1. Verify host address
2. Ping the host: `ping hostname`
3. Check routing table
4. Verify network connection

**Log Example**:
```
[10:49:00] ERROR-NET-002-Host unreachable: 192.168.1.250
```

---

#### NET-003: DNS Error
**Description**: DNS resolution error  
**Common Cause**:
- DNS server not responding
- Incorrect domain name
- DNS provider issues

**Solution**:
1. Verify domain name
2. Check DNS settings
3. Use public DNS (8.8.8.8, 1.1.1.1)
4. Flush DNS cache

**Log Example**:
```
[10:50:00] ERROR-NET-003-DNS resolution failed for invalid.domain.xyz
```

---

### UI - User Interface Errors (UI-XXX)

Errors related to graphical interface.

#### UI-001: Widget Deleted
**Description**: UI widget deleted during operation  
**Common Cause**:
- Widget destroyed before operation completion
- Timer accessing deleted widget
- Window closed during process

**Solution**:
1. Do not close windows during operations
2. Wait for process completion
3. Restart application if necessary

**Log Example**:
```
[10:51:00] ERROR-UI-001-Widget deleted during operation: ConnectionButton
```

---

#### UI-002: Invalid UI State
**Description**: Invalid UI state  
**Common Cause**:
- Operation in unexpected state
- Inconsistent UI data
- Application logic bug

**Solution**:
1. Restart application
2. Reload project
3. Report bug if it persists

**Log Example**:
```
[10:52:00] ERROR-UI-002-Invalid state: project loaded but no instruments
```

---

#### UI-003: Timer Error
**Description**: UI timer error  
**Common Cause**:
- Active timer on deleted widget
- Invalid timer interval
- Too many active timers

**Solution**:
1. Stop timers before closing windows
2. Verify timer interval
3. Limit number of active timers

**Log Example**:
```
[10:53:00] ERROR-UI-003-Timer error: cannot start timer on deleted widget
```

---

### DL - Datalogger Configuration Errors (DL-XXX)

Errors related to datalogger slot and module configuration.

#### DL-001: No Slots Configured
**Description**: Datalogger has no slots configured  
**Common Cause**:
- Datalogger model without slot information in library
- Incorrect library configuration
- Model capabilities missing

**Solution**:
1. Verify that the datalogger model supports slots
2. Check `instruments_lib.json` for `number_of_slots` in capabilities
3. Update library if necessary
4. Contact support if model should have slots

**Log Example**:
```
[11:00:00] ERROR-DL-001-Datalogger Keysight_34972A has no slots configured
```

---

#### DL-002: Invalid Module
**Description**: Selected module is invalid  
**Common Cause**:
- Module ID does not exist
- Malformed module ID
- Library corruption

**Solution**:
1. Verify module ID syntax
2. Check that module exists in `datalogger_modules` section
3. Reload instrument library
4. Recreate configuration

**Log Example**:
```
[11:01:00] ERROR-DL-002-Invalid module selected: 34999X
```

---

#### DL-003: Incompatible Module
**Description**: Module not compatible with this datalogger  
**Common Cause**:
- Module not in `compatible_modules` list
- Wrong module for different datalogger series
- Incorrect library configuration

**Solution**:
1. Check `compatible_modules` list in datalogger capabilities
2. Select compatible module from dropdown
3. Consult datalogger manual for compatible modules
4. Update library if module should be compatible

**Log Example**:
```
[11:02:00] ERROR-DL-003-Module 34902A not compatible with datalogger model ODP3033
```

---

#### DL-004: Module Not Found
**Description**: Module not found in instrument library  
**Common Cause**:
- Module not defined in `datalogger_modules` section
- Library incomplete or outdated
- Module ID typo

**Solution**:
1. Verify module exists in `instruments_lib.json`
2. Add module definition if missing
3. Update library from repository
4. Check module ID spelling

**Log Example**:
```
[11:03:00] ERROR-DL-004-Module 34901A not found in library
```

---

#### DL-005: Empty Slot
**Description**: Attempted operation on empty slot  
**Common Cause**:
- No module configured for slot
- Trying to read from unconfigured slot
- Configuration error

**Solution**:
1. Configure module for the slot before using it
2. Enable at least one module
3. Verify slot configuration in dialog

**Log Example**:
```
[11:04:00] ERROR-DL-005-Slot 2 is empty, cannot configure channels
```

---

#### DL-006: Module Disabled
**Description**: Module is disabled in library  
**Common Cause**:
- Module has `not_enabled: true` in library
- Module under development or deprecated
- Experimental module

**Solution**:
1. Check library: module may have `"not_enabled": true`
2. Remove `not_enabled` flag if module is ready
3. Select different module that is enabled
4. Contact support for module enablement

**Log Example**:
```
[11:05:00] ERROR-DL-006-Module 34903A is disabled in library
```

---

#### DL-007: Invalid Slot Number
**Description**: Slot number out of range  
**Common Cause**:
- Slot number exceeds available slots
- Slot number less than 1
- Programming error

**Solution**:
1. Use slot numbers from 1 to number_of_slots
2. Verify datalogger slot count in library
3. Report bug if error persists

**Log Example**:
```
[11:06:00] ERROR-DL-007-Invalid slot number: 5 (max: 3)
```

---

#### DL-008: Configuration Error
**Description**: General datalogger configuration error  
**Common Cause**:
- Corrupted configuration data
- Missing required fields
- Inconsistent slot/module data

**Solution**:
1. Recreate datalogger configuration
2. Check configuration file syntax
3. Clear and reconfigure all slots
4. Contact support if issue persists

**Log Example**:
```
[11:07:00] ERROR-DL-008-Configuration error: missing channels for slot 1
```

---

### TOOL - Tool Errors (TOOL-XXX)

#### TOOL-001: No Instrument Selected
**Description**: No instrument selected for tool operation  
**Common Cause**:
- Tool opened without selecting an instrument
- Project has no compatible instruments
- Instrument selection cleared

**Solution**:
1. Select an electronic load from the dropdown
2. Verify project has configured instruments
3. Check .inst file contains electronic loads
4. Add instruments to project if needed

**Log Example**:
```
[12:00:00] ERROR-TOOL-001-No instrument selected for pulse generation
```

---

#### TOOL-002: Instrument Not Found
**Description**: Selected instrument not found in project configuration  
**Common Cause**:
- Instrument removed from project
- Configuration file corrupted
- Project file mismatch

**Solution**:
1. Verify instrument exists in .inst file
2. Reload project
3. Re-add instrument if necessary
4. Check project file integrity

**Log Example**:
```
[12:01:00] ERROR-TOOL-002-Instrument EL_Load_1 not found in project
```

---

#### TOOL-003: Missing Required Commands
**Description**: Required SCPI commands not found in instrument library  
**Common Cause**:
- Instrument library incomplete
- Model does not support pulse/dynamic mode
- Library not updated
- Wrong instrument type selected

**Solution**:
1. Check instruments_lib.json for required commands
2. Add missing commands: `set_dynamic_level_high`, `set_dynamic_level_low`, `load_on`, `load_off`
3. Consult instrument programming manual for correct SCPI syntax
4. Update library from repository
5. **NEVER attempt undefined commands - risk of instrument damage**

**Log Example**:
```
[12:02:00] ERROR-TOOL-003-Missing commands: set_dynamic_level_high, set_dynamic_level_low
```

---

#### TOOL-004: Parameter Exceeds Limit
**Description**: Input parameter exceeds maximum safe limit from capabilities  
**Common Cause**:
- User entered value beyond instrument capability
- Amplitude > max_current_a
- Voltage > max_voltage_v
- Invalid parameter range

**Solution**:
1. Value automatically corrected to maximum
2. Check instrument capabilities in library
3. Use values within specified limits
4. Consult instrument manual for ratings

**Log Example**:
```
[12:03:00] ERROR-TOOL-004-Amplitude 50.0A exceeds maximum 40.0A. Corrected to 40.0A
```

---

#### TOOL-005: Command Failed
**Description**: SCPI command execution failed  
**Common Cause**:
- VISA communication timeout
- Instrument not responding
- Command syntax error
- Instrument in wrong state

**Solution**:
1. Check VISA connection
2. Verify instrument powered on
3. Test with *IDN? query
4. Check command syntax in library
5. Restart instrument if necessary

**Log Example**:
```
[12:04:00] ERROR-TOOL-005-Command failed: set_dynamic_level_high - Timeout
```

---

#### TOOL-006: Pulse Already Running
**Description**: Cannot start pulse while already running  
**Common Cause**:
- Start button pressed while pulse active
- Previous pulse not stopped properly
- State synchronization issue

**Solution**:
1. Stop current pulse before starting new one
2. Use Stop button to terminate pulse
3. Restart tool if state inconsistent
4. Check instrument output state

**Log Example**:
```
[12:05:00] ERROR-TOOL-006-Pulse already running. Stop before restarting
```

---

#### TOOL-007: Missing Capabilities
**Description**: Instrument capabilities not defined in library  
**Common Cause**:
- Incomplete library entry
- Missing max_current_a, max_voltage_v, max_power_w
- New instrument not fully configured
- Library corruption

**Solution**:
1. Add complete capabilities to instruments_lib.json
2. Required fields: `max_current_a`, `max_voltage_v`, `max_power_w`
3. Consult instrument datasheet for correct values
4. Tool cannot validate safety limits without capabilities
5. **DO NOT use tool without safety limits defined**

**Log Example**:
```
[12:06:00] ERROR-TOOL-007-Missing capabilities for EL_Keysight_EL4913A
```

---

#### TOOL-008: Power Exceeds Limit
**Description**: Combined power (I × V) exceeds max_power_w  
**Common Cause**:
- Amplitude and voltage combination too high
- P = I × V > max_power_w
- Parameter changed without power recalculation

**Solution**:
1. Last modified parameter automatically corrected
2. Reduce amplitude or voltage
3. Check power rating in capabilities
4. Calculate P = I × V before setting

**Log Example**:
```
[12:07:00] ERROR-TOOL-008-Power 2500W exceeds maximum 2000W
```

---

### PROJ - Project Errors (PROJ-XXX)

Errors related to project file management and operations.

#### PROJ-001: Project Not Found
**Description**: Requested project file not found  
**Common Cause**:
- Project file moved or deleted
- Incorrect project path
- Project never created

**Solution**:
1. Verify project file exists in specified path
2. Check recent projects list
3. Create new project if necessary
4. Verify file extension (.json)

**Log Example**:
```
[13:00:00] ERROR-PROJ-001-Project file not found: /path/to/project.json
```

---

#### PROJ-002: Project Corrupt
**Description**: Project file is corrupted or damaged  
**Common Cause**:
- Interrupted save operation
- Disk error during write
- Manual file modification error
- Power failure during save

**Solution**:
1. Restore from backup if available
2. Check project file with JSON validator
3. Recreate project from scratch
4. Verify disk integrity

**Log Example**:
```
[13:01:00] ERROR-PROJ-002-Corrupted project file detected: my_project.json
```

---

#### PROJ-003: Invalid Project Format
**Description**: Project file has invalid format or structure  
**Common Cause**:
- Wrong file version
- Missing required fields
- Incorrect data structure
- File from incompatible software

**Solution**:
1. Verify file is a valid project file
2. Check required fields: name, version, instruments
3. Migrate from old format if necessary
4. Create new project with correct structure

**Log Example**:
```
[13:02:00] ERROR-PROJ-003-Invalid project format: missing 'instruments' field
```

---

#### PROJ-004: Project Save Failed
**Description**: Failed to save project file  
**Common Cause**:
- Disk full
- No write permissions
- File locked by another process
- Invalid characters in filename

**Solution**:
1. Check available disk space
2. Verify write permissions on folder
3. Close other programs accessing the file
4. Use valid filename without special characters

**Log Example**:
```
[13:03:00] ERROR-PROJ-004-Failed to save project: disk full
```

---

#### PROJ-005: Project Load Failed
**Description**: Failed to load project file  
**Common Cause**:
- File permissions issue
- Corrupted file content
- Missing dependencies
- Incompatible encoding

**Solution**:
1. Check file read permissions
2. Validate JSON structure
3. Verify file encoding (UTF-8)
4. Check associated files (.inst, .eff, .was)

**Log Example**:
```
[13:04:00] ERROR-PROJ-005-Failed to load project: invalid JSON encoding
```

---

#### PROJ-006: Incompatible Project Version
**Description**: Project created with incompatible software version  
**Common Cause**:
- Project from newer software version
- Project from deprecated version
- Breaking changes in format
- Missing migration path

**Solution**:
1. Update application to latest version
2. Use migration tool if available
3. Manually update project structure
4. Create new project and reconfigure

**Log Example**:
```
[13:05:00] ERROR-PROJ-006-Project version 2.0 incompatible with current 1.5
```

---

#### PROJ-007: Missing Project Files
**Description**: Required project files are missing  
**Common Cause**:
- Associated files (.inst, .eff) deleted
- Files moved to different location
- Incomplete project copy
- Partial file extraction

**Solution**:
1. Verify all project files in same folder
2. Restore missing files from backup
3. Reconfigure missing components
4. Check project dependencies

**Log Example**:
```
[13:06:00] ERROR-PROJ-007-Missing required file: instruments.inst
```

---

#### PROJ-008: Project Already Exists
**Description**: Attempt to create project with existing name  
**Common Cause**:
- Project name conflict
- Duplicate project creation
- Case-insensitive filesystem collision

**Solution**:
1. Choose different project name
2. Delete or rename existing project
3. Load existing project instead
4. Use unique naming convention

**Log Example**:
```
[13:07:00] ERROR-PROJ-008-Project 'TestProject' already exists
```

---

#### PROJ-009: No Project Open
**Description**: The action needs an open project  
**Common Cause**:
- A file, a tool or the oscilloscope settings were used before opening or creating a project

**Solution**:
1. Open a project (*File > Open project*) or create one, then repeat the action

**Log Example**:
```
[13:09:00] WARNING-PROJ-009-No project open
```

---

#### PROJ-010: Instrument File Not Usable
**Description**: The instrument file chosen for the project cannot be used  
**Common Cause**:
- The .inst file is outside the project folder
- The file cannot be read

**Solution**:
1. Copy the .inst file into the project folder and choose it from there

**Log Example**:
```
[13:10:00] WARNING-PROJ-010-The instrument file must be in the project folder
```

---

### INST - Instrument Configuration Errors (INST-XXX)

Errors related to instrument configuration and setup.

#### INST-001: Instrument Not Supported
**Description**: Instrument model not supported by software  
**Common Cause**:
- Model not in library
- Instrument too new/old
- Experimental support disabled
- Wrong instrument type

**Solution**:
1. Check instruments_lib.json for model
2. Update instrument library
3. Add instrument manually to library
4. Contact support for new model support

**Log Example**:
```
[13:10:00] ERROR-INST-001-Instrument model XYZ123 not supported
```

---

#### INST-002: Invalid Instrument Configuration
**Description**: Instrument configuration is invalid or incomplete  
**Common Cause**:
- Missing required parameters
- Invalid parameter values
- Incompatible settings combination
- Configuration file corrupted

**Solution**:
1. Verify all required fields filled
2. Check parameter value ranges
3. Review configuration for conflicts
4. Recreate instrument configuration

**Log Example**:
```
[13:11:00] ERROR-INST-002-Invalid configuration: missing VISA address
```

---

#### INST-003: Duplicate Instrument
**Description**: Attempt to add instrument with duplicate ID or address  
**Common Cause**:
- Same VISA address used twice
- Duplicate instrument ID
- Copy/paste error
- Import conflict

**Solution**:
1. Use unique VISA address for each instrument
2. Assign unique instrument IDs
3. Remove duplicate before adding
4. Verify address not already in use

**Log Example**:
```
[13:12:00] ERROR-INST-003-Duplicate instrument at TCPIP0::192.168.1.100::INSTR
```

---

#### INST-004: Invalid Instrument Type
**Description**: Specified instrument type is invalid  
**Common Cause**:
- Type not in allowed list
- Typo in type name
- Unsupported instrument category
- Configuration mismatch

**Solution**:
1. Use valid types: power_supply, datalogger, oscilloscope, electronic_load
2. Check spelling and case
3. Verify instrument category support
4. Update configuration with correct type

**Log Example**:
```
[13:13:00] ERROR-INST-004-Invalid instrument type: 'power_source'
```

---

#### INST-005: Missing Instrument Parameters
**Description**: Required instrument parameters are missing  
**Common Cause**:
- Incomplete library entry
- Missing capabilities section
- No SCPI commands defined
- Partial configuration

**Solution**:
1. Add missing parameters to library
2. Define capabilities (channels, ranges, etc.)
3. Add required SCPI commands
4. Consult instrument datasheet

**Log Example**:
```
[13:14:00] ERROR-INST-005-Missing parameters: max_voltage, max_current
```

---

#### INST-006: Instrument Connection Required
**Description**: Operation requires active instrument connection  
**Common Cause**:
- Instrument not connected
- Operation requires VISA session
- Offline mode active
- Connection lost

**Solution**:
1. Connect to instrument via VISA
2. Verify instrument powered on
3. Check network connection
4. Exit offline mode if active

**Log Example**:
```
[13:15:00] ERROR-INST-006-Connection required for remote operation
```

---

#### INST-007: Instrument Not Initialized
**Description**: Instrument not properly initialized before use  
**Common Cause**:
- Missing initialization step
- Initialization failed previously
- Configuration not applied
- Reset required

**Solution**:
1. Initialize instrument before use
2. Check initialization logs for errors
3. Apply configuration settings
4. Reset and reinitialize if needed

**Log Example**:
```
[13:16:00] ERROR-INST-007-Instrument must be initialized before use
```

---

#### INST-008: Incompatible Firmware Version
**Description**: Instrument firmware version incompatible  
**Common Cause**:
- Firmware too old
- Firmware too new
- Missing firmware features
- Known firmware bugs

**Solution**:
1. Update instrument firmware
2. Check minimum firmware requirements
3. Consult instrument manual for compatibility
4. Disable unsupported features

**Log Example**:
```
[13:17:00] ERROR-INST-008-Firmware v1.2.3 incompatible, requires >= v2.0.0
```

---

#### INST-009: Instrument File Not Saved
**Description**: The instrument file (.inst) could not be written  
**Common Cause**:
- The project folder is read-only or on a disconnected drive
- The file is open in another program

**Solution**:
1. Check the permissions of the project folder
2. Close other programs using the file and change a value to save again

**Log Example**:
```
[14:09:00] WARNING-INST-009-cannot write lab.inst: Permission denied
```

---

#### INST-010: Instrument Rename Failed
**Description**: An instrument could not be renamed in the measurements that use it  
**Common Cause**:
- A measurement file of the project cannot be read or written
- The new name is already used

**Solution**:
1. Check the files of the project (*Measurements* tab)
2. Choose another name

**Log Example**:
```
[14:10:00] WARNING-INST-010-rename PSU -> BENCH failed: eff.eff cannot be written
```

---

#### INST-011: Network Scan Failed
**Description**: The search for instruments on the network or on the buses did not complete  
**Common Cause**:
- VISA is not installed or not working
- The network is not reachable

**Solution**:
1. Check the VISA installation (pyvisa, pyvisa-py or the vendor VISA)
2. Check the network connection, then scan again

**Log Example**:
```
[14:11:00] WARNING-INST-011-scan failed: no VISA backend
```

---

### CFG - Application Configuration Errors (CFG-XXX)

Errors related to application settings and configuration.

#### CFG-001: Configuration File Missing
**Description**: Application configuration file not found  
**Common Cause**:
- First application run
- Config file deleted
- Installation incomplete
- Wrong working directory

**Solution**:
1. Create default configuration
2. Restore from backup
3. Reinstall application
4. Check working directory

**Log Example**:
```
[13:20:00] ERROR-CFG-001-Configuration file not found: config.json
```

---

#### CFG-002: Invalid Configuration Value
**Description**: Configuration contains invalid value  
**Common Cause**:
- Manual file modification error
- Value out of range
- Wrong data type
- Corrupted setting

**Solution**:
1. Reset to default value
2. Edit configuration file manually
3. Use valid value range
4. Reset all settings if necessary

**Log Example**:
```
[13:21:00] ERROR-CFG-002-Invalid value for 'timeout': -5
```

---

#### CFG-003: Incompatible Settings
**Description**: Configuration settings are incompatible  
**Common Cause**:
- Conflicting options enabled
- Mutually exclusive settings
- Resource conflict
- Logic error

**Solution**:
1. Review conflicting settings
2. Disable one of conflicting options
3. Check documentation for valid combinations
4. Reset to default configuration

**Log Example**:
```
[13:22:00] ERROR-CFG-003-Cannot enable both offline mode and auto-connect
```

---

#### CFG-004: Configuration Parse Error
**Description**: Error parsing configuration file  
**Common Cause**:
- Malformed JSON
- Syntax error
- Invalid encoding
- Incomplete file

**Solution**:
1. Validate JSON with parser
2. Check for syntax errors (commas, brackets)
3. Verify UTF-8 encoding
4. Restore from backup or reset

**Log Example**:
```
[13:23:00] ERROR-CFG-004-Parse error at line 45: unexpected token
```

---

#### CFG-005: Configuration Save Failed
**Description**: Failed to save configuration  
**Common Cause**:
- No write permissions
- Disk full
- File locked
- Path invalid

**Solution**:
1. Check write permissions
2. Free disk space
3. Close other programs
4. Verify config file path

**Log Example**:
```
[13:24:00] ERROR-CFG-005-Cannot save config: permission denied
```

---

#### CFG-006: Configuration Load Failed
**Description**: Failed to load configuration  
**Common Cause**:
- File read error
- Corrupted file
- Invalid format
- Permission issue

**Solution**:
1. Check file permissions
2. Validate file integrity
3. Use default configuration
4. Recreate configuration file

**Log Example**:
```
[13:25:00] ERROR-CFG-006-Cannot load config: file corrupted
```

---

#### CFG-007: Configuration Reset Required
**Description**: Configuration must be reset due to errors  
**Common Cause**:
- Multiple invalid settings
- Corrupted configuration
- Version migration failed
- Critical setting error

**Solution**:
1. Accept reset prompt
2. Backup current configuration
3. Reset to factory defaults
4. Reconfigure application settings

**Log Example**:
```
[13:26:00] ERROR-CFG-007-Configuration reset required due to critical errors
```

---

### LIB - Instrument Library Errors (LIB-XXX)

Errors related to the instrument library database.

#### LIB-001: Library Not Found
**Description**: Instrument library file not found  
**Common Cause**:
- Library file deleted
- Wrong installation path
- Missing file in deployment
- Incorrect file reference

**Solution**:
1. Verify instruments_lib.json exists
2. Reinstall application
3. Download library from repository
4. Check file path in configuration

**Log Example**:
```
[13:30:00] ERROR-LIB-001-Instrument library not found: instruments_lib.json
```

---

#### LIB-002: Library Corrupt
**Description**: Instrument library file is corrupted  
**Common Cause**:
- Interrupted update
- Manual edit error
- Disk corruption
- Incomplete download

**Solution**:
1. Restore library from backup
2. Download fresh copy from repository
3. Validate JSON structure
4. Reinstall application

**Log Example**:
```
[13:31:00] ERROR-LIB-002-Library file corrupted: invalid JSON structure
```

---

#### LIB-003: Model Not Found in Library
**Description**: Instrument model not found in library  
**Common Cause**:
- Model not yet added
- Library outdated
- Wrong model name
- Typo in model ID

**Solution**:
1. Update instrument library
2. Add model manually
3. Check model name spelling
4. Use correct model ID format

**Log Example**:
```
[13:32:00] ERROR-LIB-003-Model 'ABC-1234' not found in library
```

---

#### LIB-004: Series Not Found in Library
**Description**: Instrument series not found in library  
**Common Cause**:
- Series not added yet
- Library incomplete
- Wrong series ID
- Deprecated series

**Solution**:
1. Update library to latest version
2. Add series definition
3. Verify series ID
4. Check for series rename

**Log Example**:
```
[13:33:00] ERROR-LIB-004-Series 'XYZ_Series' not found in library
```

---

#### LIB-005: Invalid Library Structure
**Description**: Library file structure is invalid  
**Common Cause**:
- Wrong format version
- Missing required sections
- Incorrect hierarchy
- Schema violation

**Solution**:
1. Validate against schema
2. Update to correct structure
3. Download correct library version
4. Migrate from old format

**Log Example**:
```
[13:34:00] ERROR-LIB-005-Invalid library structure: missing 'power_supplies_series'
```

---

#### LIB-006: Missing Commands in Library
**Description**: Required SCPI commands missing from library entry  
**Common Cause**:
- Incomplete instrument definition
- Library entry not finalized
- Commands not yet implemented
- Partial instrument support

**Solution**:
1. Add missing commands to library
2. Consult instrument programming manual
3. Update library from repository
4. Complete instrument definition

**Log Example**:
```
[13:35:00] ERROR-LIB-006-Missing commands for model: reset, *IDN?
```

---

#### LIB-007: Incompatible Library Version
**Description**: Library version incompatible with application  
**Common Cause**:
- Library too new
- Library too old
- Breaking format changes
- Missing migration

**Solution**:
1. Update application version
2. Downgrade library if necessary
3. Use compatible library version
4. Check version requirements

**Log Example**:
```
[13:36:00] ERROR-LIB-007-Library version 3.0 incompatible with app 2.5
```

---

#### LIB-008: Library Update Failed
**Description**: Failed to update instrument library  
**Common Cause**:
- Network error during download
- Write permission denied
- Disk space insufficient
- Update server unavailable

**Solution**:
1. Check internet connection
2. Verify write permissions
3. Free disk space
4. Retry update later

**Log Example**:
```
[13:37:00] ERROR-LIB-008-Library update failed: connection timeout
```

---

### CALL - Instrument Call Errors (CALL-XXX)

Errors of the call layer: a logical call (for example `set_channel_scale`) is translated into the commands of one instrument model and executed. They are raised by `ola.call_planner` / `ola.instrument` and shown with the same code.

#### CALL-000: Generic Call Error
**Description**: Base code of the call layer; a call error with no more specific code  
**Common Cause**:
- A call failed for a reason that has no dedicated CALL code
- Raised directly by code that uses the base error class

**Solution**:
1. Read the message: it names the instrument, the call and, when known, the step
2. Check the log for the cause that is attached to the error

**Log Example**:
```
[13:49:00] ERROR-CALL-000-OSC1 (OSC_Siglent_SDS824X_HD): call 'read_waveform' failed
```

---

#### CALL-001: Call Not Supported
**Description**: The call is not defined for this instrument model (or the model has no connection/driver)  
**Common Cause**:
- The instrument manual does not document the command
- The model disables the call in the library
- The instrument is not connected

**Solution**:
1. Check the model in the instrument library
2. Use another call, or add the call to the library if the manual documents it
3. Connect the instrument

**Log Example**:
```
[13:50:00] ERROR-CALL-001-OSC1 (OSC_Siglent_SDS824X_HD): call 'query_waveform_all' is not supported by OSC_Siglent_SDS824X_HD
```

---

#### CALL-002: Value Not Handled
**Description**: The value of an argument is not handled for this model  
**Common Cause**:
- The library has no translation (`map`) for this value
- The instrument does not offer this option (for example GND coupling)

**Solution**:
1. Choose a value the model supports
2. Add the translation to the library if the manual documents it

**Log Example**:
```
[13:51:00] ERROR-CALL-002-OSC1 (OSC_Siglent_SDS824X_HD): value 'EITHER' of argument 'slope' is not handled by model OSC_Siglent_SDS824X_HD
```

---

#### CALL-003: Invalid Argument
**Description**: A call argument is missing, unknown, of the wrong type or out of range  
**Common Cause**:
- Missing or misspelled argument name
- Number out of the allowed range
- Value not in the list of logical values

**Solution**:
1. Check the argument names and types in the call schema (`schema/`)
2. Correct the value

**Log Example**:
```
[13:52:00] ERROR-CALL-003-OSC1 (OSC_Siglent_SDS824X_HD): argument 'channel_number' of 'set_channel_scale': 9 > maximum 4
```

---

#### CALL-004: Step Failed
**Description**: A step of the call failed while it was executed (the step index is reported)  
**Common Cause**:
- Transport error or timeout (see TRN codes)
- The instrument closed the connection

**Solution**:
1. Check the connection and the state of the instrument that the message names (its name in the project, then its model)
2. Retry; the input buffer is flushed before the next call

**Log Example**:
```
[13:53:00] ERROR-CALL-004-LOAD1 (EL_Siglent_SDL1030X_E): call 'read_current' failed at step 0: TransportTimeout: [TRN-003] timeout waiting for the instrument
```

---

#### CALL-005: Response Not Recognised
**Description**: The answer of the instrument cannot be interpreted as the logical value of the call  
**Common Cause**:
- The answer is not in the library `response_map`
- The answer is not a number/boolean as expected

**Solution**:
1. Check the instrument answer against the manual
2. Add the missing entry to the `response_map` of the library

**Log Example**:
```
[13:54:00] ERROR-CALL-005-OSC2 (OSC_Tek_MSO54): answer 'Trig'd' is not in the response map of OSC_Tek_MSO54
```

---

#### CALL-006: Manual Action Cancelled
**Description**: The operator cancelled an action asked for a manual instrument (an instrument without remote control)  
**Common Cause**:
- The operator pressed Cancel in the popup that asks to set a value or switch the output
- The measurement was cancelled while waiting for the operator

**Solution**:
1. Repeat the action and press OK once the instrument has been set
2. Restart the measurement if it was stopped

**Log Example**:
```
[13:55:00] ERROR-CALL-006-the operator cancelled: Set 'Vin' 10.0 V
```

---

### SCPI - SCPI Command Errors (SCPI-XXX)

Errors specific to SCPI command operations (distinct from general VISA errors).

#### SCPI-001: Command Not Supported
**Description**: SCPI command not supported by instrument  
**Common Cause**:
- Command for different model
- Optional feature not installed
- Firmware lacks support
- Deprecated command

**Solution**:
1. Check instrument manual for supported commands
2. Verify firmware version
3. Use alternative command
4. Update firmware if available

**Log Example**:
```
[13:40:00] ERROR-SCPI-001-Command 'SYST:COMM:LAN:MAC?' not supported
```

---

#### SCPI-002: SCPI Syntax Error
**Description**: SCPI command syntax error  
**Common Cause**:
- Missing parameter
- Wrong parameter format
- Extra spaces or characters
- Invalid command structure

**Solution**:
1. Check command syntax in manual
2. Verify parameter format
3. Remove extra spaces
4. Use correct separator (: or space)

**Log Example**:
```
[13:41:00] ERROR-SCPI-002-Syntax error in 'VOLT:LEV 5.0V' (unit not allowed)
```

---

#### SCPI-003: Invalid SCPI Response
**Description**: Instrument returned invalid response  
**Common Cause**:
- Unexpected response format
- Corrupted data transmission
- Instrument error state
- Buffer overflow

**Solution**:
1. Verify query command syntax
2. Check instrument error queue (*ESR?)
3. Clear status and retry
4. Increase timeout if needed

**Log Example**:
```
[13:42:00] ERROR-SCPI-003-Invalid response: expected float, got 'ERROR'
```

---

#### SCPI-004: SCPI Parameter Error
**Description**: SCPI command parameter error  
**Common Cause**:
- Parameter out of range
- Wrong parameter type
- Invalid parameter value
- Missing required parameter

**Solution**:
1. Check parameter range in manual
2. Use correct data type
3. Verify parameter value validity
4. Include all required parameters

**Log Example**:
```
[13:43:00] ERROR-SCPI-004-Parameter error: voltage 150V exceeds max 100V
```

---

#### SCPI-005: SCPI Execution Error
**Description**: Error during SCPI command execution  
**Common Cause**:
- Instrument in wrong state
- Hardware limitation
- Resource conflict
- Calibration required

**Solution**:
1. Check instrument state
2. Verify instrument conditions
3. Clear error queue and retry
4. Consult error code in manual

**Log Example**:
```
[13:44:00] ERROR-SCPI-005-Execution error: output is off
```

---

#### SCPI-006: SCPI Query Interrupted
**Description**: SCPI query operation interrupted  
**Common Cause**:
- Connection lost during query
- Timeout occurred
- Instrument reset
- Abort signal received

**Solution**:
1. Verify stable connection
2. Increase timeout value
3. Check instrument didn't reset
4. Retry query operation

**Log Example**:
```
[13:45:00] ERROR-SCPI-006-Query interrupted: connection lost
```

---

#### SCPI-007: SCPI Device Error
**Description**: Instrument reported device error  
**Common Cause**:
- Hardware failure
- Calibration error
- Temperature out of range
- Internal error

**Solution**:
1. Query error: SYST:ERR?
2. Check instrument display
3. Power cycle instrument
4. Contact instrument support

**Log Example**:
```
[13:46:00] ERROR-SCPI-007-Device error: overheat protection active
```

---

### DATA - Data Acquisition Errors (DATA-XXX)

Errors related to data acquisition and processing.

#### DATA-001: Data Corrupt
**Description**: Acquired data is corrupted  
**Common Cause**:
- Transmission error
- Memory corruption
- Buffer overflow
- Invalid data format

**Solution**:
1. Retry data acquisition
2. Verify instrument connection
3. Check data integrity
4. Clear buffers and restart

**Log Example**:
```
[13:50:00] ERROR-DATA-001-Corrupted data detected: CRC mismatch
```

---

#### DATA-002: Invalid Data Format
**Description**: Data format is invalid or unexpected  
**Common Cause**:
- Wrong data type received
- Format mismatch
- Encoding error
- Parser failure

**Solution**:
1. Verify expected data format
2. Check instrument output format setting
3. Use correct parser
4. Validate data structure

**Log Example**:
```
[13:51:00] ERROR-DATA-002-Invalid format: expected CSV, got binary
```

---

#### DATA-003: Data Acquisition Failed
**Description**: Failed to acquire data from instrument  
**Common Cause**:
- Instrument not responding
- Trigger not configured
- Buffer not ready
- Acquisition timeout

**Solution**:
1. Verify instrument ready state
2. Configure trigger settings
3. Check acquisition parameters
4. Increase acquisition timeout

**Log Example**:
```
[13:52:00] ERROR-DATA-003-Acquisition failed: instrument not triggered
```

---

#### DATA-004: Data Buffer Overflow
**Description**: Data buffer overflow during acquisition  
**Common Cause**:
- Acquisition rate too high
- Buffer size insufficient
- Memory full
- Processing too slow

**Solution**:
1. Reduce acquisition rate
2. Increase buffer size
3. Process data faster
4. Use streaming mode

**Log Example**:
```
[13:53:00] ERROR-DATA-004-Buffer overflow: 50000 samples lost
```

---

#### DATA-005: Data Save Failed
**Description**: Failed to save acquired data  
**Common Cause**:
- Disk full
- Permission denied
- Invalid file path
- File locked

**Solution**:
1. Free disk space
2. Check write permissions
3. Verify file path validity
4. Close file if open

**Log Example**:
```
[13:54:00] ERROR-DATA-005-Cannot save data: disk full
```

---

#### DATA-006: Data Load Failed
**Description**: Failed to load data file  
**Common Cause**:
- File not found
- Corrupted file
- Wrong file format
- Incompatible version

**Solution**:
1. Verify file exists
2. Check file integrity
3. Validate file format
4. Use correct file version

**Log Example**:
```
[13:55:00] ERROR-DATA-006-Cannot load data: file corrupted
```

---

#### DATA-007: Data Out of Range
**Description**: Acquired data values out of expected range  
**Common Cause**:
- Sensor overload
- Calibration error
- Incorrect scaling
- Physical limit exceeded

**Solution**:
1. Check sensor range settings
2. Verify calibration
3. Adjust scaling factors
4. Reduce input signal

**Log Example**:
```
[13:56:00] ERROR-DATA-007-Data out of range: 150.5V exceeds max 100V
```

---

#### DATA-008: Data Incomplete
**Description**: Acquired data set is incomplete  
**Common Cause**:
- Acquisition interrupted
- Timeout occurred
- Buffer cleared prematurely
- Connection lost

**Solution**:
1. Restart acquisition
2. Increase timeout
3. Verify stable connection
4. Check trigger settings

**Log Example**:
```
[13:57:00] ERROR-DATA-008-Incomplete data: expected 1000 samples, got 743
```

---

### MEAS - Measurement Errors (MEAS-XXX)

Errors of the *Measurements* tab: the measurement files, their runs and results.

#### MEAS-001: Measurement File Not Opened
**Description**: The editor could not open a measurement file  
**Common Cause**:
- The file is damaged or not a measurement file
- The file is of another type than the measurement
- The module of the measurement is missing

**Solution**:
1. Check the file (it is JSON) or create the measurement again
2. Install or enable the module of the measurement

**Log Example**:
```
[15:01:00] ERROR-MEAS-001-cable.cbl is a 'filter' file, not a 'cable' file
```

---

#### MEAS-002: Measurement File Not Saved
**Description**: The editor could not write the measurement file  
**Common Cause**:
- The project folder is read-only or on a disconnected drive
- The file is open in another program

**Solution**:
1. Check the permissions of the project folder and save again

**Log Example**:
```
[15:02:00] ERROR-MEAS-002-cannot write eff.eff: Permission denied
```

---

#### MEAS-003: Measurement Cannot Start
**Description**: The measurement cannot start: the parameters or the instruments are not valid  
**Common Cause**:
- A parameter of the measurement is wrong or missing (the message lists them)
- No instrument is chosen for a role
- An instrument cannot do what the measurement asks

**Solution**:
1. Open the editor of the measurement and correct the fields marked with a problem
2. Choose the instruments of the roles

**Log Example**:
```
[15:03:00] ERROR-MEAS-003-stop_hz: must be greater than the start frequency
```

---

#### MEAS-004: Results Not Exported
**Description**: The results of a run could not be exported (CSV, Touchstone, a project export)  
**Common Cause**:
- The destination folder is read-only
- The file is open in another program
- The run file cannot be read

**Solution**:
1. Choose another destination
2. Close the file in the other program and export again

**Log Example**:
```
[15:04:00] ERROR-MEAS-004-cannot write results.csv: Permission denied
```

---

#### MEAS-005: Wiring Diagram Not Shown
**Description**: The connection diagram of the measurement could not be drawn  
**Common Cause**:
- The wiring.json of the module is not valid
- A picture named by the diagram is missing

**Solution**:
1. Report it with the module name; the measurement can still be run

**Log Example**:
```
[15:05:00] WARNING-MEAS-005-wiring.json: unknown node 'dut'
```

---

#### MEAS-006: Measurement Failed
**Description**: A running measurement stopped with an error that has no more specific code  
**Common Cause**:
- The measurement module found a condition it cannot handle (the message says which)
- An instrument answered with something unexpected

**Solution**:
1. Read the message and the log of the run (*Log* tab)
2. Fix the cause and run again; the data already measured are in the run file

**Log Example**:
```
[15:06:00] ERROR-MEAS-006-the data are not calibrated: calibrate the analyzer for this sweep first
```

---

#### MEAS-007: Runs Not Read
**Description**: The comparison window could not read some run files  
**Common Cause**:
- A run file is damaged or of an older format
- A run file was moved or deleted

**Solution**:
1. Check the runs/ folder of the project; the other runs are still compared

**Log Example**:
```
[15:07:00] WARNING-MEAS-007-runs/x.jsonl: not a run file
```

---

#### MEAS-008: Roles Not Saved
**Description**: The instruments chosen for the roles of the measurements could not be saved  
**Common Cause**:
- A measurement file cannot be written

**Solution**:
1. Check the permissions of the project folder and choose the instruments again

**Log Example**:
```
[15:08:00] WARNING-MEAS-008-cannot write ripple.rpl
```

---

#### MEAS-009: Measurement Not Created
**Description**: A new measurement could not be added to the project  
**Common Cause**:
- A file with that name already exists
- The type of measurement is not available
- The project file cannot be written

**Solution**:
1. Choose another name or type
2. Check the permissions of the project folder

**Log Example**:
```
[15:09:00] WARNING-MEAS-009-a file named cable.cbl already exists
```

---

#### MEAS-010: Existing File Not Added
**Description**: An existing file could not be added to the project as a measurement  
**Common Cause**:
- The file is not a measurement file, or its type is unknown
- The file is outside the project folder

**Solution**:
1. Copy the file into the project folder
2. Check that its module is installed

**Log Example**:
```
[15:10:00] WARNING-MEAS-010-old.dat is not a measurement file
```

---

#### MEAS-011: Efficiency of 100 % or More
**Description**: At a point of an efficiency measurement the output power is not less than the input power, which is impossible. The measurement asks: measure the point again, skip it (it is saved as a point in error, a red cross in the plot) or stop  
**Common Cause**:
- A disturbance: the value changes if the point is measured again
- An ammeter with an offset, or a current read on a range that is too low
- The scale of the reading is not that of the shunt that is mounted
- Two channels are exchanged, or a voltage is not measured at the terminals of the converter

**Solution**:
1. Read in the message which readings the value comes from, and on which instrument
2. Check the connections, the scale and the range of those readings
3. Measure the point again; if the value is always the same, stop and measure everything again after the correction

**Log Example**:
```
[15:11:00] ERROR-MEAS-011-point 4 (iout = 0.5, vin = 12): efficiency 104.3 % >= 100 % (readings: DAQ1, iin@daq (channel 102) = 0.2397; ...)
```

---

### AST - Cables, Devices and DUTs Registry Errors (AST-XXX)

Errors of the registries of the cables and devices and of the devices under test (DUTs), and of their labels.

#### AST-001: Registry Operation Failed
**Description**: A card of the registry could not be created, changed, retired or deleted  
**Common Cause**:
- The registry file is read-only or on a disconnected drive
- The card is used by measurements and cannot be deleted
- A value of the card is not valid

**Solution**:
1. Read the message: it says which card and why
2. Check the permissions of the registry file (OLA_ASSETS_FILE)

**Log Example**:
```
[16:01:00] ERROR-AST-001-CBL-0003 is used by 4 runs
```

---

#### AST-002: Label Not Made
**Description**: A label (PDF, PNG, SVG) could not be made or saved  
**Common Cause**:
- The destination folder is read-only
- The QR code library (segno) is missing

**Solution**:
1. Choose another destination
2. Install the dependencies of the program again

**Log Example**:
```
[16:02:00] ERROR-AST-002-cannot write label.pdf
```

---

#### AST-003: Registry Not Readable
**Description**: The file of a registry (cables and devices, or DUTs) is damaged or cannot be read  
**Common Cause**:
- The file was edited by hand and is no longer valid JSON
- The file is on a drive that is not connected

**Solution**:
1. Restore the file from a backup, or move it away to start a new one
2. The program works without it: only the cards are missing

**Log Example**:
```
[16:03:00] WARNING-AST-003-assets.json (damaged or not readable)
```

#### AST-004: Measurement Not Deleted
**Description**: A measurement could not be deleted from the history of a cable or a device  
**Common Cause**:
- The file is open in another program, or the folder is read only
- The file is not a run file (the program refuses to delete anything else)

**Solution**:
1. Close the program that has the file open, or fix the permissions of the folder
2. Delete the file by hand (the run file in the `runs` folder and its `_waves` folder)

**Log Example**:
```
[16:04:00] ERROR-AST-004-eff_20261125_1000.jsonl: [Errno 13] Permission denied
```

---

### SYS - System Errors (SYS-XXX)

System-level errors and resource issues.

#### SYS-001: System Resource Unavailable
**Description**: Required system resource not available  
**Common Cause**:
- Resource locked
- Resource in use
- Resource limit reached
- System overload

**Solution**:
1. Free system resources
2. Close other applications
3. Wait and retry
4. Restart application

**Log Example**:
```
[14:10:00] ERROR-SYS-001-Resource unavailable: serial port COM3 in use
```

---

#### SYS-002: Insufficient Memory
**Description**: Not enough memory available  
**Common Cause**:
- Large data set
- Memory leak
- Too many objects
- System memory low

**Solution**:
1. Close unnecessary applications
2. Reduce data set size
3. Clear cached data
4. Restart application

**Log Example**:
```
[14:11:00] ERROR-SYS-002-Insufficient memory: cannot allocate 2GB
```

---

#### SYS-003: Thread Error
**Description**: Threading operation error  
**Common Cause**:
- Thread deadlock
- Race condition
- Thread crash
- Synchronization error

**Solution**:
1. Restart affected operation
2. Check thread synchronization
3. Review concurrent operations
4. Restart application

**Log Example**:
```
[14:12:00] ERROR-SYS-003-Thread error: deadlock detected
```

---

#### SYS-004: System Permission Denied
**Description**: Operation requires elevated permissions  
**Common Cause**:
- Insufficient privileges
- Protected system resource
- Admin rights required
- File/folder permissions

**Solution**:
1. Run application as administrator
2. Request elevated privileges
3. Adjust file permissions
4. Check user account rights

**Log Example**:
```
[14:13:00] ERROR-SYS-004-Permission denied: admin rights required
```

---

#### SYS-005: System Dependency Missing
**Description**: Required system dependency not found  
**Common Cause**:
- Library not installed
- DLL missing
- Python package missing
- System component absent

**Solution**:
1. Install required dependency
2. Use pip install for Python packages
3. Reinstall application
4. Check requirements.txt

**Log Example**:
```
[14:14:00] ERROR-SYS-005-Dependency missing: pyvisa library not found
```

---

#### SYS-006: System Initialization Failed
**Description**: System component initialization failed  
**Common Cause**:
- Configuration error
- Resource not available
- Dependency failure
- Startup error

**Solution**:
1. Check logs for specific error
2. Verify configuration
3. Restart application
4. Reinstall if necessary

**Log Example**:
```
[14:15:00] ERROR-SYS-006-Initialization failed: cannot start logger
```

---

#### SYS-007: Unexpected System Error
**Description**: Unexpected or unhandled system error  
**Common Cause**:
- Unhandled exception
- Unknown error condition
- Bug in code
- System instability

**Solution**:
1. Check error logs for details
2. Restart application
3. Report bug with logs
4. Contact technical support

**Log Example**:
```
[14:16:00] ERROR-SYS-007-Unexpected error: unhandled exception in module
```

---

### TRN - Instrument Transport Errors (TRN-XXX)

Errors raised by the low-level transport (`ola/transport.py`, native module `native/`):
the byte-stream link to an instrument over TCP/LXI or serial. They are independent of
the instrument model and of the command protocol.

#### TRN-001: Connection Failed
**Description**: The TCP connection or serial port could not be opened  
**Common Cause**:
- Instrument off, wrong IP/port, cable disconnected
- Serial port missing, busy (used by another program) or no permission
- Serial transport needs the native module or `pyserial`

**Solution**:
1. Check power, cable and address (LXI raw-socket port is usually 5025)
2. Close other programs using the port; on Linux add the user to the `dialout` group

#### TRN-002: I/O Error
**Description**: Reading or writing on an open connection failed  
**Solution**: Check the cable/network, reconnect the instrument and retry

#### TRN-003: Timeout
**Description**: The instrument did not send a complete answer within the timeout  
**Common Cause**: Wrong command or terminator, instrument busy (long acquisition), timeout too short  
**Solution**: Check the command in the library, the terminators, or increase the timeout

#### TRN-004: Connection Closed
**Description**: The connection was closed locally or by the instrument  
**Solution**: Reopen the connection; check whether the instrument rebooted or dropped it (idle timeout)

#### TRN-005: Protocol Error
**Description**: The answer does not follow the expected framing (e.g. a binary block that does not start with `#`)  
**Solution**: Check that the command returns the expected data format

#### TRN-006: Invalid Argument
**Description**: A transport function was called with an invalid argument (e.g. empty terminator, size over the limit)

---

### GPIB - GPIB Adapter Errors (GPIB-XXX)

Errors of the GPIB adapters tool (*Tools > GPIB adapters*, `ola/gpib_adapter.py`) and of the
Prologix-compatible adapters (`ola/prologix.py`). Guide: [GPIB adapters (*Tools > GPIB adapters*)](Instrument-Setup#gpib-adapters-tools--gpib-adapters).

#### GPIB-001: Adapter Not Found
**Description**: The adapter cannot be opened: no VISA library sees the board `GPIBn`, or no
Prologix-compatible adapter answers on the serial port / network address  
**Common Cause**:
- Adapter unplugged, driver not installed, wrong board number (GPIB0/GPIB1...)
- Prologix: wrong port, port used by another program, wrong IP address

**Solution**:
1. *Tools > GPIB adapters > Driver check* and follow the hint for your system
2. Check the interface number in Keysight Connection Expert / NI MAX (Linux: `/etc/gpib.conf`)

#### GPIB-002: Driver Software Missing
**Description**: pyvisa (VISA adapters) or pyserial (Prologix USB) is not installed  
**Solution**: `pip install pyvisa pyvisa-py pyserial`; on Windows install the adapter's VISA
(Keysight IO Libraries Suite or NI-VISA + NI-488.2)

#### GPIB-003: Firmware Not Loaded
**Description**: The adapter is on the USB bus with the product id of the "no firmware" state
(Keysight 82357B: `0957:0518`, 82357A: `0957:0007`)  
**Solution**: Linux: install the linux-gpib firmware package and run `gpib_config` (or fxload);
Windows: reinstall the Keysight IO Libraries Suite and plug the adapter in again

#### GPIB-004: No Instrument Answers
**Description**: The bus scan found no instrument  
**Common Cause**: Instruments off, GPIB cable loose, address outside the scan range, instrument
set to "talk only" or to another interface (RS-232/LAN), identification command not supported  
**Solution**: Check the GPIB address on the instrument's front panel, widen the scan range,
add the instrument's identification command (e.g. `ID?` for older HP instruments), raise the scan timeout

#### GPIB-005: Command Timeout
**Informational**: this code is documented for reference but is not raised by the current code. A timeout reaches the user as `TRN-003`, so look for that code.  
**Description**: An instrument did not answer a command in time (shown as `TRN-003` by the connection)  
**Solution**: Raise the command timeout of the adapter, check the command and the terminators

#### GPIB-006: Invalid Configuration
**Description**: A value of the adapter configuration is not usable (empty name, two adapters
with the same name, board outside 0-31, scan range outside 0-30, empty port...)  
**Solution**: Correct the value shown in the message and save again

#### GPIB-007: Operation Not Supported
**Description**: The adapter cannot do this bus operation (e.g. REN control on a Prologix-compatible adapter)

#### GPIB-008: Linux Set-up Failed
**Description**: The Linux set-up of the adapter (*GPIB adapters > Linux set-up*) could not run or
stopped: `pkexec` is missing, the password was not given, or a step of the script failed (download,
build, package)  
**Solution**: Read the log in the tab; without `pkexec` run the script shown in the message with
`sudo bash <script>`; *Save script...* gives the same script to run by hand

#### GPIB-009: Secure Boot Blocks the Kernel Module
**Description**: Secure Boot is on, so the linux-gpib kernel module built on this machine is not signed
and the kernel refuses to load it  
**Solution**: Sign the module and enroll the key with `mokutil`, or turn Secure Boot off in the firmware
settings; or use a kernel 6.13+ of a distribution that ships the gpib drivers

---

### How to Use This Guide

#### For Users
1. **When an error occurs**: Note the error code shown in the log or message
2. **Search**: Find the code in this document (use Ctrl+F)
3. **Follow solution**: Apply proposed solutions step by step
4. **If problem persists**: Contact technical support with the error code

#### For Developers
1. **Always use structured format**: `logger.error(msg, error_code="VISA-001")`
2. **Choose appropriate code**: Select the most specific error code
3. **Include context**: Add useful information to the message
4. **Update documentation**: Add new codes to this file when necessary

#### For Technical Support
1. **Request error code**: Always ask the user for the complete code
2. **Check log**: View full application log for more context
3. **Follow solution path**: Use documented solutions as a guide
4. **Document new cases**: Update this guide with new scenarios

---

### Adding New Error Codes

To add a new error code:

1. **Choose appropriate category** (VISA, FILE, NET, etc.)
2. **Assign progressive number** (e.g. VISA-006)
3. **Update `errorhandler.py`**:
   ```python
   class ErrorCode(Enum):
       VISA_NEW_ERROR = "[VISA-006]"
   ```
4. **Document in this file** following existing format
5. **Run the test** `tests/test_core_errorhandler.py`: it fails if a code used in the source is not documented here

---

### Category Summary

The list of the prefixes, with a link to each section and the number of codes, is at the top of this file: [Resource prefixes](#resource-prefixes). Each prefix numbers its codes from 001 to 099.

---

### Version and Changelog

**Version**: 2.2  
**Date**: November 30, 2026  
**Author**: Open Lab Automation Team

#### Changelog
- **v2.2** (November 30, 2026): a list of the resource prefixes at the top, each linked to its section; the Category Summary points to it; links to files that no longer exist removed.
- **v2.1** (November 18, 2026): every message box of the application shows its code. Added FILE-005, FILE-006, PROJ-009, PROJ-010, INST-009..011, the **MEAS** category (10 codes: measurement files, runs, results) and the **AST** category (3 codes: registries and labels). A message whose exception carries no code is SYS-007.
- **v2.0** (February 4, 2026): Major expansion with 8 new error categories
  - Added **PROJ** category (8 codes): Project file management errors
  - Added **INST** category (8 codes): Instrument configuration errors
  - Added **CFG** category (7 codes): Application configuration errors
  - Added **LIB** category (8 codes): Instrument library errors
  - Added **SCPI** category (7 codes): SCPI command specific errors
  - Added **DATA** category (8 codes): Data acquisition/processing errors
  - Added **PJDB** category (9 codes): Project database errors (removed in November 2026 with the PostgreSQL storage)
  - Added **SYS** category (7 codes): System-level errors
  - Total: **99 error codes** covering comprehensive error scenarios
  - All new exception classes added to errorhandler.py
  - Complete documentation for each code with solutions

- **v1.0** (January 23, 2025): First version with structured logging system
  - Added 40 initial error codes (VISA, FILE, VALID, DB, NET, UI, DL, TOOL)
  - Complete documentation for each code
  - Practical solutions for common problems

---

### Useful Links

- **Error Handler**: `frontend/core/errorhandler.py`
- **Logger**: `frontend/core/logger.py`
- **Test of the codes**: `tests/test_core_errorhandler.py`

---

*Document updated on: November 30, 2026*
