import asyncio
import node
import split_util
import os
import dotenv
import sys

from PyQt5.QtWidgets import QApplication
from gui import FileStorageApp
import threading

# load .env file
dotenv.load_dotenv()

# Singleton AppManager
class AppManager:
    ''' class AppManager()
    This class handles the dht node and
    file operations.
    '''
    
    # Make sure only one instance exists
    _instance = None
    
    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(AppManager, cls).__new__(cls)
        return cls._instance

    def __init__(self, port=None):
        if not hasattr(self, 'initialized'): 
            self.initialized = True

        self.port = port
        # Retrieve the primary/backup servers
        central_server_url = [
            os.getenv('CENTRAL_SERVER1_URL'),
            os.getenv('CENTRAL_SERVER2_URL'),
            os.getenv('CENTRAL_SERVER3_URL')
        ]

        # Set up the node and file utilities
        self.dht_node = node.Node(listen_port=port, central_server_url=central_server_url)
        self.set_splitter()
       
    async def start(self):
        # Run DHT node in the event loop
        await self.dht_node.run()
    
    # Sets the file splitter
    def set_splitter(self):
        self.splitter = split_util.Split_Util(self.dht_node)

    # Returns the file splitter
    def get_splitter(self):
        return self.splitter

    async def stop(self):
        await self.dht_node.shutdown_node()

def start_asyncio_loop(loop):
    asyncio.set_event_loop(loop)
    loop.run_forever()

async def start_dht_node(app):
    await app.start()

async def main(app):
    await app.start()

    try:
        # Loop for user interaction until 'quit' command is received
        while True:
            command = await asyncio.to_thread(input, "Enter command (set, get, quit): ")
            if command == "quit":
                print("Shutting down...")
                break
            elif command == "peers":
                peers = await app.dht_node.get_peers_from_server()
                print(f"Peers: {peers}")
            elif command == "set":
                key = input("Enter key to set: ")
                value = input("Enter value: ")
                await app.dht_node.store_file_chunk(key, value)
                print(f"Set {key} to {value}")
            elif command == "get":
                key = input("Enter key to get: ")
                value = await app.dht_node.retrieve_file_chunk(key)
                print(f"Retrieved value: {value}")
            elif command=="sendfile":
                fname = input("Enter file to store: ")
                await app.splitter.file_split(fname)
            elif command=="getfile":
                fname = input("Enter file to get: ")
                await app.splitter.file_join(fname)
            else:
                print("Unknown command.")

    except KeyboardInterrupt:
        pass
    finally:
        await app.stop()


if __name__ == "__main__":
    
    if len(sys.argv) != 2:
        print("Usage: python3 app.py <port to listen on>")
        sys.exit(1)
    
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.getenv('NODE_PORT_NUM', 0))
    
    # Instantiate the app manager
    app = AppManager(port=port)
    
    # Create a new event loop for asyncio and run it in a separate thread
    new_loop = asyncio.new_event_loop()
    t = threading.Thread(target=start_asyncio_loop, args=(new_loop,), daemon=True)
    t.start()
    
    # Schedule the start_dht_node coroutine on the new event loop
    asyncio.run_coroutine_threadsafe(start_dht_node(app), new_loop)
    
    # Start the PyQt application
    user_app = QApplication(sys.argv)
    ex = FileStorageApp(app)
    ex.show()
    
    user_app.exec_()
    asyncio.run(app.stop())
          