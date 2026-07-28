# Corinth Canal Bridge Monitoring

This context describes the operational state of the two monitored bridge crossings at the Corinth Canal.

## Language

**Crossing**:
One of the two monitored bridge locations whose current availability and scheduled closures are relevant to travellers.
_Avoid_: Place, image

**Crossing Notice**:
One item of upstream information about a crossing's current availability or scheduled closure. A crossing can publish any number of notices at a time.
_Avoid_: Image, panel

**Status Check**:
An on-demand snapshot of the current notices for both crossings, requested explicitly by a person or a device automation. It is not continuous monitoring.
_Avoid_: Live monitoring, background polling

**Current Status**:
The crossing information observed during the present status check, without comparison to any earlier check.
_Avoid_: Change, history, previous status

**Status Summary**:
A single concise presentation of the current status and available closure information for both crossings.
_Avoid_: Separate crossing notifications

**Crossing State**:
The interpreted road availability of a crossing for cars during a status check: `open`, `closed`, or `unknown`. It never describes whether the canal is open to ships; `unknown` means the available notices could not support a safe interpretation.
_Avoid_: Canal state, guessed state

**Closure Window**:
A published interval during which a crossing is or will be closed, represented by its start and end times when those values are available.
_Avoid_: Image schedule

**Poseidonia**:
The monitored crossing identified as Poseidonia by the upstream information provider.

**Isthmia**:
The monitored crossing identified as Isthmia by the upstream information provider.
