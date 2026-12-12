
from http.server import BaseHTTPRequestHandler, HTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Smart Campus Backend Working")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(length)

        print("Sensor data received:", data.decode("utf-8"))

        # Temporary command for testing
        command = "AC_AUTO"

        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(command.encode("utf-8"))

        print("Command sent:", command)

server = HTTPServer(("0.0.0.0", 8000), Handler)

print("Smart Campus backend running on port 8000")
server.serve_forever()
