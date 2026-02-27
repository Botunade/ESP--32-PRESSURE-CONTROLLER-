import network
import socket
import uasyncio as asyncio
import ujson
import machine

class PressureWebServer:
    def __init__(self, settings, state):
        self.settings = settings
        self.state = state
        self.ap = None
        self.activity_callback = None

    def setup_ap(self, ssid="PressureControl", password="password123"):
        self.ap = network.WLAN(network.AP_IF)
        self.ap.active(True)
        self.ap.config(essid=ssid, password=password, authmode=network.AUTH_WPA_WPA2_PSK)
        print("AP Configured. IP:", self.ap.ifconfig()[0])

    async def start(self, port=80):
        loop = asyncio.get_event_loop()
        loop.create_task(self.dns_server())
        server = await asyncio.start_server(self.handle_client, "0.0.0.0", port)
        print("Web Server and DNS started")
        await server.wait_closed()

    async def dns_server(self):
        """Simple DNS server to redirect all queries to the ESP32 IP for captive portal."""
        import uselect as select
        udps = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udps.setblocking(False)
        udps.bind(('0.0.0.0', 53))

        poller = select.poll()
        poller.register(udps, select.POLLIN)

        while True:
            try:
                if poller.poll(0): # Non-blocking check
                    data, addr = udps.recvfrom(1024)
                    # DNS response: copy ID, set QR=1, AA=1, code=0, 1 answer
                    # This is a very minimal "redirect all" responder
                    packet = data[:2] + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00"
                    packet += data[12:] # Query section
                    packet += b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04"
                    packet += bytes(map(int, self.ap.ifconfig()[0].split('.')))
                    udps.sendto(packet, addr)
                await asyncio.sleep_ms(1)
            except Exception as e:
                await asyncio.sleep(1)

    async def handle_client(self, reader, writer):
        try:
            request_line = await reader.readline()
            if not request_line:
                return

            request = request_line.decode().strip()
            method, path, _ = request.split(' ')

            # Read and discard headers
            while True:
                line = await reader.readline()
                if line == b'\r\n' or line == b'':
                    break

            if path == "/":
                await self.send_dashboard(writer)
            elif path == "/data":
                await self.send_json_data(writer)
            elif path.startswith("/update"):
                await self.handle_update(path, writer)
            else:
                await self.send_response(writer, "404 Not Found", "text/plain", "Page not found")
        except Exception as e:
            print("Server Error:", e)
        finally:
            await writer.aclose()

    async def send_dashboard(self, writer):
        html = """<!DOCTYPE html>
<html>
<head>
    <title>Pressure Dashboard</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        body { font-family: sans-serif; text-align: center; background: #f4f4f4; }
        .container { width: 80%; margin: auto; background: white; padding: 20px; border-radius: 10px; box-shadow: 0 0 10px rgba(0,0,0,0.1); }
        .stat { font-size: 2em; margin: 20px; color: #333; }
        .active { color: green; } .idle { color: red; }
    </style>
</head>
<body>
    <div class="container">
        <h1>Pressure Control System</h1>
        <div id="status" class="stat">--</div>
        <div class="stat">Pressure: <span id="pressure">0</span> Bar</div>
        <div class="stat">Output: <span id="voltage">0</span> V</div>
        <div style="width:100%"><canvas id="chart"></canvas></div>
    </div>
    <script>
        const ctx = document.getElementById('chart').getContext('2d');
        const chart = new Chart(ctx, {
            type: 'line',
            data: { labels: [], datasets: [{ label: 'Pressure (Bar)', data: [], borderColor: 'blue', fill: false }] },
            options: { scales: { y: { beginAtZero: true } } }
        });
        function update() {
            fetch('/data').then(r => r.json()).then(data => {
                document.getElementById('pressure').innerText = data.pressure.toFixed(1);
                document.getElementById('voltage').innerText = data.controlVoltage.toFixed(2);
                document.getElementById('status').innerText = data.systemActive ? "ACTIVE" : "IDLE";
                document.getElementById('status').className = "stat " + (data.systemActive ? "active" : "idle");

                const now = new Date().toLocaleTimeString();
                chart.data.labels.push(now);
                chart.data.datasets[0].data.push(data.pressure);
                if(chart.data.labels.length > 50) { chart.data.labels.shift(); chart.data.datasets[0].data.shift(); }
                chart.update();
            });
        }
        setInterval(update, 500);
    </script>
</body>
</html>"""
        await self.send_response(writer, "200 OK", "text/html", html)

    async def send_json_data(self, writer):
        if self.activity_callback:
            self.activity_callback()

        data = {
            "pressure": self.state['pressure'],
            "controlVoltage": self.state['controlVoltage'],
            "systemActive": self.state['systemActive'],
            "isStatic": self.state['isStatic'],
            "pressurePercent": self.state['pressurePercent']
        }
        await self.send_response(writer, "200 OK", "application/json", ujson.dumps(data))

    async def handle_update(self, path, writer):
        # Parse query params manually to avoid large libraries
        # Path format: /update?kp=1.0&ki=0.1...
        try:
            query = path.split('?')[1]
            params = query.split('&')
            for p in params:
                key, val = p.split('=')
                if key in self.settings:
                    # Basic validation and safety clamping
                    if key == 'setpoint':
                        self.settings[key] = max(0.0, min(12.0, float(val)))
                    elif key in ['kp', 'ki', 'kd']:
                        self.settings[key] = max(0.0, min(100.0, float(val)))
                    elif key in ['minVoltage', 'maxVoltage']:
                        v = float(val)
                        if key == 'minVoltage' and v < self.settings['maxVoltage']:
                            self.settings[key] = max(0.0, v)
                        elif key == 'maxVoltage' and v > self.settings['minVoltage']:
                            self.settings[key] = min(5.0, v)
                    elif key == 'tankVolume':
                        self.settings[key] = max(0.0, min(8.0, float(val)))

            await self.send_response(writer, "200 OK", "text/plain", "OK")
        except:
            await self.send_response(writer, "400 Bad Request", "text/plain", "Error")

    async def send_response(self, writer, status, content_type, body):
        resp = "HTTP/1.1 {}\r\nContent-Type: {}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}".format(
            status, content_type, len(body), body
        )
        writer.write(resp.encode())
        await writer.drain()
