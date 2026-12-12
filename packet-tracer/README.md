# packet-tracer/ (Person 1)

Put the `.pkt` file, board code and screenshots here.
Dashboard "Network" page: copy screenshots into `frontend/public/network/` named
`topology.png`, `sensors.png`, `command-proof.png` (or edit `frontend/src/pages/Network.jsx`).

## What your board must do
1. Every 2-5 s per room send the reading JSON to `POST http://<server-ip>:8000/reading`.
   Use `room_id` 3 for Classroom 1. `classroom: "A"` is not a backend field.
2. Every 2-3 s call `GET http://<server-ip>:8000/command/next?room=<id>` and obey the returned
   `{"device","action"}`, then the next reading will show the new state.

Test the server from any terminal before touching Packet Tracer:
```bash
curl -X POST http://<server-ip>:8000/reading -H "Content-Type: application/json" \
  -d '{"room_id":2,"temperature":27.5,"motion":false,"light_on":false,"fan_on":false,"ac_on":true}'
curl "http://<server-ip>:8000/command/next?room=2"
```
Find the server IP with `ipconfig` (Windows) or `ifconfig` (Mac/Linux); both machines must be on the same network.
Full formats: `../docs/CONTRACT.md`.
