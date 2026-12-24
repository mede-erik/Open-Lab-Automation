API reference
=============

The public classes and functions of the engine (``ola/``), from their docstrings. The engine has no Qt
dependency: ``import ola`` works in a script without PyQt6. How the pieces fit together is in
:doc:`../engine` and :doc:`../instrument-calls`; the built-in measurements (``ola/modules/``) are loaded from
their files and have a guide each, see :doc:`../wiki/Measurements`.

Running a measurement
---------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.measurement
   ola.runner
   ola.preflight
   ola.registry
   ola.sweep
   ola.formula
   ola.limits
   ola.overload
   ola.runs
   ola.run_replay
   ola.run_view
   ola.provenance
   ola.bench

Instruments and calls
---------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.library
   ola.call_planner
   ola.call_errors
   ola.steps
   ola.parsers
   ola.instrument
   ola.instrument_handle
   ola.manual_instrument
   ola.channel_call
   ola.identity
   ola.compat
   ola.readings
   ola.tester

Transports, adapters and drivers
--------------------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.transport
   ola.errors
   ola.connection
   ola.serial_config
   ola.prologix
   ola.gpib_adapter
   ola.gpib_linux
   ola.drivers
   ola.drivers.litevna
   ola.drivers.waveforms
   ola.drivers.weact_la

Projects and their files
------------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.project
   ola.project_session
   ola.project_rename
   ola.legacy_project
   ola.role_mapping
   ola.inst_file
   ola.inst_complete
   ola.fileio
   ola.form_model
   ola.wiring

Settings of the instruments
---------------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.was_calls
   ola.was_editor
   ola.datalogger_setup
   ola.channel_setup
   ola.multimeter_setup
   ola.control_panels
   ola.load_controls
   ola.rf_controls
   ola.vna_controls

Power measurements
------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.efficiency_spec
   ola.efficiency_editor
   ola.efficiency_check
   ola.resistors
   ola.combinations
   ola.resistor_kits
   ola.pulse_load
   ola.pulse_power

Waveforms
---------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.waveform
   ola.scope_capture
   ola.wavefiles
   ola.wave_view
   ola.wave_align
   ola.spectrum

RF and network analyzers
------------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.rf
   ola.vna_common
   ola.vna_calibration
   ola.vna_calibration_flow
   ola.vna_coverage
   ola.vna_power_state
   ola.deembed
   ola.fixtures
   ola.matching
   ola.component
   ola.crystal
   ola.tdr

Comparing results, cables and devices
-------------------------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.compare
   ola.golden
   ola.trend
   ola.assets
   ola.duts
   ola.variants
   ola.labels
   ola.label_design
   ola.label_templates
   ola.glabels

Simulated instruments
---------------------

.. autosummary::
   :toctree: generated
   :template: module.rst

   ola.sim
   ola.sim_scpi
   ola.sim_rack
   ola.sim_bench
   ola.sim_bode
   ola.sim_datalogger
   ola.sim_scope
   ola.sim_vna
   ola.demo_lab
