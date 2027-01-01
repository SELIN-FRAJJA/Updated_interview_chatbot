"""Start a local practice server and open the browser after startup."""

import socket
from threading import Timer
import webbrowser
import uvicorn

if __name__ == "__main__":
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        url = f"http://127.0.0.1:{port}/"
        print("Practice URL", url)
        from main import app

        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port))

        def open_when_ready():
            if server.started:
                webbrowser.open(url)
            elif not server.should_exit:
                timer = Timer(0.25, open_when_ready)
                timer.daemon = True
                timer.start()

        open_when_ready()
        server.run(sockets=[listener])
