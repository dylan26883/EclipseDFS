import logging
import asyncio
import json
from kademlia.network import Server
import aiohttp
import msgpack
     
class Node:

    def __init__(self, listen_port, central_server_url):
        '''__init__()
        Initialize the Node instance.

        @param: listen_port - The port on which this node listens for DHT network activity.
        @param: central_server_url - The URL of the central server for initial peer discovery.
        '''
        self.listen_port = listen_port
        self.central_server_url = central_server_url
        self.node_address = f'127.0.0.1:{self.listen_port}'
        self.findable = False
        self.server = Server()
        self.logging_setup()
        self.loop = asyncio.get_event_loop()


    def logging_setup(self):
        '''logging_setup()
        Set up logging for the Node.
        '''
        log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        logging.basicConfig(filename='node.log', level=logging.DEBUG, format=log_format)
        log = logging.getLogger('kademlia')
        handler = logging.StreamHandler()
        formatter = logging.Formatter(log_format)
        handler.setFormatter(formatter)
        log.addHandler(handler)
        log.setLevel(logging.DEBUG)


    async def get_peers_from_server(self):
        '''get_peers_from_server()
        Retrieve the list of peers from the central server to start the bootstrapping process in the DHT network.

        @returns: A list of peers or an empty list if an error occurred.
        '''
        async with aiohttp.ClientSession() as session:
            for server in self.central_server_url:
                print(server)
                try:
                    async with session.get(f"{server}/peers") as response:
                        if response.status == 200:
                            peers = await response.json()
                            return peers
                        else:
                            print(f"Error: {response.status}")
                            return []
                
                # If the server was down try the next
                except Exception:
                    continue
            
            return []

    async def opt_in_to_server(self) -> None:
        '''opt_in_to_server()
        Register this node as findable in the network via the central server.
        '''
        async with aiohttp.ClientSession() as session:
            for server in self.central_server_url:
                try:
                    async with session.post(f"{server}/opt-in", json={'address': self.node_address}) as response:
                        if response.status == 200:
                            data = await response.json()
                            print(data['message'])
                            self.findable = True
                        else:
                            print(f"Error: {response.status}")
                except Exception as e:
                    continue


    async def opt_out_of_server(self) -> None:
        '''opt_out_of_server()
        Deregister this node from being findable in the network via the central server.
        '''
        async with aiohttp.ClientSession() as session:
            for server in self.central_server_url:
                try:
                    async with session.post(f"{server}/opt-out", json={'address': self.node_address}) as response:
                        if response.status == 200:
                            data = await response.json()
                            print(data['message'])
                            self.findable = False
                        else:
                            print(f"Error: {response.status}")
                
                # If the server was down try the next
                except Exception as e:
                    continue


    async def query_server(self) -> None:
        '''query_server()
        Continuously listen for and process user commands in the terminal.
        '''
        while True:
            command = input("> ")
            if command:
                command = command.split()
                if command[0].upper() == "SET" and len(command) > 2:
                    await self.server.set(command[1], command[2])
                elif command[0].upper() == "GET" and len(command) > 1:
                    result = await self.server.get(command[1])
                    print(result if result else "Not found.")
                elif command[0].upper() == "OPT" and len(command) > 1:
                    if command[1].upper() == "IN":
                        self.opt_in_to_server()
                    elif command[1].upper() == "OUT":
                        self.opt_out_of_server()
                elif command[0].upper() == "EXIT":
                    break  # Exit the loop to stop querying
        self.opt_out_of_server()
        self.server.stop()
        print("Exiting query server...")

    ################## FILE STORAGE AND RETRIEVAL ###################

    ''' store_file_chunk()
    Store a file chunk at a destination node in the network.
    '''
    async def store_file_chunk(self, chunk_hash, chunk_value:bytes):
        await self.server.set(chunk_hash, msgpack.packb(chunk_value))

    ''' retrieve_file_chunk()
    Retrieve a file chunk stored on a node in the network.

    @param: chunk_hash - the file chunk hash to retrieve

    @returns: file_chunk - the file chunk with matching hash
    '''
    async def retrieve_file_chunk(self, chunk_hash):
        file_chunk = await self.server.get(chunk_hash)
        return msgpack.unpackb(file_chunk)

    #@TODO - in testing
    async def start_periodic_capacity_reporting(self, interval=300):
        '''start_periodic_capacity_reporting(interval)
        Periodically report the node's storage capacity to the network.

        @param: interval - The interval in seconds between capacity reports.
        '''
        while True:
            await self.report_capacity()
            await asyncio.sleep(interval)

    
    async def report_capacity(self):
        '''report_capacity()
        Report the node's current storage capacity to the network for balanced storage distribution.
        '''
        node_info = {
            'address': self.node_address,
            'free_capacity': self.get_free_capacity()
        }

        # Serialize data before sending
        node_info_str = json.dumps(node_info)
        await self.server.set(f"node_info_{self.node_address}", node_info_str)

    #@TODO - in testing
    # WE NEED TO MODIFY THIS IF WE WANT TO IMPLEMENT
    def get_free_capacity(self):
        '''get_free_capacity()
        Calculate the free storage capacity of the node.

        @returns: The free storage capacity in megabytes.
        '''
        # We can try to calculate disk space or check a database for used capacity.
        total_capacity = 1000  # Total capacity in MBs
        used_capacity = 500  # Used capacity in MBs
        return total_capacity - used_capacity


    ######################### START AND STOP SERVER METHODS ########################

    async def run(self):
        '''run()
        Start the node, connecting it to the DHT network and enabling it to start processing commands.
        '''
        # Ensure the listen port is valid
        if not self.listen_port:
            print("NODE_PORT_NUM environment variable invalid or missing.")
            return

        await self.server.listen(int(self.listen_port))
        print(f"Node listening on {self.listen_port}")

        peers = await self.get_peers_from_server()

        if len(peers) < 3:
            # If there are fewer than 3 peers, automatically opt in
            await self.opt_in_to_server()
            print("Automatically opted in due to less than 3 peers in the network.")
            # Refresh peers list after opting in
            peers = await self.get_peers_from_server()

        if peers:
            bootstrap_nodes = [(peer.split(':')[0], int(peer.split(':')[1])) for peer in peers if ':' in peer and peer.split(':')[1].isdigit()]
            if bootstrap_nodes:
                print(f"Bootstrapping with nodes: {bootstrap_nodes}")
                await self.server.bootstrap(bootstrap_nodes)
                print("Node bootstrapped with known peers.")
            else:
                print("No valid peers found for bootstrapping.")
        else:
            print("No peers found. Node started in standalone mode.")

        # Starting query_server in the background
        # self.query_task = asyncio.create_task(self.query_server())
        # try:
        #     await self.query_task
        # except asyncio.CancelledError:
        #     print("ERROR")
        #     sys.exit(-1)

        # Start background file capacity reporting
        self.capacity_reporting_task = asyncio.create_task(self.start_periodic_capacity_reporting(interval=300))  # Every 5 minutes

    async def shutdown_node(self):
        '''shutdown_node()
        Gracefully shutdown the node, deregistering it from the network and stopping its operations.
        '''
        if hasattr(self, 'capacity_reporting_task'):
            self.capacity_reporting_task.cancel()

        await self.opt_out_of_server()
        # self.query_task.cancel()
        self.server.stop()
        print("Node shutdown completed.")
