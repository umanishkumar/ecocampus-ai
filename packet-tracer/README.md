# Cisco Packet Tracer SBC integration

The five SBCs in `coder.pkt` can send readings to the running FastAPI app and
receive approved device commands through `POST /packet-tracer/reading`.
`sbc_smart_campus.py` is the Packet Tracer SBC program to copy into each board.

## Connect the SBCs

1. Start the app with `run.bat` (or start Uvicorn from `backend/` on port 8000)
   and leave command delivery in polling mode (the default). Do not run the
   reference `server.py` at the same time; it is a separate test-only server
   that always replies `AC_AUTO`.
2. Find the Windows host's reachable IPv4 address with `ipconfig`. In Packet
   Tracer 9.0.1, enable **Options > Preferences > Miscellaneous > Enable
   External Network Access from All Script Modules and Device Scripts** and
   use Realtime mode.
3. In `sbc_smart_campus.py`, set `BACKEND_URL` to
   `http://<host-ip>:8000/packet-tracer/reading` and set `CLASSROOM_ID` to the
   board's letter (`A` through `E`). Use the host's LAN address, not
   `localhost` or `127.0.0.1`.
4. Copy the program to each SBC and run it. Preserve the existing pin mapping:
   motion D5, temperature A0/D4, light D1, fan D2, and AC D3. Permit inbound
   TCP 8000 on the host firewall for the trusted demo network.

Each board posts its latest sensor and actuator state every five seconds. The
adapter maps A-E to app room IDs 1-5, uses `occupied` for the safety motion
check, and converts the raw temperature using the handoff's approximate
`(raw - 261) / 15.64` calibration. That estimate is not validated; temperature
must not be treated as calibrated. The app's command safety checks rely on
occupancy and reading freshness, not this temperature estimate.

When a room is occupied, the SBC's local policy turns on the lights and fan and
applies its raw-temperature AC threshold. When it becomes empty, device states
are held so the app can detect wastage. Only an administrator-approved command
can then switch a device off. The next reading confirms the state change and
updates savings. When motion returns, the SBC resumes local automatic control.

The POST response is plain text: `OK` when there is no command, or
`LIGHT_OFF`, `FAN_OFF`, `AC_OFF` for an approved off command. The corresponding
`*_AUTO` token clears that device's forced-off state. The board ignores
unrecognized responses.

## Data mapping

| Packet Tracer classroom | App room ID |
|---|---:|
| A | 1 |
| B | 2 |
| C | 3 |
| D | 4 |
| E | 5 |

The app's room labels come from `backend/config.py`; change them there if the
dashboard should display the Packet Tracer classroom names.

## Verify the full loop

1. Confirm all five SBCs repeatedly log successful POST responses and the app
   header reports **Live (Packet Tracer)**.
2. Leave a device on after the room becomes empty until the app shows an alert
   and recommendation.
3. Approve the recommendation in the dashboard. The matching SBC receives the
   corresponding `*_OFF` response.
4. Confirm the next SBC reading reports that device off and the app records the
   saving as confirmed.

The app's existing safety checks still apply: approvals require a fresh empty
room reading, command delivery re-checks occupancy and freshness, and queued
commands expire. Keep the demo server on a trusted network; do not expose port
8000 directly to the public internet. The included SBC program does not add an
`X-Device-Key` header, so leave `DEVICE_KEY` unset for this isolated demo unless
you extend the Packet Tracer HTTP client to send that header.

For the standard JSON board API, safety rules, and authentication contract, see
[`../docs/CONTRACT.md`](../docs/CONTRACT.md).
