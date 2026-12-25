# Roadmap

This page lists what is planned. For what works today, see [Measurements](measurements.md) and [Supported instruments](supported-instruments.md); for what is not yet tried on real hardware, [Software test status](../README.md#software-test-status). The detailed design, decisions and open points are in the [design plan](../PLAN.md).

## First Alpha

The goals of the first alpha are the issues of the milestone [First Alpha](https://github.com/mede-erik/Open-Lab-Automation/milestone/1). In short:

- **Hardware validation**: one model per category tried end to end on real hardware, and the real GPIB adapter tested on Windows and Linux.
- **Project format**: the oscilloscope settings file becomes a definition file of the project.
- **Documentation**: this site, and the documentation of the library.
- **Tests**: more coverage of the remote control tab and the pulse generator.

Done already:

- the pulse generator is a measurement (`.pls`): [Pulse on an electronic load](pulse-load.md);
- an oscilloscope waveform is acquired at some steps of the efficiency measurement: [Efficiency](efficiency.md#the-waveforms-during-the-sweep);
- a project can have several files of oscilloscope settings;
- a project made with an older version is converted after the user confirms, with a backup of its file.

## Later

- **Measurement report**: an HTML report that can be saved as PDF, built from a template the user can edit. For now the results are exported as CSV (and Touchstone for RF traces).
- **Measurement templates**: ready-made measurement files to choose from *New measurement*, for the measurements that are a variation of an existing module.
- **More measurement modules**: load transient, battery discharge.
- **A frozen module API** (`api_version` 1) before modules written by others are promised compatibility.
